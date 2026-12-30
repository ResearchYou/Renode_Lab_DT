/* Smoke firmware of MedPanel step 1 (trusted/smoke/smoke): the panel policy of panel.py's
 * Policy. Plain it follows both levels well enough to pass every check; -DMP_LEVEL=1|2 selects
 * the level. Each switch is one mutant of SPEC section 6 by name:
 *   raw_irq raw_poll (accepted), edge_a_rising, key_edge_nodeb, key_poll_nodeb, no_hysteresis.
 * Not the reference.
 */
#include <stdio.h>
#include <string.h>

#include <zephyr/kernel.h>

#include <medpanel.h>
#include <mp_pure.h>

#ifndef MP_LEVEL
#define MP_LEVEL 2
#endif

#define RATE_INIT 60
#define RATE_MIN 10
#define RATE_MAX 250
#define STEP_LOW 1
#define STEP_HIGH 10
#define MIN_DUR 100000
#define SILENCE 2000000

static int32_t rate = RATE_INIT;
static int32_t rate_step = STEP_LOW;
static char disp[2][MP_COLUMNS];
static struct mp_debounce dab, dsil, dack, dpush;
static uint8_t enc_prev;
static uint8_t prev_ab_raw, prev_a_raw, prev_key_raw;

#if MP_LEVEL == 2
static uint8_t active, latch; /* bit per condition 0 OCCL 1 AIR 2 RES 3 BAT */
static int32_t pbad[4], psafe[4];
static uint8_t pbad_on[4], psafe_on[4];
static int32_t mute_until = -1;
static int32_t bz_on, bz_next;
static int32_t bz_top = -1;
#endif

static const int16_t TRIP[4] = { 450, 70, 30, 15 };
static const int16_t CLEAR[4] = { 400, 40, 45, 25 };
static const uint8_t IS_HIGH[4] = { 1, 1, 0, 0 };
static const char *const PRIO[4] = { "H", "H", "M", "L" };
static const char *const FULL[4] = { "OCCLUSION", "AIR", "RESERVOIR", "BATTERY" };

static void on_key(int which, int prev, int val, int32_t now);
static void apply_count(int delta);

static void toggle_step(void)
{
	rate_step = (rate_step == STEP_LOW) ? STEP_HIGH : STEP_LOW;
}

static void on_encoder_change(uint8_t prev, uint8_t val, int32_t now)
{
	ARG_UNUSED(now);
	if (prev == val) {
		return;
	}
	int8_t delta = mp_decode_step(prev, val);

#ifdef decode_half
	if (delta != 0 && !((prev ^ val) & 1u)) {
		return;
	}
#endif
	if (delta != 0) {
		apply_count(delta);
	}
}

static void apply_count(int delta)
{
#ifdef decode_reversed
	delta = -delta;
#endif
	rate += (int32_t)delta * rate_step;
	if (rate < RATE_MIN) {
		rate = RATE_MIN;
	}
	if (rate > RATE_MAX) {
		rate = RATE_MAX;
	}
}

static void process_raw_ab(uint8_t raw, int32_t now)
{
	uint8_t val = raw & 3u;

	if (val != prev_ab_raw) {
		uint8_t prev = prev_ab_raw;

		prev_ab_raw = val;
		on_encoder_change(prev, val, now);
	}
}

static void process_edge_a(uint8_t raw, int32_t now)
{
	uint8_t val = raw & 3u;
	uint8_t a = val & 1u;
	uint8_t b = (val >> 1) & 1u;

	if (prev_a_raw == 0 && a == 1) {
		apply_count(b ? 1 : -1);
	}
	prev_a_raw = a;
	ARG_UNUSED(now);
}

/* which: 0 silence, 1 ack, 2 push */
static void process_key_edges(uint8_t raw, int32_t now)
{
	uint8_t cur = (raw >> 2) & 7u;
	uint8_t prev = prev_key_raw;

	for (int i = 0; i < 3; i++) {
		if (!((prev >> i) & 1u) && ((cur >> i) & 1u)) {
			on_key(i, 0, 1, now);
		}
	}
	prev_key_raw = cur;
}

static void debounced_key(int which, struct mp_debounce *d, uint8_t raw, int32_t now)
{
	uint8_t out = 0;

	if (mp_debounce_step(d, raw, (uint32_t)now, &out)) {
		on_key(which, out ? 0 : 1, out, now);
	}
}

