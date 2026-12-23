#ifndef QUAD_MOTORS_H
#define QUAD_MOTORS_H

#include <stdint.h>

/* Write the same pulse (1000..2000 us) to MOTOR0..MOTOR3. */
void motors_set_pulse(uint32_t pulse_us);

#endif /* QUAD_MOTORS_H */