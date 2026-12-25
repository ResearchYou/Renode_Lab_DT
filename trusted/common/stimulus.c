#include "stimulus.h"

#include <string.h>

#include "faults.h"

#define CELL_MAH ((uint32_t)(PACK_DEFAULT_CAP_AH * 1000.0))
#define CELL_E4 7000u
struct stimulus stimulus = {
	.magic = STIMULUS_MAGIC,
	.cap_mah = {CELL_MAH, CELL_MAH, CELL_MAH, CELL_MAH, CELL_MAH, 10000u, CELL_MAH, CELL_MAH,
		    CELL_MAH, CELL_MAH, CELL_MAH, CELL_MAH, CELL_MAH, CELL_MAH, CELL_MAH, CELL_MAH},
	.soc0_e4 = {CELL_E4, CELL_E4, CELL_E4, CELL_E4, CELL_E4, 4400u, CELL_E4, CELL_E4,
		    CELL_E4, CELL_E4, CELL_E4, CELL_E4, 8800u, CELL_E4, CELL_E4, CELL_E4},
	.f4_start_us = F4_START_US,
	.f4_end_us = F4_END_US,
	.f5_after_us = F5_AFTER_US,
	.f8_after_us = F8_AFTER_US,
	.f9_after_us = F9_AFTER_US,
	.f7_tick = F7_START_TICK,
	.f10_tick = F10_START_TICK,
};

uint32_t stimulus_sum(const struct stimulus *s)
{
	const uint32_t *w = (const uint32_t *)s;
	uint32_t h = 2166136261u;

	for (size_t i = 0; i + 1u < STIMULUS_WORDS; i++) {
		h = (h ^ w[i]) * 16777619u;
	}
	return h;
}

bool stimulus_load(const uint32_t *words)
{
	struct stimulus s;

	memcpy(&s, words, sizeof(s));
	if (s.magic != STIMULUS_MAGIC || s.sum != stimulus_sum(&s)) {
		stimulus.sum = stimulus_sum(&stimulus);
		return false;
	}
	stimulus = s;
	return true;
}

void stimulus_pack_params(struct pack_params *p)
{
	pack_default_params(p);
	p->plateau_tick = stimulus.plateau_tick;
	for (int i = 0; i < PACK_CELLS; i++) {
		p->cap_ah[i] = (double)stimulus.cap_mah[i] / 1000.0;
		p->soc0[i] = (double)stimulus.soc0_e4[i] / 10000.0;
	}
}
