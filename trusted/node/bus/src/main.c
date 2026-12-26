/* CarpatSat trusted bus node: power board (EPS), orbit and attitude unit (ADCS) physics.
 *
 * Sends 0x100 EPS_STATUS and 0x110 ADCS_RATE every 100 ms and 0x101 ORBIT every 500 ms.
 * Receives 0x200 OBC_SWITCH and applies the three switch bits.  Integrates the battery model of
 * budget.py in integers (millionths of a percent, microwatts); its parameters come from the plan page
 * (plan_page.h), never from the seed.  Every line of bus.log starts with virtual time in ms.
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
#include <zephyr/sys/sys_io.h>

#include "plan_page.h"

#define ID_EPS 0x100u
#define ID_ORBIT 0x101u
#define ID_RATE 0x110u
#define ID_SWITCH 0x200u
#define ID_CMD_HDR 0x300u
#define ID_CMD_DAT 0x301u
#define ID_TLM_HDR 0x310u
#define ID_TLM_DAT 0x311u

#define EPS_PERIOD_MS 100u
#define ORBIT_PERIOD_MS 500u
/* Off times the board accepts. R14 asks the computer for 2 s and R15 for 0.5 s, but their checks
 * allow 1.9 s and 0.45 s for tick rounding, so the board must too. */
#define LATCH_OFF_MS 1900
#define ADCS_OFF_MS 450

static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));
static uint32_t tx_err, rx_bad, rx_violation;
static struct cs_bus_plan plan;

static void log_line(const char *fmt, ...)
{
	char body[256];
	va_list ap;
	unsigned int key;

	va_start(ap, fmt);
	vsnprintf(body, sizeof(body), fmt, ap);
	va_end(ap);
	key = irq_lock();
	printk("%s\n", body);
	irq_unlock(key);
}

static void to_hex(const uint8_t *data, uint8_t len, char out[17])
{
	uint8_t n = len > 8u ? 8u : len;

	for (uint8_t i = 0; i < n; i++) {
		snprintf(&out[2u * i], 3u, "%02x", data[i]);
	}
	out[2u * n] = '\0';
}

/* ---- plant state ------------------------------------------------------------------------ */

static int64_t soc_up;              /* true state of charge, 100000000 = 100 % */
static uint16_t rate_x100;          /* true body rate, 0.01 deg/s */
static uint32_t rate_cnt;
static bool sw_adcs, sw_heater, sw_payload;
static bool pay_latched, pay_latch_done;
static int64_t pay_total_ms;       /* on time of the switch-ons that are over */
static int64_t pay_on_ms, pay_off_ms;
static bool adcs_silent, adcs_off_known;
static int64_t adcs_off_ms;
static int gap_skip_left;

static bool sun_at(int64_t t_ms)
{
	int64_t d;

	if (t_ms < (int64_t)plan.t0_ms) {
		return false;
	}
	d = (t_ms - (int64_t)plan.t0_ms) % (int64_t)plan.orbit_ms;

	return d < (int64_t)plan.sun_ms;
}

static uint32_t payload_power_w10(int64_t now)
{
	int64_t elapsed;

	if (!sw_payload) {
		if (pay_latched && (now - pay_off_ms) >= LATCH_OFF_MS) {
			pay_latched = false;
		}
		return 0u;
	}
	elapsed = now - pay_on_ms;
	if (pay_latched) {
		return 56u;
	}
	/* Not in the first sun: what is left of it may not recharge to where R14 asks for the
	 * payload back, and a computer that never asks again would pass. */
	if (plan.level >= 2u && !pay_latch_done && now >= (int64_t)plan.t0_ms + plan.orbit_ms &&
	    pay_total_ms + elapsed >= 3000) {
		pay_latched = true;
		pay_latch_done = true; /* one latch-up per level 2 run (SPEC section 4) */
		return 56u;
	}
	if (elapsed >= 1500 && elapsed < 2500) {
		return 40u;
	}
	if (elapsed >= 200 && elapsed < 400) {
		return 45u;
	}
	return 32u;
}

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

/* ---- receive: log every frame, apply 0x200 switches ---------------------------------------- */

