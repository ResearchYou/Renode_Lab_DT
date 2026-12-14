/*
 * PressGuard spike node: one Zephyr application for all five machines.
 *
 * The role and the experiment are one 32-bit word the Renode script writes to
 * ROLE_ADDR after LoadELF (bits 0-7 role: 0x0A channel A, 0x0B channel B,
 * 0x02 plant, 0x03 network, 0x04 HMI; bits 8-15 experiment 0 base, 1 "inject").
 *
 * USART2 is the console, USART1 the plant net, USART3 the cell and crosslink
 * net. A node enables only the UARTs of its role. Frames leave whole from a
 * work thread. Every log line carries the
 * virtual microsecond of its event, and the nodes stop themselves, so a run's
 * logs are complete and its timing does not depend on the end of the run.
 */

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#include "codec.h"
#include "frames.h"
#include "log.h"
#include "roles.h"

#define WORK_STACK 3072u
/* The four connections of the line, numbered as the queue knows them: the
 * slots of held[] and frames_hold_push() are these indices, never the ids. */
#define CONNS FRAME_CONNS
#define CONN_IO_A_IDX 0u
#define CONN_IO_B_IDX 1u
#define CONN_A_IO_IDX 2u
#define CONN_B_IO_IDX 3u
#define TICK_MAX_MS 5u /* a wake later than this is a stalled virtual clock */
#define RXSTAT_PERIOD_US 1000000u

/* The rates probe (rates.sh) overrides these with EXTRA_CFLAGS. */
#ifndef OUT_PERIOD_US
#define OUT_PERIOD_US 4000u
#endif
#ifndef INPUT_PERIOD_US
#define INPUT_PERIOD_US 4000u
#endif
#ifndef XSTATE_PERIOD_US
#define XSTATE_PERIOD_US 2000u
#endif
#ifndef CH_SCAN_US
#define CH_SCAN_US 2000u
#endif
/* 0: no TX/RX/FWD line per frame (RXSTAT still counts every frame each second). */
#ifndef LOG_FRAMES
#define LOG_FRAMES 1
#endif
/* The network node's FWD line is the scenario's trusted evidence; it can stay on alone. */
#ifndef LOG_NET_FRAMES
#define LOG_NET_FRAMES LOG_FRAMES
#endif
#define SCAN_LOG_US 2000000u /* log the scan start of the first 2 s, then every 100th */
#define SCAN_LOG_EVERY 100u
#define PARTNER_LOST_US 20000u
#define PLANT_STEP_US 1000u
#define PLANT_STEP_LATE_US 200u
#define LOAD_REPORT_US 1000000u
#define PLANT_PLOT_EVERY 10u
#define HMI_PERIOD_US 100000u
#define HOLD_US 30000u
#define NET_REPORT_US 1000000u
#define HMI_FIRST_SEQ 39u
#define NET_TICK_US 1000u
#define LAST_US 2000u   /* how long queued bytes may still drain after the stop */
#define END_CHECK_US 50u /* the end is watched for in a work item of its own */

#define CYC_PER_US (CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC / 1000000u)

/* The operator script: both valves on from 0.5 s to 2.0 s, then up. */
#define SCRIPT_START_US 500000u
#define SCRIPT_END_US 2000000u

#define RAM_TRAVEL_MM 400.0f
#define FAST_ZONE_MM 6.0f
#define DOWN_SPEED_MM_S 250.0f
#define SLOW_SPEED_MM_S 10.0f
#define UP_SPEED_MM_S 300.0f
#define ACCEL_MM_S2 5000.0f
#define VALVE_OPEN_US 10000u
#define VALVE_CLOSE_US 15000u
#define NOISE_MM_S2 50.0f
#define MM_PER_US (1.0f / 1000000.0f)

#define IN_ESTOP 0x0002u /* both ESTOP contacts closed */
#define IN_TDC 0x1000u
#define OUT_DOWN 0x01u
#define CH_STATUS_IDLE 1u

#define EXP_BASE 0u
#define EXP_INJECT 1u

enum inject_kind {
	INJ_CORRUPT = 0,
	INJ_DUP,
	INJ_SWAP,
	INJ_DROP,
	INJ_HOLD,
	INJ_KINDS,
};

struct injection {
	uint64_t at_us;
	uint8_t kind;
	uint8_t conn; /* 0 IO -> A, 1 IO -> B, 2 A -> IO, 3 B -> IO */
};

