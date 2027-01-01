/*
 * UnderDeck sensor hub register map (the participant's datasheet).
 *
 * All registers are 32-bit, little-endian, at 0x50000000 + offset.  Reads have no side
 * effects except STATUS, whose read clears the pending NEW bits and drops the data-ready
 * IRQ (NVIC line 62).  The IRQ fires at every IMU sample (500 Hz).
 */
#ifndef QUAD_HUB_H
#define QUAD_HUB_H

#include <stdint.h>

#define QUAD_HUB_BASE 0x50000000u
#define QUAD_HUB_ID_VALUE 0x51484231u /* "QHB1" */

/* Register offsets.  Every *_SEQ register is a counter (new sample or pilot command), not time. */
#define QUAD_REG_ID        0x00u
#define QUAD_REG_STATUS    0x04u
#define QUAD_REG_IMU_SEQ   0x08u
#define QUAD_REG_ACC_Z     0x0Cu
#define QUAD_REG_BARO_SEQ  0x10u
#define QUAD_REG_BARO_P    0x14u
#define QUAD_REG_RANGE_SEQ 0x18u
#define QUAD_REG_RANGE_MM  0x1Cu
#define QUAD_REG_RC_SEQ    0x20u
#define QUAD_REG_RC_ARM    0x24u
#define QUAD_REG_RC_ALT_MM 0x28u
#define QUAD_REG_MOTOR0    0x30u
#define QUAD_REG_MOTOR1    0x34u
#define QUAD_REG_MOTOR2    0x38u
#define QUAD_REG_MOTOR3    0x3Cu
#define QUAD_REG_MODE      0x40u
#define QUAD_REG_LOOP      0x44u

/* STATUS bits. */
#define QUAD_STATUS_IMU_NEW   0x1u
#define QUAD_STATUS_BARO_NEW  0x2u
#define QUAD_STATUS_RANGE_NEW 0x4u
#define QUAD_STATUS_RC_NEW    0x8u

/* MODE register values (logged by the plant). */
#define QUAD_MODE_DISARMED     0u
#define QUAD_MODE_TAKEOFF      1u
#define QUAD_MODE_HOLD         2u
#define QUAD_MODE_FAILSAFE     3u
#define QUAD_MODE_LANDED       4u

/* Sensor scales and limits from the datasheet / SPEC section 4.
 * ACC_Z is the raw reading including gravity; the water surface and the platform are both z = 0. */
#define QUAD_HUB_IRQ_LINE       62
#define QUAD_IMU_HZ             500
#define QUAD_IMU_DT_S           (1.0f / 500.0f)
#define QUAD_ACC_SCALE_MS2_PER_LSB  0.001f
#define QUAD_BARO_PA_PER_LSB    0.0625f
#define QUAD_PA_PER_M           11.9f
#define QUAD_GRAVITY_MS2        9.81f
#define QUAD_RANGE_INVALID      0xFFFFFFFFu
#define QUAD_RANGE_VALID_MIN_MM 50u
#define QUAD_RANGE_VALID_MAX_MM 4000u

/* Motor command range, microseconds. */
#define QUAD_MOTOR_MIN_US 1000u
#define QUAD_MOTOR_MAX_US 2000u

/* Hub register accessor (volatile, byte-offset based). */
static inline volatile uint32_t *quad_hub_reg(uint32_t offset)
{
	return (volatile uint32_t *)(uintptr_t)(QUAD_HUB_BASE + offset);
}

static inline uint32_t quad_hub_read(uint32_t offset)
{
	return *quad_hub_reg(offset);
}

static inline void quad_hub_write(uint32_t offset, uint32_t value)
{
	*quad_hub_reg(offset) = value;
}

#endif /* QUAD_HUB_H */