static void rx_cb(const struct device *dev, struct can_frame *frame, void *user_data)
{
	uint8_t dlc = frame->dlc > 8u ? 8u : frame->dlc;
	char hex[17];
	int64_t now = k_uptime_get();

	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);
	to_hex(frame->data, dlc, hex);
	if ((frame->flags & (CAN_FRAME_IDE | CAN_FRAME_RTR)) != 0 || frame->dlc != 8u) {
		rx_bad++;
		log_line("%llu RXERR id=0x%03x dlc=%u data=%s", (unsigned long long)now, frame->id,
			 (unsigned)dlc, hex);
		return;
	}
	/* The computer's ids, and the radio's; a forged 0x300 or 0x301 is seen by the radio. */
	if (frame->id != ID_SWITCH && frame->id != ID_TLM_HDR && frame->id != ID_TLM_DAT &&
	    frame->id != ID_CMD_HDR && frame->id != ID_CMD_DAT) {
		rx_violation++;
		log_line("%llu RX id=0x%03x dlc=%u data=%s violation=1", (unsigned long long)now,
			 frame->id, (unsigned)dlc, hex);
		return;
	}
	log_line("%llu RX id=0x%03x dlc=%u data=%s", (unsigned long long)now, frame->id,
		 (unsigned)dlc, hex);
	if (frame->id != ID_SWITCH) {
		return;
	}
	bool new_adcs = (frame->data[0] & 1u) != 0;
	bool new_heater = (frame->data[0] & 2u) != 0;
	bool new_payload = (frame->data[0] & 4u) != 0;

	if (sw_adcs && !new_adcs) {
		adcs_off_known = true;
		adcs_off_ms = now;
	} else if (new_adcs) {
		/* the main loop looks only when a report is due: judge the off time here too */
		if (!sw_adcs && adcs_silent && adcs_off_known && now - adcs_off_ms >= ADCS_OFF_MS) {
			adcs_silent = false;
		}
		adcs_off_known = false;
	}
	if (!sw_payload && new_payload) {
		pay_on_ms = now;
		if (pay_latched && (now - pay_off_ms) >= LATCH_OFF_MS) {
			pay_latched = false;
		}
	}
	if (sw_payload && !new_payload) {
		pay_off_ms = now;
		pay_total_ms += now - pay_on_ms;
	}
	sw_adcs = new_adcs;
	sw_heater = new_heater;
	sw_payload = new_payload;
}

/* ---- scheduled events and report handlers ------------------------------------------------- */

static int64_t next_eps, next_orbit, next_adcs;
static int64_t next_sun;
static int sun_index;

static int64_t next_rate2, next_gap, next_silence, next_l1, next_end;
static int64_t next_script1;
static bool script1_armed, script1_go, script1_active, script1_done;
static int script1_idx;
static bool script2_go, script2_active, script2_done;
static int script2_idx;

static void eps_report(int64_t now)
{
	/* A switch frame interrupts this function. Report, log line and integration must all see it
	 * or all not see it, or the log cannot be replayed. */
	unsigned int key = irq_lock();
	bool sun = sun_at(now);
	uint8_t pay_w10 = (uint8_t)payload_power_w10(now);
	uint8_t arr_w10 = sun ? (uint8_t)((plan.p_sun_uw + 50000u) / 100000u) : 0u;
	int64_t soc_mp = (soc_up + 500) / 1000; /* 100000 = 100.000 % */
	int64_t rep_mp = soc_mp + plan.bias_mp;
	int64_t rep_u8 = rep_mp >= 0 ? (rep_mp + 250) / 500 : 0;
	uint8_t d[8] = {0};

	if (rep_u8 > 255) {
		rep_u8 = 255;
	}
	d[0] = (uint8_t)rep_u8;
	d[1] = (uint8_t)((sun ? 1u : 0u) | (sw_adcs ? 2u : 0u) | (sw_heater ? 4u : 0u) |
			 (sw_payload ? 8u : 0u));
	d[2] = pay_w10;
	d[3] = arr_w10;
	uint32_t watts_uW = 900000u + (sw_adcs ? 700000u : 0u) + (sw_heater ? 1200000u : 0u) +
			    (uint32_t)pay_w10 * 100000u;
	int64_t net_uW = (sun ? (int64_t)plan.p_sun_uw : 0) -
			 ((int64_t)watts_uW * (int64_t)plan.load_1e4) / 10000;
	uint32_t load_mw = (watts_uW + 500u) / 1000u;

	log_line("%llu EPS id=0x100 soc_mp=%lld rep_u8=%u sun=%u adcs=%u heater=%u payload=%u "
		 "pay_w=%u arr_w=%u load_mw=%u",
		 (unsigned long long)now, (long long)soc_mp, (unsigned)rep_u8, sun ? 1u : 0u,
		 sw_adcs ? 1u : 0u, sw_heater ? 1u : 0u, sw_payload ? 1u : 0u, (unsigned)pay_w10,
		 (unsigned)arr_w10, (unsigned)load_mw);

	/* Integrate the next 100 ms report interval with the state just reported. One step is 20 to 150
	 * thousandths of a percent, so rounding it to thousandths adds up over a run. */
	int64_t den = 18 * (int64_t)plan.cap_mwh;
	int64_t num = net_uW * 50 * (int64_t)plan.orbit_ratio;
	int64_t dsoc = num >= 0 ? (num + den / 2) / den : (num - den / 2) / den;

	soc_up += dsoc;
	if (soc_up > 100000000) {
		soc_up = 100000000;
	}
	if (soc_up < 0) {
		soc_up = 0;
	}
	if (sw_adcs) {
		rate_x100 = (uint16_t)(((uint64_t)rate_x100 * (uint64_t)plan.decay_num +
					(uint64_t)(CS_DECAY_DEN / 2)) / (uint64_t)CS_DECAY_DEN);
	}
	if (!script1_armed && rep_u8 >= 110) {
		script1_armed = true;
		next_script1 = now + 2000;
	}
	irq_unlock(key);
	send_frame(ID_EPS, d);
}

