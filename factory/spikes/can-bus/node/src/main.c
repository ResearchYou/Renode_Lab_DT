/*
 * CAN bus spike node.
 *
 * One ELF runs on every emulated board. The .resc writes experiment (bits 8-15),
 * node count (bits 16-23) and node id (bits 0-7) into flash word 0x080FC000 after
 * LoadELF; the node decodes it into `experiment` / `node`. Every line on USART2
 * carries the virtual microsecond clock, so the analyser can pair a send with its
 * receive:
 *
 *     N<node> t=<us> <EVENT> key=value ...
 *
 * Bitrate is 500 kbit/s. `can1` is the main bus, `can2` only exists in e3, on a
 * second hub behind the gateway, and in e5, where the senders relay.
 *
 * The model quirk all runs carry: Zephyr's bxCAN driver leaves MCR.SLEEP set with
 * INRQ clear at the end of its init, and the model then drops the init acknowledge
 * again while no init request follows a cleared sleep bit, so can_start() times
 * out. Re-assert SLEEP with INRQ (task 10, cz-can-probe1..3) and wait for the
 * acknowledge again.
 *
 * Threads sleep; nothing spins (a spinning STM32F4 costs ~25 wall s per virtual s).
 */

#include <errno.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/sys_io.h>

#define ROLE_ADDR        0x080FC000UL
#define ROLE               (*(volatile const uint32_t *)ROLE_ADDR)
#define BITRATE           500000U

/* e1: n0 sends std 0x100 with its send time, n1 logs arrival. */
#define E1_ID             0x100U
#define E1_PERIOD_US      10000ULL
#define E1_SECONDS        3U /* bounded by virtual time: the analyser gets what arrived */

/* e2: n0 and n1 send at the same absolute virtual times, n2 logs. */
#define E2_N0_ID          0x200U
#define E2_N1_ID          0x100U
#define E2_START_US       1000ULL /* first round one period after each node's own start */
#define E2_STEP_US        10000ULL
#define E2_SECONDS        3U

/* e3: n0 sends 0x300 on bus A, n1 forwards it on can2 as 0x4FF, n2 logs on bus B. */
#define E3_ID             0x300U
#define E3_PERIOD_US      10000ULL
#define E3_SECONDS        3U
#define E3_THREAD_START   1U /* any thread: start() must not wait for the 1 ms tick */
#define E3_STEP           0x1FFU /* 0x300 + 0x1FF = 0x4FF, clear of both buses */
#define E3_STACK          2048
#define E3_QUEUE_DEPTH    16
#define QUEUE_ALIGN       4

/* e4: alone on a hub, ten frames, controller state around every send. */
#define E4_ID             0x123U
#define E4_FRAMES         10U
#define E4_GAP_US         10000ULL

/* e5: n0..n3 send 250 frames/s on hub A, n4 alone on hub B counts per id and second. Each
 * sender relays the other three senders' frames A->B, so the counter sees every frame three
 * times; hub A has no loopback (the sender's own echo would overrun the 3-deep RX FIFO). */
#define E5_BASE_ID        0x400U
#define E5_PERIOD_US      4000ULL /* 250 frames/s */
#define E5_SECONDS        20U /* default when role bits 24-31 are zero */
#define E5_SENDERS        4U
#define E5_COUNTER        4U
#define E5_RELAY_SENDERS  E5_SENDERS
#define E5_RELAY_SLOT_US  (E5_PERIOD_US / 2U) /* first half period: own frame, second: relay */
#define E5_RELAY_SPACING_US (E5_RELAY_SLOT_US / (E5_RELAY_SENDERS * E5_RELAY_SENDERS))
/* Snapshot phase inside each second: after the period's relays (t+2..3.75 ms) and before the
 * next period's start, so each window holds exactly e5_seconds' worth of whole periods. */
#define E5_COUNT_PHASE_US  1000U
#define MAX_DATA_LEN      8U
#define NODES_SHIFT       16U /* role bits 16-23: node count (unused by the node) */
#define SECONDS_SHIFT     24U /* role bits 24-31: e5 length in seconds (0: E5_SECONDS) */
#define DEFAULT_NODES     5U
/* Standard ids need the 11-bit standard mask: Zephyr's can_add_rx_filter rejects a standard
 * id combined with the extended mask. The model must still see all 29 id bits (see README). */
#define CAN_MATCH_ALL_MASK 0x7FFU

