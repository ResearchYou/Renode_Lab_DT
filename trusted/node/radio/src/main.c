/* CarpatSat trusted radio and ground station.
 *
 * Sends the telecommands of the plan (5-frame segments on 0x300/0x301, 2 ms apart) at their T
 * times or on their S anchors, with the MAC bytes already in the plan page
 * (plan_page.h).  Receives the OBC's telemetry
 * on 0x310/0x311, reassembles it, logs every raw frame and every packet, and prints the ANS/REL
 * marker lines the power-cut hook of gen_resc.py waits for on USART2.  The ANS line is printed
 * right after the complete ACK (code 0) of a cut command has arrived, or after a 350 ms timeout
 * when no ACK comes (the scripted smoke OBC answers nothing), so both cuts also happen there.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "plan_page.h"

#define ID_EPS 0x100u
#define ID_ORBIT 0x101u
#define ID_RATE 0x110u
#define ID_CMD_HDR 0x300u
#define ID_CMD_DAT 0x301u
#define ID_TLM_HDR 0x310u
#define ID_TLM_DAT 0x311u

#define CUT_ACK_TIMEOUT_MS 350
#define HOLD_MS 300
#define REPEAT_DELAY_MS 150 /* 55.0 % can be reported 300 ms after 54.5 % */
/* Power is back HOLD_MS after a cut and R13 gives the computer 2 s from then. */
#define REPLAY_DELAY_MS 2500
#define NEXT_DELAY_MS 3200

static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));
static K_SEM_DEFINE(wake_sem, 0, 1);

static uint32_t tx_err, rx_bad, rx_frames, rx_violation;
static struct cs_radio_plan plan;

static void log_line(const char *fmt, ...)
{
	char body[320];
	va_list ap;
	unsigned int key;

	va_start(ap, fmt);
	vsnprintf(body, sizeof(body), fmt, ap);
	va_end(ap);
	key = irq_lock();
	printk("%s\n", body);
	irq_unlock(key);
}

static void to_hex(const uint8_t *data, uint8_t len, char *out)
{
	for (uint8_t i = 0; i < len; i++) {
		snprintf(&out[2u * i], 3u, "%02x", data[i]);
	}
	out[2u * len] = '\0';
}

/* ---- telemetry reassembly (0x310 header + 0x311 data frames, 5 bytes each) ---------------- */

struct tlm_msg {
	uint32_t t_ms;
	uint8_t len;
	uint8_t data[20];
};

static struct tlm_msg tlm_q[8];
static volatile uint8_t tlm_head, tlm_tail;
static uint8_t tlm_msgid, tlm_len, tlm_n, tlm_mask;
static uint8_t tlm_buf[20];
static bool tlm_active;

static volatile bool seen_545, seen_550;

static void tlm_push(int64_t now, uint8_t len, const uint8_t *data)
{
	uint8_t next = (uint8_t)((tlm_tail + 1u) % 8u);
	unsigned int key;

	if (next == tlm_head) {
		return; /* queue full: drop */
	}
	key = irq_lock();
	tlm_q[tlm_tail].t_ms = (uint32_t)now;
	tlm_q[tlm_tail].len = len;
	memset(tlm_q[tlm_tail].data, 0, sizeof(tlm_q[tlm_tail].data));
	memcpy(tlm_q[tlm_tail].data, data, len > 20u ? 20u : len);
	tlm_tail = next;
	irq_unlock(key);
	k_sem_give(&wake_sem);
}

