/* The PDU (n5): contactors, precharge, the drive profile's demand and the current limits.
 *
 * Links: USART1 is the BMU link (the `pdu` hub to n0), UART4 the physics hub (n1..n5), USART2
 * the log. Every 10 ms on UART4 the PDU broadcasts the *inputs* of the pack (frame 0x20,
 * addr 0, tick u32 BE, contactor, discharge and charge limit in 0.1 A BE); the CMUs step their
 * own copy of the pack on it and the PDU keeps one too for the pack voltage. Every frame in
 * and out is logged as the CMUs log theirs (RX/TX with this node's clock) and every contactor
 * change as CONT state=<s> bus=<10mV>.
 *
 * Precharge: the bus voltage rises towards the pack voltage with a fixed RC (tau 60 ms). A
 * main contactor never closes while the bus is below 90 % of the pack: the request logs
 * INRUSH_BLOCKED and the PDU stays in precharge. F6: the first precharge relay does not close
 * (the bus stays at 0 V); a later precharge after all was opened closes it. No LIMITS for
 * 500 ms opens everything and logs WATCHDOG.
 *
 * The 10 ms tick only takes atomics, steps the pack and broadcasts; the RX, TX and log threads
 * poll their rings every POLL_MS (k_sem_give cannot be called from the UART interrupt), so the
 * tick keeps its 10 ms grid.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "common/chain_frame.h"
#include "common/pack_model.h"
#include "common/stimulus.h"

#define ROLE_ADDRESS 0x080FC000UL
#define PHYS_CMD_INPUTS 0x20u
#define PHYS_PERIOD_MS 10
/* Precharge RC: tau = 60 ms, so the bus covers 1/6 of the gap to the pack voltage per 10 ms. */
#define PRECHARGE_TAU_MS 60u
#define PRECHARGE_DIV (PRECHARGE_TAU_MS / PHYS_PERIOD_MS)
#define INRUSH_NUM 9u
#define INRUSH_DEN 10u
#define WATCHDOG_MS 500
#define LIMITS_DELAY_MS 20
/* The no-BMU limits of trusted/tools/pack_sim.py in the wire unit of 0.1 A: 60 A out, 12 A in. */
#define DEFAULT_DIS_DA 600u
#define DEFAULT_CHG_DA 120u

#define PDU_CMD_CONTACTORS 0x10u
#define PDU_CMD_LIMITS 0x11u
#define PDU_CMD_STATUS 0x12u
#define PDU_CMD_GET_BUS 0x13u

#define PDU_STATE_OFF 0u
#define PDU_STATE_PRECHARGE 1u
#define PDU_STATE_RUN 2u
#define PDU_STATE_RUN_PRECHARGE_OPEN 3u

#define FRAME_GAP_US 1000
/* The threads poll their ring at least this often; the tick wakes them as well. */
#define POLL_MS 1

struct txrec {
	uint8_t n;
	uint8_t d[CHAIN_MAX_FRAME];
};

struct logrec {
	uint8_t n;
	char text[192];
};

/* A ring each, not a k_msgq: k_msgq_put only wakes its waiter when the queue was empty, and the
 * threads poll their rings anyway so an interrupt-queued frame is never left behind. */
struct txring {
	uint16_t head;
	uint16_t tail;
	struct txrec slot[32];
};
struct logring {
	uint16_t head;
	uint16_t tail;
	struct logrec slot[64];
};

static struct txring tx_ring;
static struct txring rx_ring;
static struct logring log_ring;
static struct k_sem tx_sem;
static struct k_sem rx_sem;
static struct k_sem log_sem;

static const struct device *const phys_dev = DEVICE_DT_GET(DT_NODELABEL(uart4));
static const struct device *const bmu_dev = DEVICE_DT_GET(DT_NODELABEL(usart1));

static struct pack_params pack_params;
static struct pack_state pack_state;
static struct pack_inputs pack_inputs;

static uint32_t phys_tick;
static atomic_t phys_contactor = ATOMIC_INIT(PDU_STATE_OFF); /* the state announced on UART4 */
static atomic_t phys_dis = ATOMIC_INIT(DEFAULT_DIS_DA);      /* applied limits, 0.1 A */
static atomic_t phys_chg = ATOMIC_INIT(DEFAULT_CHG_DA);

static atomic_t state = ATOMIC_INIT(PDU_STATE_OFF); /* the state the relays reached */
static atomic_t bus_10mv;
static atomic_t failed_first = ATOMIC_INIT(0); /* F6: the first precharge relay stays open */
static atomic_t fault_used = ATOMIC_INIT(0);   /* F6 has been injected once */
static atomic_t limit_pending = ATOMIC_INIT(0);
static atomic_t pend_word;
static int64_t limit_at_ms;
static bool watchdog_active;
static int64_t last_limits_ms;