/* 100 ms apart around 600 ms, so a short run still sees all five kinds. */
static const struct injection injections[] = {
	{.at_us = 600000u, .kind = INJ_CORRUPT, .conn = CONN_IO_A_IDX},
	{.at_us = 700000u, .kind = INJ_DUP, .conn = CONN_IO_B_IDX},
	{.at_us = 800000u, .kind = INJ_SWAP, .conn = CONN_A_IO_IDX},
	{.at_us = 900000u, .kind = INJ_DROP, .conn = CONN_B_IO_IDX},
	{.at_us = 1000000u, .kind = INJ_HOLD, .conn = CONN_IO_A_IDX},
};
static const char *const inject_names[INJ_KINDS] = {"corrupt", "duplicate", "swap", "drop", "hold"};

static const struct device *const console = DEVICE_DT_GET(DT_NODELABEL(usart2));

static uint8_t role;
static uint8_t experiment;
static uint64_t start_us;
static uint64_t stop_us;
static bool stopping;

static K_THREAD_STACK_DEFINE(work_stack, WORK_STACK);
static struct k_thread work_thread;
static struct k_timer stop_timer;
static struct k_timer own_timer;
static struct k_timer rxstat_timer;

/* ---- forward declarations --------------------------------------------- */

struct valve;
static void channel_due(void);
static void channel_slice(void);
static void mark(void);
static void plant_tick(void);
static void hmi_tick(void);
static uint32_t frame_conn(uint8_t src, uint8_t dst);
static uint8_t self_index(void);
static void valve_command(struct valve *valve, uint8_t on, uint16_t seq);
static void stop_at(uint64_t at_us);
static void end_run(void);

/* ---- cost meter ------------------------------------------------------- */

/* The plant reports what its own work costs; begin marks the start of it and
 * unmask() adds the cycles since. */
static uint64_t busy_cycles;
static uint64_t mark_cycles;

static void mark(void)
{
	mark_cycles = k_cycle_get_64();
}

static void unmask(void)
{
	busy_cycles += k_cycle_get_64() - mark_cycles;
}

/* ---- network ---------------------------------------------------------- */

static const uint32_t conn_ids[CONNS] = {CONN_IO_A, CONN_IO_B, CONN_A_IO, CONN_B_IO};

struct held {
	bool on;
	uint64_t released_us;
	uint32_t len;
	uint8_t bytes[PG_MAX_FRAME];
};

static struct held held[CONNS];
static uint8_t pair[PG_MAX_FRAME];
static uint32_t pair_len;
static bool pair_first; /* a frame of the swap is held back */
static uint32_t inject_next;
static uint64_t net_report_us;

/* The held[] index of the connection a frame travels; 0 when it has none. */
static uint32_t frame_conn(uint8_t src, uint8_t dst)
{
	if (src == ADDR_IO) {
		return dst == ADDR_A ? CONN_IO_A_IDX : CONN_IO_B_IDX;
	}
	if (src == ADDR_A) {
		return CONN_A_IO_IDX;
	}
	if (src == ADDR_B) {
		return CONN_B_IO_IDX;
	}
	return 0u;
}

/* LOAD of the network node: the copies, the CRC recompute and the hold logic
 * are the only work it has. */
static uint32_t net_frames;
static struct k_work_delayable launch_work;
#define TX_LAUNCH_US 500u /* the caller turns within five quanta of the launch */

/* A forward is queued on the line it leaves by and wakes the send engine: nothing else
 * would (review, cz-ps-rx3: without it the plant line carried no forwards at all). */
static void net_bytes(const uint8_t *bytes, uint32_t len)
{
	net_frames++;
	if (bytes[1] == ADDR_IO) {
		frames_tx_push_other(bytes, len);
	} else {
		frames_tx_push(bytes, len);
	}
	k_work_schedule(&launch_work, K_USEC(TX_LAUNCH_US));
}

/* Log lines and the injection log take the connection id, the queues the index. */
static void hold_release(uint32_t conn)
{
	if (!held[conn].on) {
		return;
	}
	held[conn].on = false;
	unmask();
	logf_("INJECT release conn=%08x after_us=%llu", conn_ids[conn], now_us() - held[conn].released_us + HOLD_US);
	mark();
	net_bytes(held[conn].bytes, held[conn].len);
}

/* A held connection queues its frames instead of sending them: the first is
 * held 30 ms, the ones that follow wait right behind it. */