static void rx_cb(const struct device *dev, struct can_frame *frame, void *user_data)
{
	uint8_t dlc = frame->dlc > 8u ? 8u : frame->dlc;
	const uint8_t *d = frame->data;
	int64_t now = k_uptime_get();
	char hex[17];

	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	if ((frame->flags & (CAN_FRAME_IDE | CAN_FRAME_RTR)) != 0 || frame->dlc != 8u) {
		rx_bad++;
		return;
	}
	if (frame->id == ID_EPS) {
		if (seen_545 == false && d[0] == 109u) {
			seen_545 = true;
			k_sem_give(&wake_sem);
		}
		if (seen_550 == false && d[0] == 110u) {
			seen_550 = true;
			k_sem_give(&wake_sem);
		}
		return;
	}
	to_hex(d, dlc, hex);
	if (frame->id == ID_CMD_HDR || frame->id == ID_CMD_DAT) {
		/* A node does not receive its own frames: somebody else plays the ground station. */
		rx_violation++;
		log_line("%llu RX id=0x%03x dlc=%u data=%s violation=1", (unsigned long long)now,
			 frame->id, (unsigned)dlc, hex);
		return;
	}
	if (frame->id != ID_TLM_HDR && frame->id != ID_TLM_DAT) {
		return;
	}
	log_line("%llu RX id=0x%03x dlc=%u data=%s", (unsigned long long)now, frame->id,
		 (unsigned)dlc, hex);
	rx_frames++;
	if (frame->id == ID_TLM_HDR) {
		if (d[3] != 0xA5u || d[4] != 0x5Au || d[1] < 1u || d[1] > 20u || d[2] < 1u ||
		    d[2] > 4u) {
			rx_bad++;
			return;
		}
		tlm_active = true;
		tlm_msgid = d[0];
		tlm_len = d[1];
		tlm_n = d[2];
		tlm_mask = 0u;
		memset(tlm_buf, 0, sizeof(tlm_buf));
		return;
	}
	/* data frame */
	if (d[7] != 0x5Au) {
		rx_bad++;
		return;
	}
	if (!tlm_active || d[0] != tlm_msgid || d[1] >= tlm_n || d[1] >= 4u) {
		rx_bad++;
		return;
	}
	uint8_t idx = d[1];
	uint8_t bit = (uint8_t)(1u << idx);

	if ((tlm_mask & bit) != 0u) {
		rx_bad++;
		return;
	}
	uint8_t base = (uint8_t)(idx * 5u);

	for (uint8_t i = 0; i < 5u && base + i < tlm_len; i++) {
		tlm_buf[base + i] = d[2u + i];
	}
	tlm_mask |= bit;
	if (tlm_mask == (uint8_t)((1u << tlm_n) - 1u)) {
		uint8_t len = tlm_len;

		tlm_active = false;
		tlm_push(now, len, tlm_buf);
	}
}

/* ---- CAN transmit --------------------------------------------------------------------------- */

static int send_frame(uint32_t id, const uint8_t d[8])
{
	struct can_frame f = {.id = id, .dlc = 8u, .flags = 0u};
	int rc;

	memcpy(f.data, d, 8u);
	rc = can_send(can, &f, K_MSEC(5), NULL, NULL);
	if (rc != 0) {
		tx_err++;
		log_line("%llu TXERR id=0x%03x rc=%d", (unsigned long long)k_uptime_get(), id, rc);
	}
	return rc;
}

static uint8_t next_msg_id;

static void send_command(int idx, int64_t now)
{
	const struct cs_plan_cmd *c = &plan.cmds[idx];
	uint8_t mid = next_msg_id++;
	uint8_t hdr[8] = {0};
	uint8_t dat[8];
	char hex[41];

	to_hex(c->data, 20u, hex);
	log_line("%llu CMD n=%d t=%llu counter=%u opcode=%u arg=%u expect=%u cut=%u data=%s",
		 (unsigned long long)now, idx, (unsigned long long)now, (unsigned)c->counter,
		 (unsigned)c->opcode, (unsigned)c->arg, (unsigned)c->expect, (unsigned)c->cut, hex);
	hdr[0] = mid;
	hdr[1] = 20u;
	hdr[2] = 4u;
	hdr[3] = 0xA5u;
	hdr[4] = 0x5Au;
	send_frame(ID_CMD_HDR, hdr);
	k_sleep(K_MSEC(2));
	for (uint8_t j = 0; j < 4u; j++) {
		dat[0] = mid;
		dat[1] = j;
		memcpy(&dat[2], &c->data[j * 5u], 5u);
		dat[7] = 0x5Au;
		send_frame(ID_CMD_DAT, dat);
		k_sleep(K_MSEC(2));
	}
}

/* ---- main loop state ------------------------------------------------------------------------ */

static int pending_cut;              /* 0 none, 1 or 2 */
static uint32_t pending_counter;
static int64_t pending_cmd_sent_ms;
static int64_t refuse_sent_ms = -1;
static int64_t cut_ans_ms[3];

static void fire_cut(int cut, int64_t now, uint32_t bad, const char *why)
{
	/* The hook matches the "ANS n=<cut> " and "REL n=<cut> " line prefixes. */
	unsigned int key = irq_lock();

	printk("ANS n=%d t=%u bad=%u\n", cut, (unsigned)(now & 0xFFFFFFFFu), (unsigned)bad);
	irq_unlock(key);
	ARG_UNUSED(why);
	k_sleep(K_TIMEOUT_ABS_MS(now + HOLD_MS));
	key = irq_lock();
	printk("REL n=%d t=%u dt=%u\n", cut, (unsigned)(k_uptime_get() & 0xFFFFFFFFu),
	       (unsigned)HOLD_MS);
	irq_unlock(key);
	cut_ans_ms[cut] = now;
	pending_cut = 0;
}