static uint8_t rx_buf[CHAIN_MAX_FRAME];
static size_t rx_got;
static uint32_t rx_last_us;
static int64_t rx_last_ms;

static void log_line(const char *text)
{
	struct logrec r;

	r.n = (uint8_t)strlen(text);
	if (r.n >= sizeof(r.text)) {
		r.n = (uint8_t)(sizeof(r.text) - 1u);
	}
	memcpy(r.text, text, r.n);
	r.text[r.n] = '\0';
	if ((uint16_t)(log_ring.tail - log_ring.head) >= ARRAY_SIZE(log_ring.slot)) {
		printk("%s\n", text);
		return;
	}
	log_ring.slot[log_ring.tail % ARRAY_SIZE(log_ring.slot)] = r;
	log_ring.tail++;
}

static void log_thread(void *a, void *b, void *c)
{
	struct logrec r;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		k_sem_take(&log_sem, K_MSEC(POLL_MS));
		while (log_ring.head != log_ring.tail) {
			r = log_ring.slot[log_ring.head % ARRAY_SIZE(log_ring.slot)];
			log_ring.head++;
			if (r.n != 0) {
				printk("%s\n", r.text);
			}
		}
	}
}

static inline uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void log_frame(const char *dir, uint32_t t_us, const uint8_t *f, size_t len)
{
	static const char hex[] = "0123456789abcdef";
	char text[192];
	int k = snprintk(text, sizeof(text), "%s t_us=%u ", dir, t_us);

	for (size_t i = 0; i < len && k < (int)sizeof(text) - 3; i++) {
		text[k++] = hex[f[i] >> 4];
		text[k++] = hex[f[i] & 0x0Fu];
	}
	text[k] = '\0';
	log_line(text);
}

/* The M4F has only a single-precision FPU and nothing else uses the BMU line: the TX thread
 * writes the frames back to back. */
static void tx_thread(void *a, void *b, void *c)
{
	struct txrec t;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		k_sem_take(&tx_sem, K_MSEC(POLL_MS));
		while (tx_ring.head != tx_ring.tail) {
			t = tx_ring.slot[tx_ring.head % ARRAY_SIZE(tx_ring.slot)];
			tx_ring.head++;
			log_frame("TX", now_us(), t.d, t.n);
			for (uint8_t i = 0; i < t.n; i++) {
				uart_poll_out(bmu_dev, t.d[i]);
			}
		}
	}
}

static void send_frame(uint8_t cmd, const uint8_t *payload, size_t n)
{
	struct txrec t = {.n = (uint8_t)chain_frame_build(cmd, 0, payload, n, t.d)};

	if ((uint16_t)(tx_ring.tail - tx_ring.head) >= ARRAY_SIZE(tx_ring.slot)) {
		printk("TXQFULL\n");
		return;
	}
	tx_ring.slot[tx_ring.tail % ARRAY_SIZE(tx_ring.slot)] = t;
	tx_ring.tail++;
}

static uint32_t pack_v10(void)
{
	/* pack_voltage_10mv reads 16 doubles: a torn read would only skew one INRUSH check by
	 * one step, and k_sem_take cannot be called from the timer interrupt. */
	return pack_voltage_10mv(&pack_state);
}