static void hold_enqueue(uint32_t conn, const uint8_t *bytes, uint32_t len)
{
	if (!held[conn].on) {
		held[conn].on = true;
		held[conn].released_us = now_us() + HOLD_US;
		logf_("INJECT kind=hold conn=%08x seq=%u", conn_ids[conn], pg_get16(&bytes[5]));
	}
	if (frames_hold_push(conn, bytes, len)) {
		return; /* it goes on the release, not yet */
	}
	unmask();
	net_bytes(bytes, len);
	mark();
}

/* One held frame per connection at a time, it goes when its time is up;
 * connections are served last come first served, as the plant stamps A before
 * B. The check runs from the network's 1 ms tick, so a release is up to a tick late. */
static void inject_poll(void)
{
	uint64_t now = now_us();

	for (uint32_t conn = CONNS; conn > 0u; conn--) {
		if (held[conn - 1u].on && now >= held[conn - 1u].released_us) {
			hold_release(conn - 1u);
		}
	}
}

static bool inject_frame(const uint8_t *bytes, uint32_t len, uint32_t conn)
{
	const struct injection *inject = &injections[inject_next];
	uint8_t copy[PG_MAX_FRAME];
	uint16_t crc;

	if (inject_next >= sizeof(injections) / sizeof(injections[0]) || now_us() < inject->at_us ||
	    inject->conn != conn) {
		return false;
	}
	memcpy(copy, bytes, len);
	unmask();
	logf_("INJECT kind=%s conn=%08x seq=%u", inject_names[inject->kind], conn_ids[conn], pg_get16(&copy[5]));
	switch (inject->kind) {
	case INJ_CORRUPT: /* bit 0 of payload byte 2, the transport CRC made right again */
		copy[7] ^= 0x01u;
		crc = pg_crc16(&copy[1], len - 3u);
		copy[len - 2u] = (uint8_t)(crc >> 8);
		copy[len - 1u] = (uint8_t)(crc & 0xFFu);
		net_bytes(copy, len);
		break;
	case INJ_DUP:
		net_bytes(bytes, len);
		net_bytes(bytes, len);
		break;
	case INJ_DROP:
		break;
	case INJ_HOLD:
		hold_enqueue(conn, bytes, len);
		break;
	default: /* INJ_SWAP: hold the first frame, pass the second one first */
		if (!pair_first) {
			pair_first = true;
			pair_len = len;
			memcpy(pair, bytes, len);
			break;
		}
		net_bytes(bytes, len);
		net_bytes(pair, pair_len);
		pair_first = false;
		break;
	}
	inject_next++;
	if (inject_next >= sizeof(injections) / sizeof(injections[0])) {
		logf_("INJECT done");
	}
	mark();
	return true;
}

static void network_frame(const struct frame *frame)
{
	uint32_t conn = frame_conn(frame->src, frame->bytes[1]);

	/* the hop: from the last byte heard to the first byte sent (the launch
	 * delay the next line's sender adds on top is not part of it) */
	if (LOG_NET_FRAMES) {
		logf_("FWD dst=%02x type=%02x seq=%u rx_last_byte_us=%llu", frame->bytes[1], frame->type,
		      pg_get16(&frame->bytes[5]), frame->last_us);
	}
	if (experiment == EXP_INJECT && inject_frame(frame->bytes, frame->len, conn)) {
		return;
	}
	if (held[conn].on) {
		hold_enqueue(conn, frame->bytes, frame->len);
		return;
	}
	net_bytes(frame->bytes, frame->len);
}

/* ---- frames ----------------------------------------------------------- */

/* A frame is written whole from the work queue after a launch delay, from the
 * lowest priority thread. The launch time is known, so the TX line carries it. */

static struct k_work_delayable end_work;
static uint8_t tx_waiting; /* frames already due to start */

/* Puts one queued frame of the own line out; true while another is left. */
static bool tx_frame(void)
{
	if (!frames_tx_head(TX_OWN)) {
		return false;
	}
	frames_tx_pop(TX_OWN);
	return frames_tx_pending_of(TX_OWN);
}

/* Only a network node has a second line, and a frame crossing it needs two
 * writes; the second one follows on the next wake, the caller turns anyway. */
static void tx_step(void)
{
	bool left;
	bool crossed = role == ROLE_NETWORK && frames_tx_pending_of(TX_OTHER);

	if (crossed) {
		frames_tx_pop(TX_OTHER);
	}
	left = tx_frame();
	if (left || (role == ROLE_NETWORK && frames_tx_pending_of(TX_OTHER))) {
		k_work_reschedule(&launch_work, K_NO_WAIT);
	}
}

