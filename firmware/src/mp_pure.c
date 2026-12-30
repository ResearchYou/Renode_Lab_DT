/* MedPanel: the pure functions. Yours to write; this stub builds and does nothing. */
#include <mp_pure.h>

void mp_debounce_init(struct mp_debounce *d)
{
	ARG_UNUSED(d);
}

bool mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out)
{
	ARG_UNUSED(d);
	ARG_UNUSED(raw);
	ARG_UNUSED(now_us);
	ARG_UNUSED(out);
	return false;
}

int8_t mp_decode_step(uint8_t prev_ab, uint8_t cur_ab)
{
	ARG_UNUSED(prev_ab);
	ARG_UNUSED(cur_ab);
	return 0;
}

bool mp_alarm_true(uint8_t cond, const struct mp_pump *p)
{
	ARG_UNUSED(cond);
	ARG_UNUSED(p);
	return false;
}

int8_t mp_priority(const bool active[4])
{
	ARG_UNUSED(active);
	return -1;
}