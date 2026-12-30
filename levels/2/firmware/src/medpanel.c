/* MedPanel level 1: read the knob, show the state. Polls every 10 ms on an absolute grid. */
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

static int32_t rate = RATE_INIT;
static int32_t rate_step = STEP_LOW;
static char shown[2][MP_COLUMNS];
static struct mp_debounce enc_db, sil_db, ack_db, push_db;
/* TODO(level 2): alarm state: active and latch bits, the 100 ms qualification timers, the silence deadline and the buzzer pattern. */

static const char *const PRIO[4] = { "H", "H", "M", "L" };
static const char *const NAME[4] = { "OCCLUSION", "AIR", "RESERVOIR", "BATTERY" };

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
	(void)now;
	/* TODO(level 2): silence mutes the buzzer for 2.0 s while something is annunciated; acknowledge clears every latch. */
	if (key == 2 && prev == 0 && val == 1) {
		rate_step = (rate_step == STEP_LOW) ? STEP_HIGH : STEP_LOW;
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

/* TODO(level 2): condition qualification with hysteresis and 100 ms, latch and acknowledge, silence, buzzer pattern and lamp. */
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
	/* TODO(level 2): initialize the alarm state. */
	for (;;) {
		uint32_t now = mp_now_us();
		int32_t left = (int32_t)(next - now);

		if (left > 0) {
			mp_sleep_us((uint32_t)left);
		}
		now = mp_now_us();
		process_inputs(mp_input_read(), (int32_t)now);
		mp_pump_read(&p);
		bool flags[4];

		for (int c = 0; c < 4; c++) {
			flags[c] = mp_alarm_true((uint8_t)c, &p);
		}
		int idx = mp_priority(flags);

		fill_rows(idx, &p, r0, r1);
		/* TODO(level 2): replace the raw truth table with the qualified, latched alarms and drive the buzzer and lamp. */
		show_rows(r0, r1);
		next += LOOP_US;
		if ((int32_t)(next - now) <= 0) {
			next = now + LOOP_US;
		}
	}
}