static void launch_work_fn(struct k_work *work)
{
	ARG_UNUSED(work);
	if (tx_waiting > 0u) {
		tx_waiting--;
	}
	tx_step();
	if (stopping) {
		k_work_reschedule(&end_work, K_USEC(END_CHECK_US));
	}
}

/* The end is waited for from its own work item, never from the send engine,
 * which would then wait for itself. */
static void end_work_fn(struct k_work *work)
{
	ARG_UNUSED(work);
	if (tx_waiting > 0u || frames_tx_pending() || now_us() - stop_us < LAST_US) {
		k_work_reschedule(&end_work, K_USEC(END_CHECK_US));
		return;
	}
	end_run();
}

/* A frame enters the net after a launch delay, so its send time is known in
 * advance and the TX line can carry it. */
static void send_frame(uint8_t dst, uint8_t type, const uint8_t *payload, uint8_t len)
{
	uint8_t frame[PG_MAX_FRAME];
	size_t size = pg_build(frame, dst, role_addr(role), type, payload, len);

	frames_tx_push(frame, size);
	tx_waiting++;
	unmask();
	if (LOG_FRAMES) {
		logf_("TX dst=%02x type=%02x seq=%u t_tx_us=%llu", dst, type, pg_get16(&frame[5]),
		      now_us() + TX_LAUNCH_US);
	}
	mark();
	/* a frame at the head of the queue, a full minute before the launch */
	k_work_reschedule(&launch_work, K_USEC(TX_LAUNCH_US));
}

/* ---- channels --------------------------------------------------------- */

static uint16_t out_seq[2];
static uint16_t xstate_seq[2];
static uint16_t input_seq[2];
static bool input_seen[2];
static uint16_t last_inputs[2];
static int64_t last_xstate_us[2] = {-1, -1};
static uint64_t next_ch_out_us;
static uint64_t next_xstate_us;
static uint32_t scans[2];

static uint8_t self_index(void)
{
	return role == ROLE_CH_A ? 0u : 1u;
}

/* The 2 ms timer ends after starting scan n, so the start of scan n is logged
 * as start + n * 2 ms whatever the logging costs; the jitter seen in the logs
 * is the lateness of the work itself. */
static void channel_due(void)
{
	uint8_t self = self_index();
	uint64_t now = now_us();

	while (now >= next_ch_out_us) {
		scans[self]++;
		now = now_us();
		if (now - start_us <= SCAN_LOG_US || scans[self] % SCAN_LOG_EVERY == 0u) {
			log_at(start_us + (uint64_t)scans[self] * CH_SCAN_US, "SCAN %u", scans[self]);
		}
		channel_slice();
	}
}

static void channel_slice(void)
{
	uint8_t self = self_index();
	uint64_t now = now_us();
	uint32_t crc;

	mark();
	if (last_xstate_us[1u - self] >= 0 && now - (uint64_t)last_xstate_us[1u - self] > PARTNER_LOST_US) {
		logf_("PARTNER_LOST last_rx_us=%lld", last_xstate_us[1u - self]);
		last_xstate_us[1u - self] = -1;
	}

	if (now >= next_ch_out_us) {
		uint8_t out[PG_OUTPUT_LEN];

		next_ch_out_us += OUT_PERIOD_US;
		out_seq[self]++;
		pg_put16(&out[0], out_seq[self]);
		out[2] = OUT_DOWN;
		out[3] = CH_STATUS_IDLE;
		pg_put32(&out[4], 0u);
		crc = pg_crc32_conn(self == 0u ? CONN_A_IO : CONN_B_IO, out, PG_OUTPUT_LEN - 4u);
		pg_put32(&out[4], crc);
		send_frame(ADDR_IO, PG_TYPE_OUTPUT, out, PG_OUTPUT_LEN);
	}

	/* XSTATE has its own 2 ms slot, offset by 1 ms: one frame per millisecond
	 * at most, so a late scan leaves room for the other line. */
	if (now >= next_xstate_us) {
		uint8_t payload[PG_XSTATE_LEN];
		uint16_t inputs = input_seen[self] ? last_inputs[self] : 0u;

		next_xstate_us += XSTATE_PERIOD_US;
		xstate_seq[self]++;
		pg_put16(&payload[0], xstate_seq[self]);
		pg_put16(&payload[2], inputs);
		payload[4] = CH_STATUS_IDLE;
		payload[5] = OUT_DOWN;
		pg_put16(&payload[6], 0u);
		pg_put16(&payload[8], 0u);
		pg_put32(&payload[10], 0u);
		crc = pg_crc32_conn(self == 0u ? CONN_AB : CONN_BA, payload, PG_XSTATE_LEN - 4u);
		pg_put32(&payload[10], crc);
		send_frame(self == 0u ? ADDR_B : ADDR_A, PG_TYPE_XSTATE, payload, PG_XSTATE_LEN);
	}
	unmask();
}

