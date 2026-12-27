/* Phase order, durations, pedestrian clearance and lamp aspects. */
#include "corridor.h"

#define YELLOW_MS 300u
#define ALL_RED_MS 100u

uint32_t clearance_ms(uint32_t width_mm)
{
	return (width_mm + 11u) / 12u;
}

int seq_step(enum phase ph, uint32_t elapsed_ms, int pending,
	     const struct plan *p, uint32_t width_mm,
	     enum phase *next, int *consume)
{
	uint32_t want;

	(void)width_mm;
	*consume = 0;
	switch (ph) {
	case PH_G_MAIN:
		want = p->main_ms;
		break;
	case PH_G_CROSS:
		want = p->cross_ms;
		break;
	case PH_Y_MAIN:
	case PH_Y_CROSS:
		want = YELLOW_MS;
		break;
	case PH_AR_MAIN:
	case PH_AR_CROSS:
		want = ALL_RED_MS;
		break;
	default:
		return 0;
	}
	if (elapsed_ms < want) {
		return 0;
	}
	/* the six phases are consecutive in the enum, and repeat */
	*next = ph == PH_AR_CROSS ? PH_G_MAIN : (enum phase)(ph + 1);
	*consume = *next == PH_G_CROSS && pending > 0;
	return 1;
}

static uint32_t cross_aspects(uint32_t vehicle, uint8_t ped_mode, int flash_on)
{
	uint32_t ped = LAMP_PED_R;

	if (ped_mode == PED_WALK) {
		ped = LAMP_PED_G;
	} else if (ped_mode == PED_CLEAR) {
		ped = flash_on ? LAMP_PED_G : 0u;
	}
	return vehicle | ped;
}

uint32_t seq_aspects(enum phase ph, uint8_t ped_mode, int flash_on,
		     int preempt_group, uint32_t ped_clear_ms)
{
	(void)ped_clear_ms;
	switch (ph) {
	case PH_G_MAIN:
		return LAMP_MAIN_G | LAMP_CROSS_R | LAMP_PED_R;
	case PH_Y_MAIN:
		return LAMP_MAIN_Y | LAMP_CROSS_R | LAMP_PED_R;
	case PH_G_CROSS:
		return cross_aspects(LAMP_MAIN_R | LAMP_CROSS_G, ped_mode, flash_on);
	case PH_Y_CROSS:
		/* a pedestrian phase may still be clearing: MAIN is red */
		return cross_aspects(LAMP_MAIN_R | LAMP_CROSS_Y, ped_mode, flash_on);
	case PH_AR_CROSS:
		return cross_aspects(LAMP_MAIN_R | LAMP_CROSS_R, ped_mode, flash_on);
	case PH_FLASH_START:
	case PH_FAIL_FLASH:
		return flash_on ? LAMP_MAIN_Y | LAMP_CROSS_Y : 0u;
	case PH_PREEMPT_G:
		if (preempt_group == 1) {
			return LAMP_MAIN_R | LAMP_CROSS_G | LAMP_PED_R;
		}
		return LAMP_MAIN_G | LAMP_CROSS_R | LAMP_PED_R;
	default:
		return LAMP_MAIN_R | LAMP_CROSS_R | LAMP_PED_R;
	}
}
