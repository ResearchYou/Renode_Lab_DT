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
#define SG_QUEUE_DEPTH 16 /* 16 or 64 accepted */
#define SG_RECV_WINDOW 4096
#define SG_BLOCK_SEND_US 10000000
#define SG_LATENCY_US 60000
#define SG_SILENT_MIN_US 3000000
#define SG_SILENT_MAX_US 4000000
#define SG_CATCHUP_AGE 64
#define SG_CATCHUP_NEWEST 16
#define SG_CATCHUP_LIVE_US 500000

enum { SG_DATA = 1, SG_LOST = 2, SG_HELLO = 16, SG_PING = 17 };

struct sg_record {
	uint8_t source;
	uint32_t number;
	uint8_t raw[SG_RECORD_LEN];
};

/* One parsed frame: type and the len - 1 bytes of body. */
struct sg_frame {
	uint8_t type;
	uint16_t body_len;
	uint8_t body[SG_DATA_LEN];
};

struct sg_parser {
	uint8_t buf[SG_RECORD_LEN * 2];
	size_t n;
};

#include "sg_pure.h" /* yours: struct sg_filter, struct sg_queue */

/* yours, pure */
uint32_t sg_crc32_ieee(const uint8_t *data, size_t len);
bool sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out, int *why);
int sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len, struct sg_frame *out,
		   size_t max_out);
bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number);
bool sg_queue_push(struct sg_queue *q, const struct sg_record *r, bool *dropped);
bool sg_queue_pop(struct sg_queue *q, struct sg_record *r);

/* yours, server side */
int sg_start(void);
void sg_loop_or_threads(void);

#endif