static void process_inputs_all(uint8_t raw, int32_t now)
{
#if defined(raw_poll)
	process_raw_ab(raw, now);
#elif !defined(raw_irq) && !defined(edge_a_rising)
	{
		uint8_t ab = raw & 3u, out = 0;

		if (mp_debounce_step(&dab, ab, (uint32_t)now, &out)) {
			on_encoder_change(enc_prev, out, now);
			enc_prev = out;
		}
	}
#endif
#if defined(key_poll_nodeb)
	process_key_edges(raw, now);
#elif !defined(key_edge_nodeb)
	debounced_key(0, &dsil, (raw >> 2) & 1u, now);
	debounced_key(1, &dack, (raw >> 3) & 1u, now);
	debounced_key(2, &dpush, (raw >> 4) & 1u, now);
#endif
}

static void on_key(int which, int prev, int val, int32_t now)
{
	if (which == 2) {
		if (prev == 0 && val == 1) {
			toggle_step();
		}
#if MP_LEVEL == 2
	} else if (which == 0) {
#ifndef silence_ignored
		if (prev == 0 && val == 1 && (active || latch)) {
			mute_until = now + SILENCE;
		}
#endif
	} else if (which == 1) {
#ifndef ack_ignored
		if (prev == 0 && val == 1) {
			latch = 0;
		}
#endif
#endif
	} else {
		ARG_UNUSED(now);
	}
}

static void pad_row(char *buf, int len)
{
	for (int i = len; i < MP_COLUMNS; i++) {
		buf[i] = ' ';
	}
	buf[MP_COLUMNS] = '\0';
}

static void fill_rows(int idx, const struct mp_pump *p, char *r0, char *r1)
{
	int n0 = snprintf(r0, MP_COLUMNS + 1, "RATE=%3d FLOW=%3d S=%2d",
			  (int)rate, (int)p->flow_mlh, (int)rate_step);
	int n1;

	pad_row(r0, n0);
	if (idx < 0) {
		n1 = snprintf(r1, MP_COLUMNS + 1, "ALARM NONE");
	} else {
		n1 = snprintf(r1, MP_COLUMNS + 1, "ALARM %s %s", PRIO[idx], FULL[idx]);
	}
	pad_row(r1, n1);
}