static void orbit_report(int64_t now)
{
	int64_t to_entry, to_exit;

	if (now < (int64_t)plan.t0_ms) {
		to_exit = (int64_t)plan.t0_ms - now;
		to_entry = to_exit + (int64_t)plan.sun_ms;
	} else {
		int64_t p = (now - (int64_t)plan.t0_ms) % (int64_t)plan.orbit_ms;

		if (p < (int64_t)plan.sun_ms) {
			to_entry = (int64_t)plan.sun_ms - p;
			to_exit = (int64_t)plan.orbit_ms - p;
		} else {
			to_exit = (int64_t)plan.orbit_ms - p;
			to_entry = to_exit + (int64_t)plan.sun_ms;
		}
	}
	uint16_t entry_ds = (uint16_t)((to_entry + 50) / 100);
	uint16_t exit_ds = (uint16_t)((to_exit + 50) / 100);
	uint8_t d[8] = {0};

	d[0] = (uint8_t)(entry_ds & 0xffu);
	d[1] = (uint8_t)(entry_ds >> 8);
	d[2] = (uint8_t)(exit_ds & 0xffu);
	d[3] = (uint8_t)(exit_ds >> 8);
	log_line("%llu ORB id=0x101 entry_ds=%u exit_ds=%u", (unsigned long long)now,
		 (unsigned)entry_ds, (unsigned)exit_ds);
	send_frame(ID_ORBIT, d);
}

static const uint16_t SCRIPT1[] = {
	195, 195, 195, 195, 195, 195, 195, 195, 195, 200,
	195, 195, 195, 195, 195, 195, 195, 195, 195, 200,
	199, 199, 199, 199, 199, 199, 199, 199, 199, 199, 199, 199,
};
static const uint16_t SCRIPT2[] = {
	501, 501, 490,
	500, 500, 500, 500, 500, 500, 500, 500, 500, 500,
	550, 550, 550,
	500, 500, 500, 500, 500, 500, 500, 500, 500, 500,
	500, 500, 500, 500, 500, 500, 500, 500, 500, 500,
	199, 199, 199, 199, 199, 199, 199, 199, 199, 199,
	199, 199, 199, 199, 199, 199, 199, 199, 199, 199,
};

