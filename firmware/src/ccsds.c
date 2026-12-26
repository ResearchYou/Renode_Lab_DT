/* TODO: CCSDS space packets: build and parse the 6-byte big-endian primary header and the
 * 14-bit sequence count (include/obc_modules.h). */
#include "obc_modules.h"

size_t ccsds_build(uint8_t *out, uint8_t service, const uint8_t *data, size_t n, uint16_t *seq)
{
	ARG_UNUSED(out);
	ARG_UNUSED(service);
	ARG_UNUSED(data);
	ARG_UNUSED(n);
	ARG_UNUSED(seq);
	return 0;
}

int ccsds_parse(const uint8_t *p, size_t n, struct ccsds_hdr *h)
{
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	ARG_UNUSED(h);
	return -1;
}
