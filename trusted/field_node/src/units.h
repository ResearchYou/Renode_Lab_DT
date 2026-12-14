/* Register map of one field node (spec section 3).
 *
 * The callbacks serve the slave stack from the node's register image and the plant copy.
 * A write callback only validates: the plant inputs change when the write is confirmed on the
 * bus, never here. Inputs of the field devices are read-only views of the plant copy.
 */
#ifndef UNITS_H
#define UNITS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "mb_slave.h"

#define UNIT_COUNT 5u
#define UNIT_HMI 5u

#define COILS_PUMP 1u  /* RUN */
#define COILS_DOSE 1u  /* ENABLE */
#define COILS_TANK 1u  /* OUTLET_VALVE */
#define HOLDING_VFD 1u /* SPEED_PCT */
#define HOLDING_DOSE 1u /* DOSE_ML_H */
#define HOLDING_HMI 7u /* ALARM_BITS .. FLOW_LPM_X10 */
#define INPUT_PUMP 3u
#define INPUT_DOSE 2u
#define INPUT_TANK 2u
#define INPUT_ANALYZER 4u

#define HMI_HEARTBEAT 0x0002u
#define SPEED_MAX_PCT 100u
#define DOSE_MAX_ML_H 400u

struct plant_inputs;
struct plant_state;

/* Points the register callbacks at the node's plant copy. */
void units_attach(struct plant_state *s, struct plant_inputs *in);

/* Returns the register set of unit id (1..5), or NULL for another id. */
const struct mb_regs *unit_regs(unsigned unit);

/* True while unit is the HMI; the HMI stores its holding registers itself. */
bool unit_is_hmi(unsigned unit);

#endif