/* ---- plant ------------------------------------------------------------ */

struct valve {
	uint8_t cmd;
	uint8_t pos;
	uint64_t at_us;
};

static float pos_mm;
static float vel_mm_s;
static struct valve valves[2];
static uint16_t io_seq[2];
static uint64_t next_step_us;
static uint64_t next_input_us;
static uint64_t load_mark_us;
static uint32_t late_steps;
static uint32_t physics_steps;

/* The spool follows a command after its open or close dead time. */
static void valve_eval(struct valve *valve)
{
	uint64_t now = now_us();
	uint8_t wanted = (now - valve->at_us) >= (valve->cmd ? VALVE_OPEN_US : VALVE_CLOSE_US);

	if (wanted != valve->pos) {
		valve->pos = wanted;
		valve->at_us = now;
		unmask();
		logf_("EVT valve_state ch=%c down=%u", valve == &valves[0] ? 'A' : 'B', valve->pos);
		mark();
	}
}

static void valve_command(struct valve *valve, uint8_t on, uint16_t seq)
{
	if (valve->cmd == on) {
		return;
	}
	valve->cmd = on;
	valve->at_us = now_us();
	unmask();
	logf_("EVT valve_cmd ch=%c down=%u seq=%u", valve == &valves[0] ? 'A' : 'B', on, seq);
	mark();
}

static void plant_step(void)
{
	uint64_t stamp = next_step_us; /* the lateness is the step's, not the logging's */
	uint64_t now = now_us();
	float target = 0.0f;
	float noise;
	float limit;

	if (stamp > next_step_us + PLANT_STEP_LATE_US) {
		late_steps++;
		log_at(stamp, "STEP_LATE late_us=%llu", now - next_step_us);
	}
	physics_steps++;
	valve_eval(&valves[0]);
	valve_eval(&valves[1]);

	/* A's up valve is the wired return valve; a down valve wins over it. */
	if (now >= SCRIPT_START_US && now < SCRIPT_END_US) {
		valve_command(&valves[0], 1u, 0u);
		valve_command(&valves[1], 1u, 0u);
	} else if (now >= SCRIPT_END_US) {
		valve_command(&valves[0], 0u, 0u);
		if (valves[1].cmd == 0u) {
			valve_command(&valves[1], 1u, 0u);
		}
	}

	if (valves[0].pos) {
		target = pos_mm < RAM_TRAVEL_MM - FAST_ZONE_MM ? DOWN_SPEED_MM_S : SLOW_SPEED_MM_S;
	} else if (valves[1].pos && pos_mm > 0.0f) {
		target = -UP_SPEED_MM_S;
	}

	/* Repeating noise keeps runs comparable; it only makes the profile less smooth. */
	noise = (float)(physics_steps % 7u) / 6.0f * 2.0f - 1.0f;
	limit = (ACCEL_MM_S2 + noise * NOISE_MM_S2) * (float)PLANT_STEP_US * MM_PER_US;
	if (vel_mm_s > target) {
		vel_mm_s = vel_mm_s - limit > target ? vel_mm_s - limit : target;
	} else if (vel_mm_s < target) {
		vel_mm_s = vel_mm_s + limit < target ? vel_mm_s + limit : target;
	}
	pos_mm += vel_mm_s * (float)PLANT_STEP_US * MM_PER_US;
	if (pos_mm <= 0.0f) {
		pos_mm = 0.0f;
		vel_mm_s = vel_mm_s < 0.0f ? 0.0f : vel_mm_s;
	}
	if (pos_mm >= RAM_TRAVEL_MM) {
		pos_mm = RAM_TRAVEL_MM;
		vel_mm_s = vel_mm_s > 0.0f ? 0.0f : vel_mm_s;
	}
	next_step_us += PLANT_STEP_US;
	unmask();
	if (physics_steps % PLANT_PLOT_EVERY == 0u) {
		log_at(stamp, "PLANT p=%.3f v=%.3f", (double)pos_mm, (double)vel_mm_s);
	}
}

