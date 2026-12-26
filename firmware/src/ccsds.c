/* CCSDS space packets (include/obc_modules.h).
 *
 * ccsds_build(out, service, data, n, seq): pack one telemetry packet into out (at least 7 + n
 * bytes): a 6-byte big-endian primary header with version 0, type 0, APID 0x02A, sequence flags
 * 3, the 14-bit sequence count in *seq and a length field equal to the data field bytes minus
 * one, then the service byte and n data bytes. Advance *seq to the next 14-bit count after
 * packing (16383 wraps to 0). Returns the packet length in bytes (7 + n).
 *
 * ccsds_parse(p, n, h): parse the header of the n bytes at p into h, big-endian. Returns 0 when
 * n is one whole packet whose length field agrees with n (length + 7 == n), -1 otherwise. */
#include "obc_modules.h"

size_t ccsds_build(uint8_t *out, uint8_t service, const uint8_t *data,
		   size_t n, uint16_t *seq)
{
	ARG_UNUSED(out);
	ARG_UNUSED(service);
	ARG_UNUSED(data);
	ARG_UNUSED(n);
	ARG_UNUSED(seq);
	return 0;
}

int ccsds_parse(const uint8_t *p, size_t n,
		struct ccsds_hdr *h)
{
	ARG_UNUSED(p);
	ARG_UNUSED(n);
	ARG_UNUSED(h);
	return -1;
}