static const struct device *const can1 = DEVICE_DT_GET(DT_NODELABEL(can1));
static const struct device *const can2 = DEVICE_DT_GET(DT_NODELABEL(can2));

static uint8_t experiment;
static uint8_t node;
static uint8_t nodes;
static uint8_t e5_seconds = E5_SECONDS;
/* scratch per context: an RX callback in ISR context must not overwrite a line a thread is
 * still printing. Each node has at most one RX filter per bus, so one ISR buffer is enough. */
static char hex[2U * MAX_DATA_LEN + 1U];
static char isr_hex[2U * MAX_DATA_LEN + 1U];

/* Line lock. CONFIG_PRINTK_SYNC only serialises one printk call each, never several calls or
 * the formatting before them, and a preemptive thread can cut an ISR's printk in two. */
static struct k_spinlock line_lock;
static char line[128];
#define LINE(...)				\
	do {					\
		k_spinlock_key_t key = k_spin_lock(&line_lock);	\
		printk(__VA_ARGS__);		\
		k_spin_unlock(&line_lock, key);	\
	} while (false)

static uint64_t now_us(void)
{
	return k_ticks_to_us_floor64(k_uptime_ticks());
}

static void put_u32(uint8_t *buf, uint32_t value)
{
	for (uint8_t i = 0; i < 4U; i++) {
		buf[i] = (uint8_t)(value >> (8U * i));
	}
}

/* Payload as hex in `out` (2 * MAX_DATA_LEN + 1 bytes). Format into a buffer first: the
 * format string then carries no field calls of its own, and `LINE` (below) covers it. */
static void hex8(const uint8_t *data, uint8_t dlc, char *out)
{
	static const char digits[] = "0123456789abcdef";
	uint8_t n = dlc < MAX_DATA_LEN ? dlc : MAX_DATA_LEN;

	for (uint8_t i = 0; i < n; i++) {
		out[2U * i] = digits[data[i] >> 4];
		out[2U * i + 1U] = digits[data[i] & 0x0FU];
	}
	out[2U * n] = '\0';
}

static const char *state_name(enum can_state state)
{
	switch (state) {
	case CAN_STATE_ERROR_ACTIVE:
		return "error_active";
	case CAN_STATE_ERROR_WARNING:
		return "error_warning";
	case CAN_STATE_ERROR_PASSIVE:
		return "error_passive";
	case CAN_STATE_BUS_OFF:
		return "bus_off";
	case CAN_STATE_STOPPED:
		return "stopped";
	default:
		return "other";
	}
}

/* Sleep until slot `slot` (from `start`); after an overrun, fire at once rather than a whole
 * interval late, so one slow print does not move every later frame of the node. */
static void wait_slot(uint64_t start, uint64_t slot, uint64_t step_us)
{
	int64_t target = (int64_t)(start + slot * step_us);
	int64_t wait = target - (int64_t)now_us();

	if (wait > 0) {
		k_sleep(K_TIMEOUT_ABS_US(target));
	}
}

/* Idle forever; nothing polls. */
static void idle(void)
{
	for (;;) {
		k_sleep(K_SECONDS(1));
	}
}

/* ST can register offsets (RM0090: MCR 0x00, MSR 0x04). */
#define MCR_OFFSET        0x00U
#define MSR_OFFSET        0x04U
#define MSR_INAK          0x1U
#define MCR_SLEEP_INRQ    0x10001U
#define WAKE_WAIT_MS      20
#define CAN_BASE(dev)     ((mm_reg_t)(dev == can1 ? 0x40006400U : 0x40006800U))

/* e5 frames go out register side, not through can_send: several of them leave from inside an
 * RX callback, where the driver's timeout argument cannot be trusted, and the model has no
 * frame time, so the mailboxes are free again the moment the frame is written. */
#define CAN_TI0R          0x180U      /* mailbox 0; e5 uses that one only, back to back */
#define MAILBOX_OFF_DT    0x04U
#define MAILBOX_OFF_DL    0x08U
#define MAILBOX_OFF_TI    0x00U
#define TI0R_TXRQ         0x1U
#define TI0R_IDE          (1U << 2)
#define TI0R_STID_POS     21U

static int start_controller(const struct device *dev, const char *name);

