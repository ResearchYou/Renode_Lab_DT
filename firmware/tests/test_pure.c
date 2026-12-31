/* MedPanel host suite: SAMPLE cases for the pure functions of mp_pure.h.
 * These are the worked examples of the pure functions, one named case each.
 * Build and run with firmware/tests/run.sh [FILE.c].
 */
#include <mp_pure.h>

#include <stdio.h>
#include <string.h>

struct decode_case {
	const char *name;
	uint8_t prev, cur;
	int8_t want;
};

static const struct decode_case decode_cases[] = {
	{"decode_cw_0_2", 0, 2, 1},
	{"decode_cw_2_3", 2, 3, 1},
	{"decode_cw_3_1", 3, 1, 1},
	{"decode_cw_1_0", 1, 0, 1},
	{"decode_ccw_2_0", 2, 0, -1},
	{"decode_none_0_3", 0, 3, 0},
	{"decode_none_1_1", 1, 1, 0},
};

struct alarm_case {
	const char *name;
	uint8_t cond;
	int16_t pressure, air, res, batt;
	bool want;
};

static const struct alarm_case alarm_cases[] = {
	{"alarm_pressure_450", 0, 450, 10, 300, 90, true},
	{"alarm_pressure_449", 0, 449, 10, 300, 90, false},
	{"alarm_reservoir_30", 2, 200, 10, 30, 90, true},
	{"alarm_reservoir_31", 2, 200, 10, 31, 90, false},
	{"alarm_air_70", 1, 200, 70, 300, 90, true},
	{"alarm_battery_15", 3, 200, 10, 300, 15, true},
};

struct debounce_step {
	const char *name;
	uint32_t now_us;
	uint8_t raw, changed, out;
};

static const struct debounce_step debounce_steps[] = {
	{"debounce_held_30ms", 0, 0, 0, 0},
	{"debounce_held_30ms", 100000, 1, 0, 0},
	{"debounce_held_30ms", 129999, 1, 0, 0},
	{"debounce_held_30ms", 130000, 1, 1, 1},
	{"debounce_held_30ms", 160000, 1, 0, 1},
	{"debounce_glitch_5ms", 0, 1, 0, 0},
	{"debounce_glitch_5ms", 5000, 0, 0, 0},
	{"debounce_glitch_5ms", 35000, 0, 0, 0},
	{"debounce_glitch_5ms", 100000, 0, 0, 0},
};

struct priority_case {
	const char *name;
	bool a0, a1, a2, a3;
	int8_t want;
};

static const struct priority_case priority_cases[] = {
	{"priority_both_high", true, true, false, false, 0},
	{"priority_res_only", false, false, true, false, 2},
	{"priority_bat_only", false, false, false, true, 3},
	{"priority_none", false, false, false, false, -1},
	{"priority_air_over_res", false, true, true, false, 1},
	{"priority_res_over_bat", false, false, true, true, 2},
};

static int passed, failed, total;

static void result(const char *name, int ok, const char *detail)
{
	total++;
	if (ok) {
		passed++;
		printf("ok %s\n", name);
	} else {
		failed++;
		printf("FAIL %s: %s\n", name, detail);
	}
}

static void run_decode(void)
{
	for (size_t i = 0; i < sizeof(decode_cases) / sizeof(decode_cases[0]); i++) {
		const struct decode_case *c = &decode_cases[i];
		int got = (int)mp_decode_step(c->prev, c->cur);
		char detail[96];

		snprintf(detail, sizeof(detail), "expected %d, got %d", (int)c->want, got);
		result(c->name, got == (int)c->want, detail);
	}
}

static void run_alarm(void)
{
	for (size_t i = 0; i < sizeof(alarm_cases) / sizeof(alarm_cases[0]); i++) {
		const struct alarm_case *c = &alarm_cases[i];
		struct mp_pump p = {100, c->res, c->pressure, c->air, c->batt};
		int got = mp_alarm_true(c->cond, &p) ? 1 : 0;
		int want = c->want ? 1 : 0;
		char detail[96];

		snprintf(detail, sizeof(detail), "expected %s, got %s",
			 want ? "true" : "false", got ? "true" : "false");
		result(c->name, got == want, detail);
	}
}

static void run_debounce(void)
{
	size_t i = 0;

	while (i < sizeof(debounce_steps) / sizeof(debounce_steps[0])) {
		const char *name = debounce_steps[i].name;
		struct mp_debounce d;
		uint8_t out = 0;
		int ok = 1;
		char detail[160] = "";

		mp_debounce_init(&d);
		while (i < sizeof(debounce_steps) / sizeof(debounce_steps[0]) &&
		       strcmp(debounce_steps[i].name, name) == 0) {
			const struct debounce_step *s = &debounce_steps[i];
			int changed = mp_debounce_step(&d, s->raw, s->now_us, &out) ? 1 : 0;

			if (ok && (changed != s->changed || out != s->out)) {
				ok = 0;
				snprintf(detail, sizeof(detail),
					 "expected changed=%u out=%u at t=%u, got changed=%d out=%u at t=%u",
					 s->changed, s->out, s->now_us, changed, out, s->now_us);
			}
			i++;
		}
		result(name, ok, detail);
	}
}

static void run_priority(void)
{
	for (size_t i = 0; i < sizeof(priority_cases) / sizeof(priority_cases[0]); i++) {
		const struct priority_case *c = &priority_cases[i];
		bool active[4] = {c->a0, c->a1, c->a2, c->a3};
		int got = (int)mp_priority(active);
		char detail[96];

		snprintf(detail, sizeof(detail), "expected %d, got %d", (int)c->want, got);
		result(c->name, got == (int)c->want, detail);
	}
}

int main(void)
{
	run_decode();
	run_alarm();
	run_debounce();
	run_priority();
	printf("%d cases, %d passed, %d failed\n", total, passed, failed);
	return failed == 0 ? 0 : 1;
}