static void plant_send_for(uint8_t index)
{
	uint8_t payload[PG_INPUT_LEN];
	uint16_t inputs = IN_ESTOP;
	uint32_t crc;

	io_seq[index]++;
	if (pos_mm < 1.0f) {
		inputs |= IN_TDC;
	}
	pg_put16(&payload[0], io_seq[index]);
	pg_put16(&payload[2], inputs);
	payload[4] = 0x01u;
	pg_put32(&payload[5], 0u);
	crc = pg_crc32_conn(index == 0u ? CONN_IO_A : CONN_IO_B, payload, PG_INPUT_LEN - 4u);
	pg_put32(&payload[5], crc);
	send_frame(index == 0u ? ADDR_A : ADDR_B, PG_TYPE_INPUT, payload, PG_INPUT_LEN);
}

/* One step per ms timer; a late tick catches up its overdue steps. LOAD
 * reports the cycles the steps and the frames of a second took. The count
 * starts right after the first step, a second in. */
static void plant_tick(void)
{
	mark();
	while (next_input_us <= now_us()) {
		next_input_us += INPUT_PERIOD_US;
		plant_send_for(0u);
		plant_send_for(1u);
	}
	while (next_step_us <= now_us()) {
		plant_step();
	}
	if (now_us() >= load_mark_us) {
		logf_("LOAD busy_us=%llu steps=%u late=%u", k_cyc_to_us_floor64(busy_cycles), physics_steps, late_steps);
		busy_cycles = 0u;
		load_mark_us = now_us();
		mark();
	}
}

/* ---- HMI -------------------------------------------------------------- */

static uint16_t hmi_seq;
static uint64_t next_hmi_us;

static void hmi_send(void);

static void hmi_tick(void)
{
	while (now_us() >= next_hmi_us) {
		hmi_send();
		next_hmi_us += HMI_PERIOD_US;
	}
}

static void hmi_send(void)
{
	uint8_t payload[PG_STATUS_LEN];
	uint32_t crc;

	hmi_seq++;
	pg_put16(&payload[0], hmi_seq);
	payload[2] = 0u;
	payload[3] = 0u;
	pg_put16(&payload[4], 0u);
	pg_put16(&payload[6], 0u);
	pg_put16(&payload[8], 0u);
	pg_put32(&payload[9], 0u);
	crc = pg_crc32_conn(CONN_IO_A, payload, PG_STATUS_LEN - 4u);
	pg_put32(&payload[9], crc);
	for (uint8_t index = 0; index < 2u; index++) {
		send_frame(index == 0u ? ADDR_A : ADDR_B, PG_TYPE_STATUS, payload, PG_STATUS_LEN);
	}
}

/* ---- frames in -------------------------------------------------------- */

static void on_frame(const struct frame *frame, enum frame_rx_kind kind)
{
	uint8_t dst = frame->bytes[1];
	uint16_t seq = pg_get16(&frame->bytes[5]);
	enum frame_rx_kind verdict = kind;

	if (kind == FRAME_OK && pg_crc32_ok(pg_conn_id(frame->src, frame->bytes[1], frame->type), &frame->bytes[5],
					   frame->plen) == false) {
		verdict = FRAME_BAD_PDU;
	}
	switch (role) {
	case ROLE_CH_A:
	case ROLE_CH_B: {
		uint8_t self = self_index();
		uint32_t conn = self == 0u ? (frame->type == PG_TYPE_XSTATE ? CONN_BA : CONN_IO_A) :
					     (frame->type == PG_TYPE_XSTATE ? CONN_AB : CONN_IO_B);

		if (frame->src == ADDR_IO && frame->type == PG_TYPE_INPUT) {
			if (verdict == FRAME_OK) {
				input_seq[self] = seq;
				last_inputs[self] = pg_get16(&frame->bytes[7]);
				input_seen[self] = true;
			}
			if (LOG_FRAMES) {
				log_at(frame->first_us, "RX conn=%08x seq=%u t_us=%llu type=%02x from=%02x ok=%u",
				       conn, seq, frame->last_us, frame->type, frame->src, verdict == FRAME_OK);
			}
		}
		if (frame->src == ADDR_B - self && frame->type == PG_TYPE_XSTATE) {
			last_xstate_us[self] = (int64_t)frame->last_us;
			if (LOG_FRAMES) {
				log_at(frame->first_us, "RX conn=%08x seq=%u t_us=%llu type=%02x from=%02x ok=%u",
				       conn, seq, frame->last_us, frame->type, frame->src, verdict == FRAME_OK);
			}
		}
		break;
	}
	case ROLE_NETWORK: /* a broken transport frame is dropped, as every receiver drops it */
		if (verdict != FRAME_BAD_TRANSPORT) {
			network_frame(frame);
		}
		break;
	case ROLE_PLANT:
		if (frame->src != ADDR_A && frame->src != ADDR_B) {
			break;
		}
		log_at(frame->first_us, "RXOUT conn=%08x seq=%u ctrl=%02x t_us=%llu",
		       frame->src == ADDR_A ? CONN_A_IO : CONN_B_IO, seq, frame->bytes[7], frame->last_us);
		valve_command(&valves[frame->src == ADDR_A ? 0u : 1u], (frame->bytes[7] & OUT_DOWN) ? 1u : 0u, seq);
		break;
	case ROLE_HMI:
		if (frame->src != ADDR_A && frame->src != ADDR_B) {
			break;
		}
		log_at(frame->first_us, "STATUS ch=%c conn=%08x seq=%u state=%u t_us=%llu runtime_us=%llu",
		       frame->src == ADDR_A ? 'A' : 'B', frame->src == ADDR_A ? CONN_IO_A : CONN_IO_B, seq,
		       frame->bytes[7], frame->last_us, frame->last_us - frame->first_us);
		break;
	default:
		break;
	}
	(void)dst;
}

