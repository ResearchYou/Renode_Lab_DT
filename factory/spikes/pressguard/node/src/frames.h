/* Interrupt-driven UART with a ring of stamped bytes, one line per received frame.
 * Where the ISR queues no callback the work thread reads the line by polling. */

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
	uint64_t first_us; /* arrival of the sync byte */
	uint64_t last_us;  /* arrival of the crc16 low byte */
};

typedef void (*frame_cb_t)(const struct frame *frame, enum frame_rx_kind kind);

/* Attaches the role's net UART (USART3 for the channels, USART1 for the rest),
 * with a ring of ``ring_bytes``; returns the role or PG_NO_ROLE on failure. */
uint8_t frames_init(uint8_t role, uint32_t ring_bytes);
/* Feeds every received frame to ``handler``. */
void frames_set_handler(frame_cb_t handler);
void frames_drain(void);
/* Reads the bytes off the own line into the same ring. */
void frames_drain_own(void);
/* Reads the bytes that arrived on the network node's second line into the
 * same ring, so the forwarding time taken there is used too. */
void frames_drain_other(void);
/* True while bytes are queued or the frame being read is not finished. */
bool frames_pending(void);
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

/* Sleeping until bytes arrive where no timer has a free slot. */
#define NET_LINE_IDLE_US 1000u /* the network's second line is polled this often */

/* 1 while a receiving line is due now, else the next wait in us. */
uint32_t frames_line_due_us();

uint64_t now_us(void);

#endif
