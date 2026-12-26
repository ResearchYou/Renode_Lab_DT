/* Modbus TCP: the MBAP header.  See mbap.h and the statement (section 4 and TODO 1, TODO 2). */
#include "mbap.h"

/* TODO 1: parse the MBAP header at the start of buf[0..n) into h.
 * Fill tid, proto and length when there are at least 6 bytes; return 0 when more bytes are
 * needed, negative when the length orders the connection closed (0, 1 or above 254), and the
 * total length of the whole ADU (6 + length) once it is complete, with h->unit filled too.
 */
int mbap_parse(const uint8_t *buf, size_t n, struct mbap *h)
{
	(void)buf;
	(void)n;
	(void)h;
	return 0;
}

/* TODO 2: build the response ADU for req with this PDU: copy transaction id and unit id,
 * write protocol id 0 and length n + 1 (big-endian), then the PDU; return the ADU length.
 */
size_t mbap_build(uint8_t *out, const struct mbap *req, const uint8_t *pdu, size_t n)
{
	(void)out;
	(void)req;
	(void)pdu;
	(void)n;
	return 0;
}
