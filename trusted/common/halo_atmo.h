/* HALO flight profile and the 20-32 km layer of the standard atmosphere (spec section 3a).
 *
 * The BC computes the model in double. The model is fixed by the numbers below, so every
 * libm/log implementation of pow() must land on the same %.17g text; the equivalence test proves it.
 */
#ifndef HALO_ATMO_H
#define HALO_ATMO_H

#include <stdint.h>

#define HALO_ATMO_CHECK_PRESSURE 0x1u /* pressure off by more than 0.5 % of the model */
#define HALO_ATMO_CHECK_TEMP 0x2u     /* temperature off by more than 20 cdeg */

/* Altitude of the flight profile at t seconds: 21000 + 6 t metres. */
double halo_altitude_m(double t_s);

/* Layer temperature at t seconds in kelvin: 216.65 + 0.001 (h - 20000). */
double halo_temp_k(double t_s);

/* Layer pressure at t seconds in pascal: 5474.889 (216.65 / T)^34.1632. */
double halo_pressure_pa(double t_s);

/* pressure_pa as the meteo task reports it: rounded half away from zero. */
uint32_t halo_pressure_view(double t_s);

/* (T - 273.15) * 100 as the meteo task reports it in cdeg, rounded half away from zero. */
int16_t halo_temp_cdeg_view(double t_s);

/* Compare a reported pair with the model at meteo_t_ms. Returns 0 or HALO_ATMO_CHECK_* bits. */
int halo_atmo_check(uint32_t meteo_t_ms, uint32_t pressure_pa, int16_t temp_cdeg);

#endif