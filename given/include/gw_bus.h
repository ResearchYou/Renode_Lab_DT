/* The RS-485 side of the gateway (given: src/rs485.c). usart6, 19200 8E1. */
#ifndef GW_BUS_H
#define GW_BUS_H

#include <zephyr/kernel.h>

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Sends the frame back to back and returns when the last byte has left. */
void rs485_send(const uint8_t *frame, size_t len);

/* The oldest received byte and the time it arrived, in microseconds since boot modulo 2^32
 * ((uint32_t)k_cyc_to_us_floor64(k_cycle_get_64()) is the same clock). Waits up to `wait`;
 * false when nothing came.
 */
bool rs485_get(uint8_t *byte, uint32_t *t_us, k_timeout_t wait);

/* Forgets every byte received and not yet read. */
void rs485_flush(void);

#endif