static bool wait_init_ack(const struct device *dev)
{
	for (int ms = 0; ms < WAKE_WAIT_MS; ms++) {
		if ((sys_read32(CAN_BASE(dev) + MSR_OFFSET) & MSR_INAK) != 0U) {
			return true;
		}
		k_sleep(K_MSEC(1));
	}
	return false;
}

static int start_controller(const struct device *dev, const char *name)
{
	int ret;

	if (!device_is_ready(dev)) {
		LINE("N%u t=%llu START name=%s ready=0\n", node, now_us(), name);
		return -ENODEV;
	}
	ret = can_set_mode(dev, CAN_MODE_NORMAL);
	if (ret == 0) {
		ret = can_set_bitrate(dev, BITRATE);
	}
	if (ret == 0) {
		sys_write32(MCR_SLEEP_INRQ, CAN_BASE(dev));
		if (!wait_init_ack(dev)) {
			LINE("N%u t=%llu WAKE name=%s inak=0\n", node, now_us(), name);
		}
		ret = can_start(dev);
	}
	LINE("N%u t=%llu START name=%s ready=1 ret=%d\n", node, now_us(), name, ret);
	return ret;
}

/* One filter per id behind a single callback; the id tells the events apart. The mask must not
 * be CAN_STD_ID_MASK with id 0: the model ANDs the register halves into one 32-bit match value
 * and then rejects the frame when `id & mask` differs from the whole value. */
static int add_id_filter(const struct device *dev, uint32_t id, can_rx_callback_t callback,
			 void *user_data)
{
	const struct can_filter filter = {.id = id, .mask = CAN_MATCH_ALL_MASK, .flags = 0U};
	int slot = can_add_rx_filter(dev, callback, user_data, &filter);

	LINE("N%u t=%llu FILTER id=%03x slot=%d\n", node, now_us(), id, slot);
	return slot;
}

/* Every timestamped frame and its arrival at n1. */
static void e1_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	hex8(frame->data, frame->dlc, isr_hex);
	LINE("N%u t=%llu RX id=%03x dlc=%u data=%s\n", node, now_us(), frame->id, frame->dlc, isr_hex);
}

static void e1_send(void)
{
	uint64_t start = now_us();

	for (uint32_t seq = 0; seq < E1_SECONDS * 1000000U / E1_PERIOD_US; seq++) {
		struct can_frame frame = {.id = E1_ID, .dlc = 8};
		uint64_t t = now_us();
		int ret;

		put_u32(&frame.data[0], (uint32_t)t);
		put_u32(&frame.data[4], seq);
		LINE("N%u t=%llu TX id=%03x seq=%u\n", node, t, frame.id, seq);
		ret = can_send(can1, &frame, K_MSEC(100), NULL, NULL);
		LINE("N%u t=%llu TXDONE seq=%u ret=%d\n", node, now_us(), seq, ret);
		wait_slot(start, seq + 1U, E1_PERIOD_US);
	}
	LINE("N%u t=%llu DONE\n", node, now_us());
}

/* Both senders log the same absolute slots, n2 logs exactly when a frame arrives. */
static void e2_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	hex8(frame->data, 4U, isr_hex);
	LINE("N%u t=%llu RX id=%03x data=%s\n", node, now_us(), frame->id, isr_hex);
}

static void e2_send(uint32_t id)
{
	/* relative waits from this node's own now: every node has the same boot offset, so
	 * the packets meet at the same instant even though the machines start staggered */
	uint64_t start = now_us();

	for (uint32_t round = 0; round < E2_SECONDS * 1000000U / E2_STEP_US; round++) {
		struct can_frame frame = {.id = id, .dlc = 8};
		int ret;

		put_u32(frame.data, (uint32_t)now_us());
		put_u32(&frame.data[4], round);
		LINE("N%u t=%llu TX round=%u dlc=%u\n", node, now_us(), round, frame.dlc);
		ret = can_send(can1, &frame, K_MSEC(100), NULL, NULL);
		if (ret != 0) {
			LINE("N%u t=%llu TXERR round=%u ret=%d\n", node, now_us(), round, ret);
		}
		wait_slot(start, round + 1U, E2_STEP_US);
	}
	LINE("N%u t=%llu DONE\n", node, now_us());
}

