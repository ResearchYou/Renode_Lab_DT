/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"

#include <mp_pure.h>
#include <string.h>

static struct mp_debounce debounce;
static uint8_t debounce_out;

static void debounce_init(const lk_args *in)
{
	(void)in;
	memset(&debounce, 0xA5, sizeof debounce); /* what was in RAM: the init has to set what the step needs */
	mp_debounce_init(&debounce);
	debounce_out = 0;
}

static void debounce_step(const lk_args *in)
{
	uint8_t raw = (uint8_t)lk_int(in, 0);
	uint32_t now_us = (uint32_t)lk_int(in, 1);
	uint8_t out = debounce_out;
	bool changed = mp_debounce_step(&debounce, raw, now_us, &out);

	/* A false call may write *out (the header does not say); the returned output is the
	 * value of the last accepted step, 0 before the first. */
	if (changed) {
		debounce_out = out;
	}
	lk_ret_i64(changed ? 1 : 0);
	lk_ret_i64(debounce_out);
}

static void decode_step(const lk_args *in)
{
	lk_ret_i64(mp_decode_step((uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1)));
}

static void alarm_true(const lk_args *in)
{
	struct mp_pump p;

	p.flow_mlh = (int16_t)lk_int(in, 1);
	p.reservoir_ml = (int16_t)lk_int(in, 2);
	p.pressure_mmhg = (int16_t)lk_int(in, 3);
	p.air_ul = (int16_t)lk_int(in, 4);
	p.battery_pct = (int16_t)lk_int(in, 5);
	lk_ret_i64(mp_alarm_true((uint8_t)lk_int(in, 0), &p) ? 1 : 0);
}

static void priority(const lk_args *in)
{
	bool active[4];

	for (int i = 0; i < 4; i++) {
		active[i] = lk_int(in, i) != 0;
	}
	lk_ret_i64(mp_priority(active));
}

static const lk_call calls[] = {
	{"debounce_init", debounce_init}, {"debounce_step", debounce_step},
	{"mp_decode_step", decode_step}, {"mp_alarm_true", alarm_true}, {"mp_priority", priority},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