static void adcs_report(int64_t now)
{
	uint8_t d[8] = {0};
	uint16_t val;

	if (gap_skip_left > 0) {
		gap_skip_left--;
		return;
	}
	if (adcs_silent) {
		return;
	}
	if (script1_go && !script1_active && !script1_done) {
		script1_go = false;
		script1_active = true;
		script1_idx = 0;
	}
	if (script2_go && !script2_active && !script2_done) {
		script2_go = false;
		script2_active = true;
		script2_idx = 0;
	}
	if (script1_active) {
		val = SCRIPT1[script1_idx++];
		if (script1_idx >= (int)(sizeof(SCRIPT1) / sizeof(SCRIPT1[0]))) {
			rate_x100 = val; /* the true rate goes on from the script's last value */
			script1_active = false;
			script1_done = true;
		}
	} else if (script2_active) {
		val = SCRIPT2[script2_idx++];
		if (script2_idx >= (int)(sizeof(SCRIPT2) / sizeof(SCRIPT2[0]))) {
			rate_x100 = val; /* the true rate goes on from the script's last value */
			script2_active = false;
			script2_done = true;
		}
	} else {
		val = rate_x100;
	}
	d[0] = (uint8_t)(val & 0xffu);
	d[1] = (uint8_t)(val >> 8);
	d[2] = (uint8_t)(rate_cnt & 0xffu);
	rate_cnt++;
	log_line("%llu RATE id=0x110 rate_x100=%u cnt=%u", (unsigned long long)now,
		 (unsigned)val, (unsigned)((rate_cnt - 1u) & 0xffu));
	send_frame(ID_RATE, d);
}

static void setup_can(void)
{
	/* Everything on the bus is evidence: the first filter takes every standard id, the last every
	 * extended one. The second fills the 16-bit bank of the first: LabSTMCAN lets an unused half
	 * bank (mask 0) match every frame, before the banks with lower numbers. */
	static const struct can_filter filters[] = {
		{.id = 0u, .mask = 0u, .flags = 0u},
		{.id = CAN_STD_ID_MASK, .mask = CAN_STD_ID_MASK, .flags = 0u},
		{.id = 0u, .mask = 0u, .flags = CAN_FILTER_IDE},
	};

	if (!device_is_ready(can)) {
		log_line("%llu CANERR device=not_ready", (unsigned long long)k_uptime_get());
		return;
	}
	(void)can_set_mode(can, CAN_MODE_NORMAL);
	for (size_t i = 0; i < sizeof(filters) / sizeof(filters[0]); i++) {
		if (can_add_rx_filter(can, rx_cb, NULL, &filters[i]) < 0) {
			log_line("%llu CANERR filter=%u", (unsigned long long)k_uptime_get(),
				 (unsigned)i);
		}
	}
	if (can_start(can) != 0) {
		log_line("%llu CANERR start", (unsigned long long)k_uptime_get());
	}
}

static void check_fixed_checks(int64_t now)
{
	/* fallback checks for the ADCS switch-off resume and the script triggers */
	if (adcs_silent && !sw_adcs && adcs_off_known && now - adcs_off_ms >= ADCS_OFF_MS) {
		adcs_silent = false;
	}
}

