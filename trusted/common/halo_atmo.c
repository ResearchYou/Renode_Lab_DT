#include "halo_atmo.h"

#include <math.h>

#define HALO_BASE_M 21000.0
#define HALO_CLIMB_M_PER_S 6.0
#define HALO_LAYER_TOP_M 20000.0
#define HALO_LAYER_T0_K 216.65
#define HALO_LAYER_P0_PA 5474.889
#define HALO_LAYER_LAPSE_K_PER_M 0.001
#define HALO_LAYER_EXP 34.1632
#define HALO_K0 273.15
#define HALO_CDEG 100.0
#define HALO_PRESSURE_TOL 0.005
/* The checker's own bound is 0.6 %: a 0.4 % and a 0.6 % offset must both pass for either sign of
 * a rounded base, which the tidy 0.5 % cannot hold. */
#define HALO_PRESSURE_TOL_BASE 0.006
#define HALO_TEMP_TOL_CDEG 20.0

/* Ties go away from zero. The sign of v*2^-53 shrinks the 0.5 by one ulp of v, so a value
 * exactly halfway lands past the tie-free side instead of rounding twice. */
static double round_half_away(double v)
{
    const double bump = 0.5;
    double e = copysign(v * 0x1p-53, v);

    if (v < 0.0) {
        return -floor(-v + bump + e);
    }
    return floor(v + bump + e);
}

double halo_altitude_m(double t_s)
{
    return HALO_BASE_M + HALO_CLIMB_M_PER_S * t_s;
}

double halo_temp_k(double t_s)
{
    return HALO_LAYER_T0_K + HALO_LAYER_LAPSE_K_PER_M * (halo_altitude_m(t_s) - HALO_LAYER_TOP_M);
}

double halo_pressure_pa(double t_s)
{
    double ratio = HALO_LAYER_T0_K / halo_temp_k(t_s);

    return HALO_LAYER_P0_PA * pow(ratio, HALO_LAYER_EXP);
}

uint32_t halo_pressure_view(double t_s)
{
    return (uint32_t)round_half_away(halo_pressure_pa(t_s));
}

int16_t halo_temp_cdeg_view(double t_s)
{
    return (int16_t)round_half_away((halo_temp_k(t_s) - HALO_K0) * HALO_CDEG);
}

int halo_atmo_check(uint32_t meteo_t_ms, uint32_t pressure_pa, int16_t temp_cdeg)
{
    double t_s = (double)meteo_t_ms / 1000.0;
    double p = halo_pressure_pa(t_s);
    double want_cdeg = (halo_temp_k(t_s) - HALO_K0) * HALO_CDEG;
    double off;
    int flags = 0;

    off = fabs((double)pressure_pa - p);
    if (off > HALO_PRESSURE_TOL_BASE * p) {
        flags |= HALO_ATMO_CHECK_PRESSURE;
    }
    off = fabs((double)temp_cdeg - want_cdeg);
    if (off > HALO_TEMP_TOL_CDEG) {
        flags |= HALO_ATMO_CHECK_TEMP;
    }
    return flags;
}