/* Source: std 0x300 with its send time in the payload, an id neither bus carries otherwise. */
static void e3_source(void)
{
	uint64_t start = now_us();

	for (uint32_t seq = 0; seq < E3_SECONDS * 1000000U / E3_PERIOD_US; seq++) {
		struct can_frame frame = {.id = E3_ID, .dlc = 8};
		uint64_t t = now_us();
		int ret;

		put_u32(&frame.data[0], (uint32_t)t);
		put_u32(&frame.data[4], seq);
		LINE("N%u t=%llu TX id=%03x seq=%u\n", node, now_us(), frame.id, seq);
		ret = can_send(can1, &frame, K_MSEC(100), NULL, NULL);
		if (ret != 0) {
			LINE("N%u t=%llu TXERR seq=%u ret=%d\n", node, now_us(), seq, ret);
		}
		wait_slot(start, seq + 1U, E3_PERIOD_US);
	}
	LINE("N%u t=%llu DONE\n", node, now_us());
}

K_MSGQ_DEFINE(e3_queue, sizeof(struct can_frame), E3_QUEUE_DEPTH, QUEUE_ALIGN);

K_THREAD_STACK_DEFINE(e3_stack, E3_STACK);
static struct k_thread e3_thread;

/* Every gateway receive, source or own output: neither bus hears the other node's hub, so the
 * only line for an id that arrives twice is the echo on the bus it came from. This keeps the
 * frame id on loan until the forward thread knows whether to keep it. */
static void e3_gateway_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
	uint64_t t = now_us();

	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	hex8(frame->data, frame->dlc, isr_hex);
	if (frame->id > E3_ID + E3_STEP) {
		LINE("N%u t=%llu ECHO id=%03x dlc=%u data=%s\n", node, t, frame->id, frame->dlc,
		     isr_hex);
		return;
	}
	LINE("N%u t=%llu RX id=%03x dlc=%u q=%d data=%s\n", node, t, frame->id, frame->dlc,
	     k_msgq_num_used_get(&e3_queue), isr_hex);
	put_u32(&frame->data[0], (uint32_t)t);
	(void)k_msgq_put(&e3_queue, frame, K_NO_WAIT);
}

/* Forward thread: sends each queued frame on can2 with id + 0x1FF, one forwarded line each. */
static void e3_forward(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1);
	ARG_UNUSED(p2);
	ARG_UNUSED(p3);

	for (;;) {
		struct can_frame frame;
		int ret;

		k_msgq_get(&e3_queue, &frame, K_FOREVER);
		frame.id += E3_STEP;
		ret = can_send(can2, &frame, K_MSEC(100), NULL, NULL);
		if (ret != 0) {
			LINE("N%u t=%llu FWDERR id=%03x ret=%d q=%d\n", node, now_us(), frame.id, ret,
			     k_msgq_num_used_get(&e3_queue));
		}
		LINE("N%u t=%llu FWD id=%03x ret=%d\n", node, now_us(), frame.id, ret);
	}
}

static void e3_sink_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	/* the first frame can land before main's filter exists: drop it, it is no hop loss */
	if (k_msgq_num_used_get(&e3_queue) >= E3_QUEUE_DEPTH) {
		k_msgq_purge(&e3_queue);
	}
	hex8(frame->data, frame->dlc, isr_hex);
	LINE("N%u t=%llu RX id=%03x dlc=%u data=%s\n", node, now_us(), frame->id, frame->dlc, isr_hex);
}

/* Ten unacknowledged frames; the return code and the state around each one. */
static void e4_alone(void)
{
	uint64_t start = now_us();

	for (uint32_t seq = 0; seq < E4_FRAMES; seq++) {
		struct can_frame frame = {.id = E4_ID, .dlc = 8};
		struct can_bus_err_cnt cnt = {0};
		enum can_state state = CAN_STATE_STOPPED;
		int ret;

		put_u32(&frame.data[0], (uint32_t)seq);
		ret = can_get_state(can1, &state, &cnt);
		LINE("N%u t=%llu BEFORE seq=%u get=%d state=%s tec=%u rec=%u\n", node, now_us(), seq,
		     ret, state_name(state), cnt.tx_err_cnt, cnt.rx_err_cnt);
		ret = can_send(can1, &frame, K_MSEC(100), NULL, NULL);
		LINE("N%u t=%llu SEND seq=%u ret=%d\n", node, now_us(), seq, ret);
		ret = can_get_state(can1, &state, &cnt);
		LINE("N%u t=%llu AFTER seq=%u get=%d state=%s tec=%u rec=%u\n", node, now_us(), seq,
		     ret, state_name(state), cnt.tx_err_cnt, cnt.rx_err_cnt);
		wait_slot(start, seq + 1U, E4_GAP_US);
	}
	LINE("N%u t=%llu DONE\n", node, now_us());
}

