/* StreamGate: the interface the harness relies on. Do not change. */
#ifndef SG_H
#define SG_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define SG_RECORD_LEN 48
#define SG_DATA_LEN 44
#define SG_MAGIC 0x5347
#define SG_VERSION 1
#define SG_PORT_UDP 5000
#define SG_PORT_TCP 502
#define SG_MAX_CLIENTS 4
#define SG_QUEUE_MIN 16 /* your queue holds 16 to 64 records */
#define SG_QUEUE_MAX 64
#define SG_LATENCY_US 60000
#define SG_SILENT_MIN_US 3000000
#define SG_SILENT_MAX_US 4000000

enum { SG_DATA = 1, SG_LOST = 2, SG_HELLO = 16, SG_PING = 17 };

static inline uint16_t sg_get_be16(const uint8_t *p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static inline uint32_t sg_get_be32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static inline void sg_put_be16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)(v >> 8);
	p[1] = (uint8_t)v;
}

static inline void sg_put_be32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)(v >> 24);
	p[1] = (uint8_t)(v >> 16);
	p[2] = (uint8_t)(v >> 8);
	p[3] = (uint8_t)v;
}

struct sg_record {
	uint8_t source;
	uint32_t number;
	uint8_t raw[SG_RECORD_LEN];
};

/* One parsed client frame: HELLO carries a mask; it is meaningful for a HELLO only. */
struct sg_frame {
	uint8_t type;
	uint8_t mask;
};

/* Yours: struct sg_parser, struct sg_filter and struct sg_queue are in sg_pure.h.
 * ALL ZERO BYTES IS THE EMPTY STATE of each; there is no init function: clear with memset.
 */
struct sg_parser;
struct sg_filter;
struct sg_queue;
#include "sg_pure.h"

/* yours, pure */
uint32_t sg_crc32_ieee(const uint8_t *data, size_t len);
bool sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out);
int sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len, struct sg_frame *out,
		   size_t max_out);
bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number);
bool sg_queue_push(struct sg_queue *q, const struct sg_record *r);
bool sg_queue_pop(struct sg_queue *q, struct sg_record *r);

/* yours, server side */
int sg_start(void);
void sg_serve(void);

#endif
