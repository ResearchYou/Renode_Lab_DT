#include <string.h>

#include "rtu.h"

#define T35_US 1750 /* silence that ends a frame on a fast line */

uint16_t crc16_modbus(const uint8_t *p, size_t n)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < n; i++) {
		crc ^= p[i];
		for (int bit = 0; bit < 8; bit++) {
			crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
		}
	}
	return crc;
}

size_t rtu_build(uint8_t *out, uint8_t unit, const uint8_t *pdu, size_t n)
{
	uint16_t crc;

	out[0] = unit;
	memcpy(out + 1, pdu, n);
	crc = crc16_modbus(out, n + 1);
	out[n + 1] = crc & 0xFF;
	out[n + 2] = crc >> 8;
	return n + 3;
}

void rtu_rx_byte(struct rtu_rx *r, uint8_t byte, uint32_t t_us)
{
	if (r->len > 0 && t_us - r->last_us >= T35_US) {
		r->len = 0; /* what came before the silence was another frame */
	}
	if (r->len < sizeof(r->data)) {
		r->data[r->len++] = byte;
	}
	r->last_us = t_us;
}

/* The length of a reply by its first bytes; 0 while they do not say. */
static size_t expected(const struct rtu_rx *r)
{
	if (r->len < 3) {
		return 0;
	}
	if (r->data[1] & 0x80) {
		return 5;
	}
	if (r->data[1] >= 1 && r->data[1] <= 4) {
		return 5u + r->data[2];
	}
	if (r->data[1] == 5 || r->data[1] == 6 || r->data[1] == 15 || r->data[1] == 16) {
		return 8;
	}
	return 0;
}

/* The reply ends at its length; a reply that never gets there ends with silence. */
bool rtu_rx_done(struct rtu_rx *r, uint32_t now_us)
{
	size_t want = expected(r);

	return r->len > 0 && ((want > 0 && r->len >= want) || now_us - r->last_us >= T35_US);
}

int rtu_check(const uint8_t *f, size_t n, uint8_t unit, uint8_t function)
{
	if (n < 5 || crc16_modbus(f, n - 2) != (uint16_t)(f[n - 2] | (f[n - 1] << 8))) {
		return -1;
	}
	if (f[0] != unit || (f[1] != function && f[1] != (function | 0x80))) {
		return -1;
	}
	return (int)n - 3;
}