/* e5 frame start time in mailbox 0 of `dev`, then the request bit: the hub takes it at once. */
static void e5_send_one(const struct device *dev, uint32_t id, uint64_t t)
{
	mm_reg_t mailbox = CAN_BASE(dev) + CAN_TI0R;

	sys_write32(1U | (uint32_t)t << 16U, mailbox + MAILBOX_OFF_DT);
	sys_write32((uint32_t)node << 4, mailbox + MAILBOX_OFF_DL); /* unused, carries the sender */
	sys_write32(id << TI0R_STID_POS | TI0R_TXRQ, mailbox + MAILBOX_OFF_TI);
}

static const uint32_t e5_own_id(void)
{
	return E5_BASE_ID + node;
}

/* Frames received from hub A wait here for the sender thread's second half of the period. */
static struct k_spinlock e5_relay_lock;
static uint32_t e5_relay_ids[E5_SENDERS];
static uint8_t e5_relay_count;

/* Sender: own frame in the first half of the period, the other senders' frames relayed on can2
 * in the second half, one per slot (node * E5_SENDERS + j) so the counter's 3-deep FIFO sees
 * them spread out instead of overrunning. */
static void e5_relay_flush(uint64_t t)
{
	uint32_t ids[E5_SENDERS];
	uint8_t n;
	k_spinlock_key_t key = k_spin_lock(&e5_relay_lock);

	n = e5_relay_count;
	if (n > E5_SENDERS) {
		n = E5_SENDERS;
	}
	for (uint32_t j = 0; j < n; j++) {
		ids[j] = e5_relay_ids[j];
	}
	e5_relay_count = 0;
	k_spin_unlock(&e5_relay_lock, key);
	for (uint32_t j = 0; j < n; j++) {
		uint64_t target = t + E5_RELAY_SLOT_US +
				  (uint64_t)(node * E5_SENDERS + j) * E5_RELAY_SPACING_US;

		k_sleep(K_TIMEOUT_ABS_US(target));
		e5_send_one(can2, ids[j], now_us());
	}
}

static void e5_send(void)
{
	uint32_t id = E5_BASE_ID + node;
	uint64_t start = now_us();

	for (uint32_t seq = 0; seq < (uint32_t)e5_seconds * 1000000U / E5_PERIOD_US; seq++) {
		uint64_t t = now_us();

		LINE("N%u t=%llu TX id=%03x seq=%u\n", node, t, id, seq);
		e5_send_one(can1, id, t);
		k_sleep(K_TIMEOUT_ABS_US(t + E5_RELAY_SLOT_US));
		e5_relay_flush(t);
		wait_slot(start, seq + 1U, E5_PERIOD_US);
	}
	LINE("N%u t=%llu DONE\n", node, now_us());
}

/* One frame from hub A recorded for relay on hub B (can2): the three senders other than the
 * frame's own each relay it, so the counter on hub B sees every frame three times. The node's
 * own id is skipped in case a hub echo ever returns it. */
static void e5_relay_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
	k_spinlock_key_t key;

	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	if (frame->id == e5_own_id()) {
		return;
	}
	key = k_spin_lock(&e5_relay_lock);
	if (e5_relay_count < E5_SENDERS) {
		e5_relay_ids[e5_relay_count++] = frame->id;
	}
	k_spin_unlock(&e5_relay_lock, key);
}

/* Counter, alone on hub B (can1): one line per second, copy-then-clear callback. It sends
 * nothing, so no loopback; an empty line is a quiet second. */
static uint32_t e5_counts[0x10]; /* one slot per low id nibble */

static void e5_count_rx(const struct device *dev, struct can_frame *frame, void *user_data)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	e5_counts[frame->id & 0x0FU]++;
}