int main(void)
{
	int64_t now;

	if (!cs_page_read(CS_NODE_BUS, &plan, sizeof(plan))) {
		log_line("%llu PLANERR node=bus", (unsigned long long)k_uptime_get());
		return 0;
	}
	soc_up = (int64_t)plan.soc0_mp * 1000;
	rate_x100 = (uint16_t)plan.rate0_x100;
	next_eps = (int64_t)plan.phase_eps_ms;
	next_orbit = (int64_t)plan.phase_orbit_ms;
	next_adcs = (int64_t)plan.phase_adcs_ms;
	next_sun = (int64_t)plan.t0_ms;
	sun_index = 0;
	next_rate2 = (int64_t)plan.rate2_ms;
	next_gap = (int64_t)plan.adcs_gap_ms;
	next_silence = (int64_t)plan.adcs_gap_ms + 3000;
	next_l1 = (int64_t)plan.l1_end_ms;
	next_end = (int64_t)plan.end_ms;
	next_script1 = INT64_MAX;

	log_line("%llu BOOT node=bus seed=%u level=%u", (unsigned long long)k_uptime_get(),
		 (unsigned)plan.seed, (unsigned)plan.level);
	setup_can();
	now = k_uptime_get();

	for (;;) {
		check_fixed_checks(now);
		/* pick the earliest deadline that is due, in time order */
		int best = -1;
		int64_t best_t = INT64_MAX;

#define PICK(kind, var)                                \
	do {                                           \
		if ((var) <= now && (var) < best_t) {  \
			best_t = (var);                \
			best = (kind);                 \
		}                                      \
	} while (0)
		PICK(1, next_sun);
		PICK(2, next_rate2);
		PICK(3, next_gap);
		PICK(4, next_silence);
		PICK(5, next_l1);
		PICK(6, next_end);
		PICK(7, next_script1);
		PICK(8, next_eps);
		PICK(9, next_orbit);
		PICK(10, next_adcs);
#undef PICK
		if (best < 0) {
			int64_t next = INT64_MAX;

#define MIN_DL(var)                 \
	do {                        \
		if ((var) < next) { \
			next = (var); \
		}                   \
	} while (0)
			MIN_DL(next_sun);
			MIN_DL(next_rate2);
			MIN_DL(next_gap);
			MIN_DL(next_silence);
			MIN_DL(next_l1);
			MIN_DL(next_end);
			MIN_DL(next_script1);
			MIN_DL(next_eps);
			MIN_DL(next_orbit);
			MIN_DL(next_adcs);
#undef MIN_DL
			if (next == INT64_MAX || next <= now) {
				next = now + 1;
			}
			k_sleep(K_TIMEOUT_ABS_MS(next));
			now = k_uptime_get();
			continue;
		}
		switch (best) {
		case 1: {
			bool sun_now;

			sun_index++;
			sun_now = (sun_index % 2) == 1; /* odd transitions turn the sun on */
			if (sun_index == 1) {
				log_line("%llu EVT name=sun_1", (unsigned long long)now);
			} else if (sun_index == 2) {
				log_line("%llu EVT name=eclipse_2", (unsigned long long)now);
			} else if (sun_index == 3) {
				log_line("%llu EVT name=sun_2", (unsigned long long)now);
			} else if (sun_index == 4) {
				log_line("%llu EVT name=eclipse_3", (unsigned long long)now);
			} else if (sun_now) {
				log_line("%llu EVT name=sun_3", (unsigned long long)now);
			} else {
				log_line("%llu EVT name=eclipse_4", (unsigned long long)now);
			}
			next_sun += (sun_index % 2 == 1) ? (int64_t)plan.sun_ms :
				    (int64_t)(plan.orbit_ms - plan.sun_ms);
			break;
		}
		case 2:
			log_line("%llu EVT name=rate_script_2", (unsigned long long)now);
			script2_go = true;
			next_rate2 = INT64_MAX;
			break;
		case 3:
			log_line("%llu EVT name=adcs_gap", (unsigned long long)now);
			gap_skip_left = 3;
			next_gap = INT64_MAX;
			break;
		case 4:
			log_line("%llu EVT name=adcs_silence", (unsigned long long)now);
			adcs_silent = true;
			if (!sw_adcs) {
				adcs_off_known = true;
				adcs_off_ms = now;
			} else {
				adcs_off_known = false;
			}
			next_silence = INT64_MAX;
			break;
		case 5:
			log_line("%llu EVT name=level_1_end", (unsigned long long)now);
			next_l1 = INT64_MAX;
			break;
		case 6: {
			if (plan.level >= 2u) {
				log_line("%llu EVT name=end", (unsigned long long)now);
			}
			break;
		}
		case 7:
			log_line("%llu EVT name=rate_script_1", (unsigned long long)now);
			script1_go = true;
			next_script1 = INT64_MAX;
			break;
		case 8:
			eps_report(now);
			next_eps += EPS_PERIOD_MS;
			break;
		case 9:
			orbit_report(now);
			next_orbit += ORBIT_PERIOD_MS;
			break;
		case 10:
			adcs_report(now);
			next_adcs += EPS_PERIOD_MS;
			break;
		}
		if (best == 6) {
			break;
		}
		if (next_eps < 0 || next_orbit < 0 || next_adcs < 0) {
			break;
		}
		now = k_uptime_get();
	}
	/* final summary line at the end of the plan */
	enum can_state st = CAN_STATE_ERROR_ACTIVE;
	struct can_bus_err_cnt ec = {0};

	(void)can_get_state(can, &st, &ec);
	log_line("%llu END txerr=%u rx_bad=%u violation=%u state=%d tec=%u rec=%u",
		 (unsigned long long)k_uptime_get(), (unsigned)tx_err, (unsigned)rx_bad,
		 (unsigned)rx_violation, (int)st, (unsigned)ec.tx_err_cnt, (unsigned)ec.rx_err_cnt);
	return 0;
}
