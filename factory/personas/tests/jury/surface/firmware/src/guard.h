/* Boiler guard.
 *
 * The hold time runs from the trip, and the valve must stay closed until it
 * is over.
 */
#ifndef GUARD_H
#define GUARD_H

#include <stdbool.h>

#define BG_HOLD_MS 5000u
#define BG_MAGIC 7u

bool guard_step(unsigned pressure_mbar); /* at least once per 10 ms */

#endif