/* ---- work thread ------------------------------------------------------ */

static void work(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	for (;;) {
		frames_drain();
		if (stopping) {
			/* whatever is still on the line, then out */
			while (frames_pending() && now_us() - stop_us < LAST_US) {
				k_sleep(K_USEC(NET_LINE_IDLE_US));
				frames_drain();
			}
			break;
		}
		k_sleep(K_USEC(NET_LINE_IDLE_US));
	}
}

/* The counters of the receive lines, once a second; where frames are lost. */
static void rxstat_tick(struct k_timer *timer)
{
	(void)timer;
	frames_stats_log();
}

/* The timer is one-shot and re-armed to the next slot, not now + a period: a
 * due scan may already have expired while this handler posts. */
static void arm(uint64_t period_us, uint64_t latest_us)
{
	uint64_t next = latest_us + period_us;

	k_timer_start(&own_timer, K_USEC(next > now_us() ? next - now_us() : 1u), K_NO_WAIT);
}

/* Stops the node at the run's stop time: the work thread drains what is still
 * queued, logs END and exits, after which only the emitter runs. */
static void stop_tick(struct k_timer *timer)
{
	(void)timer;
	stop_us = now_us();
	stopping = true;
	k_work_reschedule(&launch_work, K_NO_WAIT);
}

/* Ends the node once nothing is left to send or to receive. The stop stamp is
 * the stop timer's; the busiest step (the send engine) lands it. */
static void end_run(void)
{
	k_busy_wait(1000u);
	log_at(stop_us, "END");
	log_flush();
	for (;;) {
		k_sleep(K_SECONDS(1));
	}
}

/* The run's stop is at least a period after the latest worker start. */
static void stop_at(uint64_t at_us)
{
	if (at_us < stop_us) {
		stop_us = at_us;
		k_timer_start(&stop_timer, K_USEC(at_us > now_us() ? at_us - now_us() : 1u), K_NO_WAIT);
	}
}

/* The network's 1 ms tick reports what it costs and releases held frames. */
static void net_tick(struct k_timer *timer)
{
	(void)timer;
	mark();
	inject_poll();
	if (now_us() >= net_report_us) {
		logf_("LOAD busy_us=%llu frames=%u", k_cyc_to_us_floor64(busy_cycles), net_frames);
		busy_cycles = 0u;
		net_report_us = now_us() + NET_REPORT_US;
	}
	mark();
}

static void own_tick(struct k_timer *timer)
{
	(void)timer;
	switch (role) {
	case ROLE_CH_A:
	case ROLE_CH_B:
		channel_due();
		arm(CH_SCAN_US, next_ch_out_us - CH_SCAN_US);
		break;
	case ROLE_PLANT:
		plant_tick();
		arm(PLANT_STEP_US, next_step_us);
		break;
	case ROLE_HMI:
		hmi_tick();
		arm(HMI_PERIOD_US, next_hmi_us);
		break;
	default:
		break;
	}
}

/* Does ``role`` listen to USART2 (HMI, RESET) besides its net? */
static bool console_in(uint8_t who)
{
	return who == ROLE_HMI;
}