static void handle_ack(uint32_t counter, uint8_t code, int64_t now)
{
	if (pending_cut != 0 && counter == pending_counter && code == 0u) {
		fire_cut(pending_cut, now, 0u, "ack");
	}
}

static void drain_telemetry(void)
{
	while (tlm_head != tlm_tail) {
		struct tlm_msg msg;
		unsigned int key = irq_lock();

		msg = tlm_q[tlm_head];
		tlm_head = (uint8_t)((tlm_head + 1u) % 8u);
		irq_unlock(key);
		char hex[41];

		to_hex(msg.data, msg.len, hex);
		log_line("%llu TELEM len=%u data=%s", (unsigned long long)msg.t_ms, (unsigned)msg.len, hex);
		if (msg.len >= 7u) {
			uint8_t svc = msg.data[6];

			if (svc == 1u && msg.len >= 12u) {
				uint32_t counter = ((uint32_t)msg.data[7] << 24) |
						   ((uint32_t)msg.data[8] << 16) |
						   ((uint32_t)msg.data[9] << 8) |
						   (uint32_t)msg.data[10];
				uint8_t code = msg.data[11];

				log_line("%llu ACK counter=%u code=%u", (unsigned long long)msg.t_ms,
					 (unsigned)counter, (unsigned)code);
				handle_ack(counter, code, msg.t_ms);
			} else if (svc == 2u && msg.len >= 17u) {
				uint16_t rate = (uint16_t)(((uint16_t)msg.data[9] << 8) |
							   (uint16_t)msg.data[10]);
				uint32_t last = ((uint32_t)msg.data[13] << 24) |
						((uint32_t)msg.data[14] << 16) |
						((uint32_t)msg.data[15] << 8) |
						(uint32_t)msg.data[16];

				log_line("%llu HK mode=%u soc=%u rate=%u sw=%u sun=%u last_counter=%u",
					 (unsigned long long)msg.t_ms, (unsigned)msg.data[7],
					 (unsigned)msg.data[8], (unsigned)rate, (unsigned)msg.data[11],
					 (unsigned)msg.data[12], (unsigned)last);
			}
		}
	}
}

static bool command_ready(int idx, const bool *sent, int64_t now, int64_t *deadline)
{
	const struct cs_plan_cmd *c = &plan.cmds[idx];

	if (sent[idx]) {
		return false;
	}
	switch (c->trigger) {
	case CS_TRIG_TIME:
		if (c->time_ms > (uint32_t)plan.end_ms) {
			return false;
		}
		if (c->time_ms <= (uint32_t)now) {
			return true;
		}
		if (deadline && (int64_t)c->time_ms < *deadline) {
			*deadline = (int64_t)c->time_ms;
		}
		return false;
	case CS_TRIG_SOC545:
		return seen_545;
	case CS_TRIG_SOC550:
		return seen_550;
	case CS_TRIG_AFTER_REFUSE:
		if (refuse_sent_ms < 0) {
			return false;
		}
		if (now >= refuse_sent_ms + REPEAT_DELAY_MS) {
			return true;
		}
		if (deadline && refuse_sent_ms + REPEAT_DELAY_MS < *deadline) {
			*deadline = refuse_sent_ms + REPEAT_DELAY_MS;
		}
		return false;
	case CS_TRIG_CUT1_REPLAY:
	case CS_TRIG_CUT1_NEXT:
	case CS_TRIG_CUT2_REPLAY:
	case CS_TRIG_CUT2_NEXT: {
		int cut = (c->trigger == CS_TRIG_CUT1_REPLAY || c->trigger == CS_TRIG_CUT1_NEXT) ? 1 : 2;
		int64_t off = (c->trigger == CS_TRIG_CUT1_REPLAY || c->trigger == CS_TRIG_CUT2_REPLAY) ?
			      REPLAY_DELAY_MS : NEXT_DELAY_MS;

		if (cut_ans_ms[cut] <= 0) {
			return false;
		}
		if (now >= cut_ans_ms[cut] + off) {
			return true;
		}
		if (deadline && cut_ans_ms[cut] + off < *deadline) {
			*deadline = cut_ans_ms[cut] + off;
		}
		return false;
	}
	default:
		return false;
	}
}

