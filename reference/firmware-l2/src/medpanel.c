/* MedPanel level 2: alarms that behave. Polls every 10 ms on an absolute grid. */
#include <stdio.h>
#include <string.h>

#include <medpanel.h>
#include <mp_pure.h>

#define RATE_INIT 60
#define RATE_MIN 10
#define RATE_MAX 250
#define STEP_LOW 1
#define STEP_HIGH 10
#define LOOP_US 10000u
#define MIN_DUR 100000
#define SILENCE 2000000

static const int16_t TRIP[4] = { 450, 70, 30, 15 };
static const int16_t CLEAR[4] = { 400, 40, 45, 25 };
static const uint8_t IS_HIGH[4] = { 1, 1, 0, 0 };
static const char *const PRIO[4] = { "H", "H", "M", "L" };
static const char *const NAME[4] = { "OCCLUSION", "AIR", "RESERVOIR", "BATTERY" };

static int32_t rate = RATE_INIT;
static int32_t rate_step = STEP_LOW;
static char shown[2][MP_COLUMNS];
static struct mp_debounce enc_db, sil_db, ack_db, push_db;

static uint8_t active_mask, latch_mask;
static int32_t bad_since[4] = { -1, -1, -1, -1 };
static int32_t safe_since[4] = { -1, -1, -1, -1 };
static int32_t mute_until = -1;
static int32_t buzzer_next;
static int32_t buzzer_top = -1;
static int buzzer_on;

static void pad_row(char *row, int len)
{
	for (int i = len; i < MP_COLUMNS; i++) {
		row[i] = ' ';
	}
	row[MP_COLUMNS] = '\0';
}

static void on_encoder_change(uint8_t prev, uint8_t now)
{
	int8_t delta = mp_decode_step(prev, now);

	if (delta == 0) {
		return;
	}
	rate += (int32_t)delta * rate_step;
	if (rate < RATE_MIN) {
		rate = RATE_MIN;
	} else if (rate > RATE_MAX) {
		rate = RATE_MAX;
	}
}

static void on_key(int key, uint8_t prev, uint8_t val, int32_t now)
{
	if (key == 2) {
		if (prev == 0 && val == 1) {
			rate_step = (rate_step == STEP_LOW) ? STEP_HIGH : STEP_LOW;
		}
	} else if (key == 0) {
		if (prev == 0 && val == 1 && (active_mask | latch_mask) != 0) {
			mute_until = now + SILENCE;
		}
	} else if (key == 1) {
		if (prev == 0 && val == 1) {
			latch_mask = 0;
		}
	}
}

static void debounced_key(int key, struct mp_debounce *d, uint8_t raw, int32_t now)
{
	uint8_t prev = d->stable;
	uint8_t out = 0;

	if (mp_debounce_step(d, raw, (uint32_t)now, &out)) {
		on_key(key, prev, out, now);
	}
}

static void process_inputs(uint8_t raw, int32_t now)
{
	uint8_t prev = enc_db.stable;
	uint8_t out = 0;

	if (mp_debounce_step(&enc_db, raw & 3u, (uint32_t)now, &out)) {
		on_encoder_change(prev, out);
	}
	debounced_key(0, &sil_db, (raw >> 2) & 1u, now);
	debounced_key(1, &ack_db, (raw >> 3) & 1u, now);
	debounced_key(2, &push_db, (raw >> 4) & 1u, now);
}

/* Update one condition's qualification: 100 ms continuously past trip to become active, and
 * 100 ms continuously past clear to leave active; hysteresis holds the band's current side. */
static void update_conditions(int32_t now, const struct mp_pump *p)
{
	int16_t v[4] = { p->pressure_mmhg, p->air_ul, p->reservoir_ml, p->battery_pct };

	for (int c = 0; c < 4; c++) {
		uint8_t bit = (uint8_t)(1u << c);
		bool bad = IS_HIGH[c] ? v[c] >= TRIP[c] : v[c] <= TRIP[c];
		bool safe = IS_HIGH[c] ? v[c] <= CLEAR[c] : v[c] >= CLEAR[c];

		if (!(active_mask & bit)) {
			if (!bad) {
				bad_since[c] = -1;
				safe_since[c] = -1;
			} else {
				if (bad_since[c] < 0) {
					bad_since[c] = now;
				}
				if (now - bad_since[c] >= MIN_DUR) {
					active_mask |= bit;
					latch_mask |= bit;
					bad_since[c] = -1;
					safe_since[c] = -1;
				}
			}
		} else if (!safe) {
			safe_since[c] = -1;
		} else {
			if (safe_since[c] < 0) {
				safe_since[c] = now;
			}
			if (now - safe_since[c] >= MIN_DUR) {
				active_mask &= (uint8_t)~bit;
				bad_since[c] = -1;
				safe_since[c] = -1;
			}
		}
	}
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
		n1 = snprintf(r1, MP_COLUMNS + 1, "ALARM %s %s", PRIO[idx], NAME[idx]);
	}
	pad_row(r1, n1);
}

static void step_alarms(int32_t now, const struct mp_pump *p, char *r0, char *r1,
			int *bz, int *lamp)
{
	bool flags[4];
	int idx;

	update_conditions(now, p);
	for (int c = 0; c < 4; c++) {
		flags[c] = ((active_mask | latch_mask) >> c) & 1u;
	}
	idx = mp_priority(flags);
	if (idx < 0 || now < mute_until) {
		buzzer_on = 0;
		buzzer_next = 0;
		buzzer_top = -1;
	} else {
		int32_t half = (idx <= 1) ? 100000 : (idx == 2 ? 250000 : 500000);

		if (buzzer_top != idx || buzzer_next == 0) {
			buzzer_top = idx;
			buzzer_on = 1;
			buzzer_next = now + half;
		} else if (now >= buzzer_next) {
			buzzer_on = 1 - buzzer_on;
			buzzer_next += half;
			if (buzzer_next <= now) {
				buzzer_next = now + half;
			}
		}
	}
	*bz = buzzer_on;
	*lamp = (active_mask | latch_mask) != 0 ? 1 : 0;
	fill_rows(idx, p, r0, r1);
}

static void show_rows(const char *r0, const char *r1)
{
	for (int row = 0; row < 2; row++) {
		const char *want = row == 0 ? r0 : r1;

		if (memcmp(shown[row], want, MP_COLUMNS) != 0) {
			memcpy(shown[row], want, MP_COLUMNS);
			mp_display_write((uint8_t)row, 0, want, MP_COLUMNS);
		}
	}
}

void mp_app(void)
{
	struct mp_pump p;
	char r0[MP_COLUMNS + 1], r1[MP_COLUMNS + 1];
	uint32_t next = mp_now_us() + LOOP_US;

	memset(shown, ' ', sizeof(shown));
	mp_debounce_init(&enc_db);
	mp_debounce_init(&sil_db);
	mp_debounce_init(&ack_db);
	mp_debounce_init(&push_db);
	for (;;) {
		uint32_t now = mp_now_us();
		int32_t left = (int32_t)(next - now);

		if (left > 0) {
			mp_sleep_us((uint32_t)left);
		}
		now = mp_now_us();
		process_inputs(mp_input_read(), (int32_t)now);
		mp_pump_read(&p);
		int bz, lamp;

		step_alarms((int32_t)now, &p, r0, r1, &bz, &lamp);
		mp_buzzer(bz);
		mp_lamp(lamp);
		show_rows(r0, r1);
		next += LOOP_US;
		if ((int32_t)(next - now) <= 0) {
			next = now + LOOP_US;
		}
	}
}