static void e5_count(void)
{
	static uint32_t snap[0x10]; /* kept across the sleeps, hence static */
	char line[128];

	for (uint32_t sec = 1; sec <= e5_seconds; sec++) {
		uint32_t sum = 0;
		uint64_t t;
		int len;

		k_sleep(K_TIMEOUT_ABS_US((uint64_t)sec * 1000000ULL + E5_COUNT_PHASE_US));
		t = now_us();
		for (uint32_t i = 0; i < E5_SENDERS; i++) {
			snap[i] = e5_counts[i];
			e5_counts[i] = 0;
			sum += snap[i];
		}
		len = snprintk(line, sizeof(line), "N%u t=%llu COUNT sec=%u", node, t, sec);
		for (uint32_t i = 0; i < E5_SENDERS; i++) {
			if (len > 0 && (size_t)len < sizeof(line)) {
				len += snprintk(&line[len], sizeof(line) - (size_t)len, " 0x%03x=%u",
						E5_BASE_ID + i, snap[i]);
			}
		}
		if (len > 0 && (size_t)len < sizeof(line)) {
			(void)snprintk(&line[len], sizeof(line) - (size_t)len, " all=%u\n", sum);
		}
		LINE("%s", line);
	}
	LINE("N%u t=%llu DONE\n", node, now_us());
}

/* One group filter for ids 0x400..0x403 (mask 0x7FC). The model's 16-bit id/mask bank leaves an
 * unused second half all zeros, and a zero mask matches every frame, so one filter avoids the
 * empty half (and stays in bank 7); the callback sorts out the node's own id. */
#define E5_GROUP_MASK 0x7FCU

static void e5_register_filters(const struct device *dev)
{
	const struct can_filter filter = {.id = E5_BASE_ID, .mask = E5_GROUP_MASK, .flags = 0U};
	int slot = can_add_rx_filter(dev, node == E5_COUNTER ? e5_count_rx : e5_relay_rx, NULL,
				     &filter);

	LINE("N%u t=%llu FILTER id=%03x slot=%d\n", node, now_us(), filter.id, slot);
}

int main(void)
{
	const uint32_t role = ROLE;

	node = (uint8_t)(role & 0xFFU);
	experiment = (uint8_t)((role >> 8) & 0xFFU);
	nodes = (uint8_t)((role >> NODES_SHIFT) & 0xFFU);
	if (nodes == 0U) {
		nodes = DEFAULT_NODES;
	}
	e5_seconds = (uint8_t)((role >> SECONDS_SHIFT) & 0xFFU);
	if (e5_seconds == 0U) {
		e5_seconds = E5_SECONDS;
	}
	LINE("N%u t=%llu BOOT exp=%u\n", node, now_us(), experiment);

	if (start_controller(can1, "can1") != 0) {
		idle();
	}
	switch (experiment) {
	case 3:
		if (node == 1U) { /* the gateway is the only e3 node with a second bus */
			if (start_controller(can2, "can2") != 0) {
				idle();
			}
		}
		break;
	case 5: /* every e5 node relays on can2; the counter also receives on it */
		if (start_controller(can2, "can2") != 0) {
			idle();
		}
		break;
	default:
		break;
	}

	switch (experiment) {
	case 1:
		(void)add_id_filter(can1, E1_ID, e1_rx, NULL);
		if (node == 0U) {
			e1_send();
		}
		break;
	case 2:
		if (node == 2U) {
			(void)add_id_filter(can1, E2_N0_ID, e2_rx, NULL);
			(void)add_id_filter(can1, E2_N1_ID, e2_rx, NULL);
		} else {
			e2_send(node == 0U ? E2_N0_ID : E2_N1_ID);
		}
		break;
	case 3:
		if (node == 0U) {
			e3_source();
		} else if (node == 1U) {
			(void)add_id_filter(can1, E3_ID, e3_gateway_rx, NULL);
			(void)add_id_filter(can1, E3_ID + E3_STEP, e3_gateway_rx, NULL);
			(void)k_thread_create(&e3_thread, e3_stack, K_THREAD_STACK_SIZEOF(e3_stack),
					      e3_forward, NULL, NULL, NULL, K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
		} else if (node == 2U) {
			(void)add_id_filter(can1, E3_ID + E3_STEP, e3_sink_rx, NULL);
		}
		break;
	case 4:
		if (node == 0U) {
			e4_alone();
		}
		break;
	case 5:
		if (node < E5_COUNTER) {
			e5_register_filters(can1);
			e5_send();
		} else {
			e5_register_filters(can1); /* n4's can1 is the one on hub B */
			e5_count();
		}
		break;
	default:
		LINE("N%u t=%llu ERR unknown_experiment\n", node, now_us());
		break;
	}
	idle();
	return 0;
}