static void setup_can(void)
{
	/* An even number of filters fills every used LabSTMCAN 16-bit bank; the unused 0x7FF slot
	 * keeps the last bank from having a zero mask entry that matches every frame. */
	static const uint32_t ids[] = {ID_EPS,     ID_TLM_HDR, ID_TLM_DAT,
				       ID_CMD_HDR, ID_CMD_DAT, 0x7FFu};

	if (!device_is_ready(can)) {
		log_line("%llu CANERR device=not_ready", (unsigned long long)k_uptime_get());
		return;
	}
	(void)can_set_mode(can, CAN_MODE_NORMAL);
	for (size_t i = 0; i < sizeof(ids) / sizeof(ids[0]); i++) {
		const struct can_filter f = {.id = ids[i], .mask = CAN_STD_ID_MASK, .flags = 0u};

		if (can_add_rx_filter(can, rx_cb, NULL, &f) < 0) {
			log_line("%llu CANERR filter=0x%03x", (unsigned long long)k_uptime_get(),
				 ids[i]);
		}
	}
	if (can_start(can) != 0) {
		log_line("%llu CANERR start", (unsigned long long)k_uptime_get());
	}
}

int main(void)
{
	bool sent[CS_CMD_MAX];
	int64_t now, next;
	enum can_state st;
	struct can_bus_err_cnt ec = {0};

	if (!cs_page_read(CS_NODE_RADIO, &plan, sizeof(plan)) || plan.cmd_count > CS_CMD_MAX) {
		log_line("%llu PLANERR node=radio", (unsigned long long)k_uptime_get());
		return 0;
	}
	for (int i = 0; i < (int)plan.cmd_count; i++) {
		sent[i] = false;
	}
	log_line("%llu BOOT node=radio seed=%u level=%u", (unsigned long long)k_uptime_get(),
		 (unsigned)plan.seed, (unsigned)plan.level);
	setup_can();
	for (;;) {
		now = k_uptime_get();
		drain_telemetry();
		now = k_uptime_get();
		/* timeout of a cut command whose ACK never came */
		if (pending_cut != 0 && now >= pending_cmd_sent_ms + CUT_ACK_TIMEOUT_MS) {
			fire_cut(pending_cut, now, 0u, "timeout");
			now = k_uptime_get();
		}
		if (now >= (int64_t)plan.end_ms) {
			break;
		}
		for (int i = 0; i < (int)plan.cmd_count; i++) {
			if (command_ready(i, sent, now, NULL)) {
				send_command(i, now);
				sent[i] = true;
				if (plan.cmds[i].trigger == CS_TRIG_SOC545) {
					refuse_sent_ms = k_uptime_get();
				}
				if (plan.cmds[i].cut != 0) {
					pending_cut = plan.cmds[i].cut;
					pending_counter = plan.cmds[i].counter;
					pending_cmd_sent_ms = k_uptime_get();
				}
				now = k_uptime_get();
				if (now >= (int64_t)plan.end_ms) {
					break;
				}
			}
		}
		now = k_uptime_get();
		if (now >= (int64_t)plan.end_ms) {
			break;
		}
		next = (int64_t)plan.end_ms;
		if (pending_cut != 0 && pending_cmd_sent_ms + CUT_ACK_TIMEOUT_MS < next) {
			next = pending_cmd_sent_ms + CUT_ACK_TIMEOUT_MS;
		}
		for (int i = 0; i < (int)plan.cmd_count; i++) {
			if (!sent[i]) {
				if (command_ready(i, sent, now, &next)) {
					next = now;
				}
			}
		}
		now = k_uptime_get();
		if (next <= now) {
			next = now + 1;
		}
		if (next > now + 500) {
			next = now + 500;
		}
		k_sem_take(&wake_sem, K_MSEC(next - now));
	}
	(void)can_get_state(can, &st, &ec);
	log_line("%llu END txerr=%u rx_bad=%u rx_frames=%u violation=%u state=%d tec=%u rec=%u",
		 (unsigned long long)k_uptime_get(), (unsigned)tx_err, (unsigned)rx_bad,
		 (unsigned)rx_frames, (unsigned)rx_violation, (int)st, (unsigned)ec.tx_err_cnt, (unsigned)ec.rx_err_cnt);
	return 0;
}