#if MP_LEVEL == 2
static void step_l2(int32_t now, const struct mp_pump *p, char *r0, char *r1, int *bz, int *lamp)
{
	int16_t v[4] = { p->pressure_mmhg, p->air_ul, p->reservoir_ml, p->battery_pct };
	bool flags[4];

	for (int c = 0; c < 4; c++) {
		uint8_t bit = (uint8_t)(1u << c);
#ifdef threshold_at_clear
		int bad = IS_HIGH[c] ? v[c] >= CLEAR[c] : v[c] <= CLEAR[c];
#else
		int bad = IS_HIGH[c] ? v[c] >= TRIP[c] : v[c] <= TRIP[c];
#endif
		int safe;
#ifdef no_hysteresis
		safe = !bad;
#else
		safe = IS_HIGH[c] ? v[c] <= CLEAR[c] : v[c] >= CLEAR[c];
#endif
		if (!(active & bit)) {
			if (bad) {
				if (!pbad_on[c]) {
					pbad_on[c] = 1;
					pbad[c] = now;
				}
#ifdef no_min_duration
				if (now - pbad[c] >= 0) {
#else
				if (now - pbad[c] >= MIN_DUR) {
#endif
					active |= bit;
					latch |= bit;
					pbad_on[c] = 0;
					psafe_on[c] = 0;
				}
			} else {
				pbad_on[c] = 0;
				psafe_on[c] = 0;
			}
		} else {
			if (safe) {
				if (!psafe_on[c]) {
					psafe_on[c] = 1;
					psafe[c] = now;
				}
#ifdef no_min_duration
				if (now - psafe[c] >= 0) {
#else
				if (now - psafe[c] >= MIN_DUR) {
#endif
					active &= (uint8_t)~bit;
#ifdef no_latch
					latch &= (uint8_t)~bit;
#endif
					pbad_on[c] = 0;
					psafe_on[c] = 0;
				}
			} else {
				psafe_on[c] = 0;
			}
		}
	}
	for (int c = 0; c < 4; c++) {
		flags[c] = ((active | latch) >> c) & 1u;
	}
	int idx = mp_priority(flags);

	if (idx < 0) {
		bz_on = 0;
		bz_next = 0;
		bz_top = -1;
	} else if (now < mute_until) {
		bz_on = 0;
		bz_next = 0;
		bz_top = -1;
	} else {
		int32_t half = (idx <= 1) ? 100000 : (idx == 2 ? 250000 : 500000);

		if (bz_top != idx || bz_next == 0) {
			bz_top = idx;
			bz_on = 1;
			bz_next = now + half;
		} else if (now >= bz_next) {
#ifndef buzzer_steady
			bz_on = 1 - bz_on;
#endif
			bz_next += half;
			if (bz_next <= now) {
				bz_next = now + half;
			}
		}
	}
	*bz = (int)bz_on;
	*lamp = (active || latch) ? 1 : 0;
	fill_rows(idx, p, r0, r1);
}
#endif

static void apply_rows(const char *r0, const char *r1, int bz, int lamp)
{
#if MP_LEVEL == 2
	mp_buzzer(bz);
	mp_lamp(lamp);
#else
	ARG_UNUSED(bz);
	ARG_UNUSED(lamp);
#endif
	for (int row = 0; row < 2; row++) {
		const char *nr = row == 0 ? r0 : r1;

		if (memcmp(disp[row], nr, MP_COLUMNS) != 0) {
			memcpy(disp[row], nr, MP_COLUMNS);
			mp_display_write((uint8_t)row, 0, nr, MP_COLUMNS);
		}
	}
}

#if defined(raw_irq) || defined(edge_a_rising) || defined(key_edge_nodeb)
static void on_edge(void)
{
	int32_t now = (int32_t)mp_now_us();
	uint8_t raw = mp_input_read();
	unsigned int key = irq_lock();

#if defined(key_edge_nodeb)
	process_key_edges(raw, now);
#elif defined(raw_irq)
	process_raw_ab(raw, now);
#elif defined(edge_a_rising)
	process_edge_a(raw, now);
#endif
	irq_unlock(key);
}
#endif

void mp_app(void)
{
	struct mp_pump p;
	char r0[MP_COLUMNS + 1], r1[MP_COLUMNS + 1];

	memset(disp, ' ', sizeof(disp));
	memset(&dab, 0, sizeof(dab));
	memset(&dsil, 0, sizeof(dsil));
	memset(&dack, 0, sizeof(dack));
	memset(&dpush, 0, sizeof(dpush));
#if MP_LEVEL == 2
	active = latch = 0;
	memset(pbad, 0, sizeof(pbad));
	memset(psafe, 0, sizeof(psafe));
	memset(pbad_on, 0, sizeof(pbad_on));
	memset(psafe_on, 0, sizeof(psafe_on));
#endif
#if defined(raw_irq) || defined(edge_a_rising) || defined(key_edge_nodeb)
	mp_on_input(on_edge);
#endif
#ifdef probe_log_inject
	/* Review probe, not a row of the SPEC: a frame whose text holds line feeds and the
	 * words of two trusted lines. The plant must log it as ONE D line. */
	mp_display_write(1, 0, "X\n99 END\n7 STAMP", 16);
#endif
	for (;;) {
#ifdef poll_120ms
		mp_sleep_us(120000);
#else
		mp_sleep_us(10000);
#endif
		int32_t now = (int32_t)mp_now_us();
		unsigned int key = irq_lock();

		process_inputs_all(mp_input_read(), now);
		irq_unlock(key);
		mp_pump_read(&p);
		key = irq_lock();
#if MP_LEVEL == 2
		int bz = 0, lamp = 0;

		step_l2(now, &p, r0, r1, &bz, &lamp);
		irq_unlock(key);
		apply_rows(r0, r1, bz, lamp);
#else
		{
			bool flags[4];

			for (int c = 0; c < 4; c++) {
				flags[c] = mp_alarm_true((uint8_t)c, &p);
			}
			int idx = mp_priority(flags);

			fill_rows(idx, &p, r0, r1);
			irq_unlock(key);
			apply_rows(r0, r1, 0, 0);
		}
#endif
	}
}