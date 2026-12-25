#include "halo.h"

#include <math.h>

#define ATMO_BASE_M 21000.0f
#define ATMO_CLIMB_M_PER_S 6.0f
#define ATMO_LAYER_TOP_M 20000.0f
#define ATMO_LAYER_T0_K 216.65f
#define ATMO_LAYER_P0_PA 5474.889f
#define ATMO_LAYER_LAPSE_K_PER_M 0.001f
#define ATMO_LAYER_EXP 34.1632f
#define ATMO_K0 273.15f
#define ATMO_CDEG 100.0f

/* Single precision, as the flight computer's software FPU needs it: the BC's double
 * model is the reference and the tolerances leave room for float. Ties go away from zero. */
static float round_half_away(float v)
{
    const float bump = 0.5f;

    if (v < 0.0f) {
        return -floorf(-v + bump);
    }
    return floorf(v + bump);
}

float atmo_altitude_m(float t_s)
{
    return ATMO_BASE_M + ATMO_CLIMB_M_PER_S * t_s;
}

float atmo_temp_k(float t_s)
{
    return ATMO_LAYER_T0_K + ATMO_LAYER_LAPSE_K_PER_M * (atmo_altitude_m(t_s) - ATMO_LAYER_TOP_M);
}

float atmo_pressure_pa(float t_s)
{
    float ratio = ATMO_LAYER_T0_K / atmo_temp_k(t_s);

    return ATMO_LAYER_P0_PA * powf(ratio, ATMO_LAYER_EXP);
}

uint32_t atmo_pressure_view(float t_s)
{
    return (uint32_t)round_half_away(atmo_pressure_pa(t_s));
}

int16_t atmo_temp_cdeg_view(float t_s)
{
    return (int16_t)round_half_away((atmo_temp_k(t_s) - ATMO_K0) * ATMO_CDEG);
}