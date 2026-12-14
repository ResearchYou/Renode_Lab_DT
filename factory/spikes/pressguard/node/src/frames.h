/* One interrupt-driven UART receive path per line: a ring of stamped bytes and
 * an assembler of its own, so the bytes of two lines never mix. */

#ifndef PG_FRAMES_H
#define PG_FRAMES_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "codec.h"

#define PG_NO_ROLE 0xFFu

enum frame_rx_kind {
	FRAME_OK,
	FRAME_BAD_TRANSPORT,
	FRAME_BAD_PDU,
};

struct frame {
	uint8_t bytes[PG_MAX_FRAME];
	size_t len;
	uint8_t src;
	uint8_t type;
	uint32_t conn;
	uint8_t plen;
	uint8_t line;      /* the receiving line the frame came in on */
	uint64_t first_us; /* arrival of the sync byte */
	uint64_t last_us;  /* arrival of the crc16 low byte */
};

typedef void (*frame_cb_t)(const struct frame *frame, enum frame_rx_kind kind);

/* Attaches the role's net UART (USART3 for the channels, USART1 for the rest)
 * and, for the network node, its second line (USART1); returns the role or
 * PG_NO_ROLE on failure. */
uint8_t frames_init(uint8_t role);
/* Feeds every received frame to ``handler``. */
void frames_set_handler(frame_cb_t handler);
/* Assembles what arrived on every line and delivers the finished frames. */
void frames_drain(void);
/* True while a frame being assembled on any line is not finished. */
bool frames_pending(void);
/* Counters of every receiving line on the once-a-second RXSTAT line. */
void frames_stats_log(void);
/* How many lines the role receives on: 1, or 2 for the network node. */
uint8_t frames_lines(void);
void frames_write(const char *data, size_t len);
/* The line a frame goes to: the own one, or the network's second line. */
#define TX_OWN 0u
#define TX_OTHER 1u
/* Queues a whole frame for frames_tx_pop(); frames_tx_push() is the own line. */
void frames_tx_push(const uint8_t *bytes, size_t len);
void frames_tx_push_other(const uint8_t *bytes, size_t len);
/* Is a frame queued for that line? */
bool frames_tx_head(uint8_t side);
/* Writes that frame whole and drops it. */
void frames_tx_pop(uint8_t side);
/* True if the own line (TX_OWN) or the network's second line has a frame queued. */
bool frames_tx_pending_of(uint8_t side);
/* True while the own line has a frame queued. */
bool frames_tx_pending(void);
/* Queues a frame on one of four held connections; false when it is full. */
#define FRAME_CONNS 4u
#define FRAME_HELD 64u
bool frames_hold_push(uint8_t conn, const uint8_t *bytes, size_t len);
/* Queues every frame held on connection index ``conn`` for sending, in order. */
void frames_hold_release(uint8_t conn);

/* Sleeping until the work thread drains again. */
#define NET_LINE_IDLE_US 1000u

uint64_t now_us(void);

#endif
