/* Modbus RTU frames. Pure functions, also built on a host.
 *
 * struct rtu_rx, the receiver of one reply, is yours: define it in a file src/rtu_rx.h of your
 * own (this header includes it). A struct rtu_rx filled with zero bytes must be an empty receiver.
 */
#ifndef RTU_H
#define RTU_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "rtu_rx.h"

uint16_t crc16_modbus(const uint8_t *p, size_t n);

/* unit, PDU, CRC; returns the length of the frame. */
size_t rtu_build(uint8_t *out, uint8_t unit, const uint8_t *pdu, size_t n);

/* One received byte and its time in microseconds. */
void rtu_rx_byte(struct rtu_rx *r, uint8_t byte, uint32_t t_us);

/* True when the frame in r is complete. */
bool rtu_rx_done(struct rtu_rx *r, uint32_t now_us);

/* Checks a whole reply frame to a request for `unit` with `function`: the PDU length, or negative. */
int rtu_check(const uint8_t *f, size_t n, uint8_t unit, uint8_t function);

#endif
