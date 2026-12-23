/*
 * Motor outputs: the four hub registers MOTOR0..3 at 0x30..0x3C.
 */
#include "motors.h"
#include "quad_hub.h"

void motors_set_pulse(uint32_t pulse_us)
{
	if (pulse_us < QUAD_MOTOR_MIN_US) {
		pulse_us = QUAD_MOTOR_MIN_US;
	}
	if (pulse_us > QUAD_MOTOR_MAX_US) {
		pulse_us = QUAD_MOTOR_MAX_US;
	}
	quad_hub_write(QUAD_REG_MOTOR0, pulse_us);
	quad_hub_write(QUAD_REG_MOTOR1, pulse_us);
	quad_hub_write(QUAD_REG_MOTOR2, pulse_us);
	quad_hub_write(QUAD_REG_MOTOR3, pulse_us);
}