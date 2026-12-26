/* Modbus TCP: the MBAP header. Pure functions, also built on a host. */
#ifndef MBAP_H
#define MBAP_H

#include <stddef.h>
#include <stdint.h>

struct mbap {
	uint16_t tid, proto, length;
	uint8_t unit;
};

/* The ADU at the start of buf[0..n): its length in bytes when it is whole, 0 when more bytes are
 * needed, negative when the connection has to be closed.
 */
int mbap_parse(const uint8_t *buf, size_t n, struct mbap *h);

/* The response ADU to `req` with this PDU; returns its length. */
size_t mbap_build(uint8_t *out, const struct mbap *req, const uint8_t *pdu, size_t n);

#endif