static uint16_t get_be16(const uint8_t *p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static void log_cont(uint8_t s, uint32_t bus)
{
	char text[48];

	snprintk(text, sizeof(text), "CONT state=%u bus=%u", s, (unsigned)bus);
	log_line(text);
}

static bool bus_ready(void)
{
	return pack_v10() * INRUSH_NUM <= (uint32_t)atomic_get(&bus_10mv) * INRUSH_DEN;
}

/* F6: the first precharge relay does not close; every later precharge (after the all-open)
 * does. The fault is one-shot per boot. */
static void set_precharge_fault(uint8_t from, uint8_t want)
{
	if (want == PDU_STATE_PRECHARGE && from != PDU_STATE_PRECHARGE) {
		if (atomic_get(&fault_used) == 0) {
			atomic_set(&fault_used, 1);
			atomic_set(&failed_first, 1);
		} else {
			atomic_set(&failed_first, 0);
		}
	} else if (want == PDU_STATE_RUN || want == PDU_STATE_RUN_PRECHARGE_OPEN) {
		atomic_set(&failed_first, 0);
	}
}

/* CONTACTORS: a main state needs the bus at 90 % of the pack, else the PDU logs INRUSH_BLOCKED
 * and stays in precharge. The answer carries the state reached and the bus voltage. */
static void handle_contactors(uint8_t want)
{
	uint8_t cur = (uint8_t)atomic_get(&state);
	uint32_t bus = (uint32_t)atomic_get(&bus_10mv);
	uint8_t rsp[3];

	if (want > PDU_STATE_RUN_PRECHARGE_OPEN) {
		log_line("PDU_BAD");
		return;
	}
	set_precharge_fault(cur, want);
	if ((want == PDU_STATE_RUN || want == PDU_STATE_RUN_PRECHARGE_OPEN) && !bus_ready()) {
		log_line("INRUSH_BLOCKED");
		want = PDU_STATE_PRECHARGE;
	}
	if (want != cur) {
		char text[48];

		if (want == PDU_STATE_OFF && (cur == PDU_STATE_RUN || cur == PDU_STATE_RUN_PRECHARGE_OPEN)) {
			snprintk(text, sizeof(text), "OPEN t=%u", now_us());
			log_line(text);
		}
		atomic_set(&state, want);
		log_cont(want, bus);
	}
	rsp[0] = want;
	rsp[1] = (uint8_t)(bus >> 8);
	rsp[2] = (uint8_t)bus;
	send_frame((uint8_t)(0x80u | PDU_CMD_CONTACTORS), rsp, sizeof(rsp));
}

static void handle_limits(const uint8_t *p, size_t n)
{
	int64_t now = k_uptime_get();

	limit_at_ms = now + LIMITS_DELAY_MS;
	last_limits_ms = now;
	watchdog_active = true;
	atomic_set(&limit_pending, 0); /* a pending frame's atomics are rewritten below */
	atomic_set(&pend_word, (int)(((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
				     ((uint32_t)p[2] << 8) | (uint32_t)p[3]));
	atomic_set(&limit_pending, 1);
	send_frame((uint8_t)(0x80u | PDU_CMD_LIMITS), p, n);
}

static void handle_status(const uint8_t *p)
{
	uint16_t soc10 = (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
	uint16_t mn = (uint16_t)(((uint16_t)p[2] << 8) | p[3]);
	uint16_t mx = (uint16_t)(((uint16_t)p[4] << 8) | p[5]);
	int16_t t = (int16_t)(((uint16_t)p[6] << 8) | p[7]);
	int16_t dem;
	char text[96];
	uint8_t rsp[2];

	dem = (int16_t)(pack_demand_a(&pack_params, pack_state.tick) * PACK_CURRENT_DA_SCALE);
	snprintk(text, sizeof(text), "STATUS soc=%u min=%u max=%u t=%d flags=%u", soc10, mn, mx, t,
		 p[8]);
	log_line(text);
	rsp[0] = (uint8_t)((uint16_t)dem >> 8);
	rsp[1] = (uint8_t)(uint16_t)dem;
	send_frame((uint8_t)(0x80u | PDU_CMD_STATUS), rsp, sizeof(rsp));
}

static void handle_get_bus(void)
{
	uint32_t bus = (uint32_t)atomic_get(&bus_10mv);
	int16_t cur;
	uint8_t rsp[4];

	cur = pack_current_da(&pack_state);
	rsp[0] = (uint8_t)(bus >> 8);
	rsp[1] = (uint8_t)bus;
	rsp[2] = (uint8_t)((uint16_t)cur >> 8);
	rsp[3] = (uint8_t)(uint16_t)cur;
	send_frame((uint8_t)(0x80u | PDU_CMD_GET_BUS), rsp, sizeof(rsp));
}

static void handle_frame(const struct txrec *r)
{
	struct chain_frame fr;

	if (chain_frame_parse(r->d, r->n, &fr) != 0 || fr.addr != 0) {
		log_line("PDU_BAD");
		return;
	}
	switch (fr.cmd) {
	case PDU_CMD_CONTACTORS:
		if (fr.payload_len != 1) {
			log_line("PDU_BAD");
			return;
		}
		handle_contactors(fr.payload[0]);
		break;
	case PDU_CMD_LIMITS:
		if (fr.payload_len != 4) {
			log_line("PDU_BAD");
			return;
		}
		{
			char text[64];

			handle_limits(fr.payload, fr.payload_len);
			snprintk(text, sizeof(text), "LIMITS dis=%u chg=%u", get_be16(&fr.payload[0]),
				 get_be16(&fr.payload[2]));
			log_line(text);
		}
		break;
	case PDU_CMD_STATUS:
		if (fr.payload_len != 9) {
			log_line("PDU_BAD");
			return;
		}
		handle_status(fr.payload);
		break;
	case PDU_CMD_GET_BUS:
		if (fr.payload_len != 0) {
			log_line("PDU_BAD");
			return;
		}
		handle_get_bus();
		break;
	default:
		log_line("PDU_BAD");
		break;
	}
}

static void rx_thread(void *a, void *b, void *c)
{
	struct txrec r;

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	while (true) {
		k_sem_take(&rx_sem, K_MSEC(POLL_MS));
		while (rx_ring.head != rx_ring.tail) {
			r = rx_ring.slot[rx_ring.head % ARRAY_SIZE(rx_ring.slot)];
			rx_ring.head++;
			handle_frame(&r);
		}
	}
}

/* A complete frame, or the quiet gap after a broken one: log it and hand it to the RX thread. */
static void line_closed(void)
{
	size_t got = rx_got;
	struct txrec r = {.n = (uint8_t)got};

	rx_got = 0;
	memcpy(r.d, rx_buf, got);
	log_frame("RX", now_us(), r.d, got);
	if ((uint16_t)(rx_ring.tail - rx_ring.head) >= ARRAY_SIZE(rx_ring.slot)) {
		printk("RXQFULL\n");
		return;
	}
	rx_ring.slot[rx_ring.tail % ARRAY_SIZE(rx_ring.slot)] = r;
	rx_ring.tail++;
}

static void rx_byte(uint8_t b)
{
	uint32_t t = now_us();

	if (rx_got > 0 && t - rx_last_us > FRAME_GAP_US) {
		line_closed();
	}
	rx_last_us = t;
	rx_last_ms = k_uptime_get();
	if (rx_got >= sizeof(rx_buf)) {
		line_closed();
	}
	rx_buf[rx_got++] = b;
	if (rx_got >= 4 && rx_buf[0] == CHAIN_SYNC) {
		size_t len = rx_buf[1];

		if (len >= CHAIN_MIN_LEN && len <= CHAIN_MAX_PAYLOAD && rx_got >= len + 4u) {
			line_closed();
		}
	} else if (rx_got >= 4) {
		line_closed(); /* bad sync: no answer, PDU_BAD */
	}
}

static void uart_isr(const struct device *dev, void *user_data)
{
	ARG_UNUSED(user_data);
	if (!uart_irq_update(dev) || !uart_irq_rx_ready(dev)) {
		return;
	}
	for (;;) {
		uint8_t b;
		int got = uart_fifo_read(dev, &b, 1);

		if (got <= 0) {
			break;
		}
		rx_byte(b);
	}
}

/* The 10 ms step: the pending LIMITS, the watchdog, the pack copy (pack voltage), the
 * precharge RC on the current state, then the physics broadcast of the applied inputs. */
static void tick(struct k_timer *timer)
{
	int64_t now_ms = k_uptime_get();
	uint8_t st;
	uint16_t dis;
	uint16_t chg;
	uint32_t pv;
	uint32_t bus;
	uint8_t p[9];

	ARG_UNUSED(timer);
	if (now_ms >= limit_at_ms && atomic_get(&limit_pending) == 1) {
		int word = atomic_get(&pend_word);

		atomic_set(&phys_dis, (int)(((uint32_t)word >> 16) & 0xFFFFu));
		atomic_set(&phys_chg, (int)((uint32_t)word & 0xFFFFu));
		atomic_set(&limit_pending, 0);
	}
	if (rx_got > 0 && now_ms - rx_last_ms > 1 && now_us() - rx_last_us > FRAME_GAP_US) {
		line_closed();
	}
	if (watchdog_active && atomic_get(&limit_pending) == 0 &&
	    now_ms - last_limits_ms >= WATCHDOG_MS) {
		watchdog_active = false;
		log_line("WATCHDOG");
		if ((uint8_t)atomic_get(&state) != PDU_STATE_OFF) {
			uint8_t before = (uint8_t)atomic_get(&state);
			char text[48];

			if (before == PDU_STATE_RUN || before == PDU_STATE_RUN_PRECHARGE_OPEN) {
				snprintk(text, sizeof(text), "OPEN t=%u", now_us());
				log_line(text);
			}
			atomic_set(&state, PDU_STATE_OFF);
			log_cont(PDU_STATE_OFF, (uint32_t)atomic_get(&bus_10mv));
		}
	}
	st = (uint8_t)atomic_get(&state);
	dis = (uint16_t)atomic_get(&phys_dis);
	chg = (uint16_t)atomic_get(&phys_chg);
	pack_inputs.contactor = st;
	pack_inputs.dis_limit_a = (double)dis / PACK_CURRENT_DA_SCALE;
	pack_inputs.chg_limit_a = (double)chg / PACK_CURRENT_DA_SCALE;
	pack_step(&pack_state, &pack_params, &pack_inputs);
	{
		/* Trusted replay event: the contactor state, limits and true pack current this
		 * step actually applied, stamped with the physics tick of that step. */
		char atext[80];

		snprintk(atext, sizeof(atext), "APPLY tick=%u c=%u dis=%u chg=%u i=%d", phys_tick,
			 st, dis, chg, (int)pack_current_da(&pack_state));
		log_line(atext);
	}
	pv = pack_voltage_10mv(&pack_state);
	bus = (uint32_t)atomic_get(&bus_10mv);
	if (phys_tick % 100 == 0) {
		printk("DBG st=%u fail=%d bus=%u pv=%u\n", st, (int)atomic_get(&failed_first),
		       (unsigned)bus, (unsigned)pv);
	}
	if (st == PDU_STATE_PRECHARGE && atomic_get(&failed_first) == 0) {
		uint32_t gap = pv > bus ? pv - bus : 0u;
		uint32_t rise = gap == 0u ? 0u : (gap + PRECHARGE_DIV - 1u) / PRECHARGE_DIV;

		bus += rise;
		if (bus > pv) {
			bus = pv;
		}
	} else if (st == PDU_STATE_PRECHARGE) {
		bus = 0u; /* F6: the relay is open, the bus stays at 0 V */
	} else if (st == PDU_STATE_RUN || st == PDU_STATE_RUN_PRECHARGE_OPEN) {
		bus = pv;
	} else {
		bus = 0u;
	}
	atomic_set(&bus_10mv, (int)bus);
	atomic_set(&phys_contactor, st);

	p[0] = (uint8_t)(phys_tick >> 24);
	p[1] = (uint8_t)(phys_tick >> 16);
	p[2] = (uint8_t)(phys_tick >> 8);
	p[3] = (uint8_t)phys_tick;
	p[4] = st;
	p[5] = (uint8_t)(dis >> 8);
	p[6] = (uint8_t)dis;
	p[7] = (uint8_t)(chg >> 8);
	p[8] = (uint8_t)chg;
	{
		char text[64];
		uint8_t f[CHAIN_MAX_FRAME];
		size_t n;

		snprintk(text, sizeof(text), "PHYS tick=%u c=%u dis=%u chg=%u", phys_tick, st, dis, chg);
		log_line(text);
		n = chain_frame_build(PHYS_CMD_INPUTS, 0, p, sizeof(p), f);
		for (size_t i = 0; i < n; i++) {
			uart_poll_out(phys_dev, f[i]);
		}
	}
	phys_tick++;
}

K_THREAD_DEFINE(tx_id, 1024, tx_thread, NULL, NULL, NULL, 8, 0, 0);
K_THREAD_DEFINE(rx_id, 2048, rx_thread, NULL, NULL, NULL, 9, 0, 0);
K_THREAD_DEFINE(log_id, 1536, log_thread, NULL, NULL, NULL, 14, 0, 0);

int main(void)
{
	static const struct uart_config cfg = {
		.baudrate = 115200,
		.parity = UART_CFG_PARITY_NONE,
		.stop_bits = UART_CFG_STOP_BITS_1,
		.data_bits = UART_CFG_DATA_BITS_8,
		.flow_ctrl = UART_CFG_FLOW_CTRL_NONE,
	};
	static struct k_timer tick_timer;

	if (!device_is_ready(phys_dev) || uart_configure(phys_dev, &cfg) != 0 ||
	    !device_is_ready(bmu_dev) || uart_configure(bmu_dev, &cfg) != 0) {
		printk("C NOFORMAT PDU\n");
		return 0;
	}
	uart_irq_callback_user_data_set(bmu_dev, uart_isr, NULL);
	uart_irq_rx_enable(bmu_dev);
	k_sem_init(&tx_sem, 0, 1);
	k_sem_init(&rx_sem, 0, 1);
	k_sem_init(&log_sem, 0, 1);
	stimulus_load((const uint32_t *)STIMULUS_ADDRESS);
	stimulus_pack_params(&pack_params);
	pack_init(&pack_state, &pack_params);
	memset(&pack_inputs, 0, sizeof(pack_inputs));
	last_limits_ms = k_uptime_get();
	k_timer_init(&tick_timer, tick, NULL);
	k_timer_start(&tick_timer, K_NO_WAIT, K_MSEC(PHYS_PERIOD_MS));
	printk("C READY\n");
	printk("STIM seed=%u sum=%08x\n", stimulus.seed, stimulus.sum);
	while (true) {
		k_sleep(K_SECONDS(1));
	}
	return 0;
}