static void console_isr(const struct device *dev, void *user_data)
{
	ARG_UNUSED(user_data);

	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		uint8_t byte;

		(void)uart_fifo_read(dev, &byte, 1);
	}
}

int main(void)
{
	uint32_t word = *(volatile const uint32_t *)ROLE_ADDR;
	uint64_t now = now_us();
	const char *tag = "?";

	role = (uint8_t)(word & ROLE_MASK);
	experiment = (uint8_t)((word >> EXP_SHIFT) & 0xFFu);
	start_us = now;
	/* the first step and frame are due one period after boot */
	next_step_us = now + PLANT_STEP_US;
	next_input_us = now + INPUT_PERIOD_US;
	next_ch_out_us = now + CH_SCAN_US;
	next_xstate_us = now + XSTATE_PERIOD_US / 2u;
	load_mark_us = now;
	/* the first 40 requests run 100 ms apart from boot, then the panel idles */
	hmi_seq = HMI_FIRST_SEQ;
	next_hmi_us = now;
	load_mark_us = now + LOAD_REPORT_US + PLANT_STEP_US;
	/* a stop time and scan slots for arm() before the first tick names them */
	stop_us = now + 2u * 3600u * 1000000u;

	switch (role) {
	case ROLE_CH_A:
		tag = "A";
		break;
	case ROLE_CH_B:
		tag = "B";
		break;
	case ROLE_PLANT:
		tag = "plant";
		break;
	case ROLE_NETWORK:
		tag = "net";
		break;
	case ROLE_HMI:
		tag = "hmi";
		break;
	default:
		break;
	}

	/* A UART without a backend would pile received bytes up as errors, so only
	 * the role's own ports are enabled. The identity is logged before anything
	 * else, so a wrong role word shows as the first line. */
	if (frames_init(role) == PG_NO_ROLE) {
		log_start(tag);
		logf_("BOOT role=%02x exp=%u", role, experiment);
		logf_("FATAL net uart");
		return 0;
	}
	frames_set_handler(on_frame);
	log_start(tag);
	logf_("BOOT role=%02x exp=%u", role, experiment);

	/* USART2 is free for control input ((HMI) at the panel, RESET at the plant);
	 * it is the evidence log, so an (R)ESET command stays out of it. */
	if (console_in(role) && device_is_ready(console)) {
		uart_irq_callback_user_data_set(console, console_isr, NULL);
		uart_irq_rx_enable(console);
	}

	k_timer_init(&stop_timer, stop_tick, NULL);
	k_timer_init(&rxstat_timer, rxstat_tick, NULL);
	k_work_init_delayable(&launch_work, launch_work_fn);
	k_work_init_delayable(&end_work, end_work_fn);
	k_thread_create(&work_thread, work_stack, WORK_STACK, work, NULL, NULL, NULL, K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
	/* the first report is due one second after the start line */
	k_timer_start(&rxstat_timer, K_USEC(RXSTAT_PERIOD_US), K_USEC(RXSTAT_PERIOD_US));

	switch (role) {
	case ROLE_CH_A:
	case ROLE_CH_B:
		k_timer_init(&own_timer, own_tick, NULL);
		k_timer_start(&own_timer, K_USEC(CH_SCAN_US), K_NO_WAIT);
		break;
	case ROLE_PLANT:
		k_timer_init(&own_timer, own_tick, NULL);
		k_timer_start(&own_timer, K_USEC(PLANT_STEP_US), K_NO_WAIT);
		break;
	case ROLE_HMI:
		k_timer_init(&own_timer, own_tick, NULL);
		k_timer_start(&own_timer, K_USEC(HMI_PERIOD_US), K_NO_WAIT);
		break;
	case ROLE_NETWORK:
		k_timer_init(&own_timer, net_tick, NULL);
		k_timer_start(&own_timer, K_USEC(NET_TICK_US), K_USEC(NET_TICK_US));
		break;
	default:
		break;
	}
	k_timer_start(&stop_timer, K_USEC(stop_us - now_us()), K_NO_WAIT);
	/* the k_busy_wait is for the emitter alone: the start stamp must be out
	 * before the run's virtual time continues */
	{
		uint64_t began = now_us();

		k_busy_wait(1000u);
		log_start_us = began;
		log_at(began, "START");
		k_work_reschedule(&launch_work, K_USEC(TX_LAUNCH_US));
	}
	for (;;) {
		k_sleep(K_SECONDS(1));
	}
}