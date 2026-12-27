/* Corridor plan arithmetic and the bounded rate correction. */
#include "corridor.h"

#define WAVE_LEAD_MS 2u
#define SLEW_PPM_PER_MS 200
#define SLEW_MAX_PPM 600

uint32_t offset_for_travel(uint32_t travel_ms, uint32_t cycle_ms)
{
	if (travel_ms == 0 || cycle_ms == 0) {
		return 0;
	}
	/* + cycle - lead: no unsigned wrap for a travel time below the lead */
	return (travel_ms % cycle_ms + cycle_ms - WAVE_LEAD_MS % cycle_ms) % cycle_ms;
}

uint32_t corridor_phase(uint32_t corridor_ms, uint32_t offset_ms, uint32_t cycle_ms)
{
	if (cycle_ms == 0) {
		return 0;
	}
	return (corridor_ms % cycle_ms + cycle_ms - offset_ms % cycle_ms) % cycle_ms;
}

int32_t slew_ppm(int32_t phase_err_ms)
{
	/* limit the error first, so that the product cannot overflow */
	int32_t limit = SLEW_MAX_PPM / SLEW_PPM_PER_MS;

	if (phase_err_ms > limit) {
		return -SLEW_MAX_PPM;
	}
	if (phase_err_ms < -limit) {
		return SLEW_MAX_PPM;
	}
	return -phase_err_ms * SLEW_PPM_PER_MS;
}
