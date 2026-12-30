/* MedPanel: the pure functions. Yours to write; this stub builds and does nothing. */
#include <mp_pure.h>

void mp_debounce_init(struct mp_debounce *d)
{
	(void)d;
}

bool mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out)
{
	(void)d;
	(void)raw;
	(void)now_us;
	(void)out;
	return false;
}

int8_t mp_decode_step(uint8_t prev_ab, uint8_t cur_ab)
{
	(void)prev_ab;
	(void)cur_ab;
	return 0;
}

bool mp_alarm_true(uint8_t cond, const struct mp_pump *p)
{
	(void)cond;
	(void)p;
	return false;
}

int8_t mp_priority(const bool active[4])
{
	(void)active;
	return -1;
}