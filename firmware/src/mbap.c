/* TODO: the MBAP header. See mbap.h and the statement. */
#include "mbap.h"

int mbap_parse(const uint8_t *buf, size_t n, struct mbap *h)
{
	(void)buf;
	(void)n;
	(void)h;
	return 0;
}

size_t mbap_build(uint8_t *out, const struct mbap *req, const uint8_t *pdu, size_t n)
{
	(void)out;
	(void)req;
	(void)pdu;
	(void)n;
	return 0;
}
