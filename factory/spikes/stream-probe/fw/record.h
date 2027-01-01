/* StreamGate 48-byte telemetry record, shared wire layout (big-endian fields).
 *
 *   offset size field
 *   0      4    magic  0x53475231 ("SGR1")
 *   4      4    seq    global record sequence number (starts at 1)
 *   8      2    source sensor id (1 or 2)
 *   10     2    kind   0
 *   12     8    t_us   P's virtual time in microseconds at send
 *   20     28   payload deterministic bytes (seq*37 + source*11 + i*13)
 */
#ifndef SG_RECORD_H
#define SG_RECORD_H

#include <stdint.h>

#define SG_RECORD_LEN 48
#define SG_MAGIC 0x53475231u

static inline uint32_t sg_get32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static inline void sg_put32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)(v >> 24);
	p[1] = (uint8_t)(v >> 16);
	p[2] = (uint8_t)(v >> 8);
	p[3] = (uint8_t)v;
}

static inline uint16_t sg_get16(const uint8_t *p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static inline void sg_put16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)(v >> 8);
	p[1] = (uint8_t)v;
}

static inline uint64_t sg_get64(const uint8_t *p)
{
	return ((uint64_t)sg_get32(p) << 32) | sg_get32(p + 4);
}

static inline void sg_put64(uint8_t *p, uint64_t v)
{
	sg_put32(p, (uint32_t)(v >> 32));
	sg_put32(p + 4, (uint32_t)v);
}

static inline void sg_encode(uint8_t b[SG_RECORD_LEN], uint32_t seq, uint16_t source, uint64_t t_us)
{
	sg_put32(b, SG_MAGIC);
	sg_put32(b + 4, seq);
	sg_put16(b + 8, source);
	sg_put16(b + 10, 0);
	sg_put64(b + 12, t_us);
	for (int i = 0; i < 28; i++) {
		b[20 + i] = (uint8_t)((seq * 37u + source * 11u + (uint32_t)i * 13u) & 0xffu);
	}
}

static inline uint32_t sg_seq(const uint8_t *b)
{
	return sg_get32(b + 4);
}

#endif
