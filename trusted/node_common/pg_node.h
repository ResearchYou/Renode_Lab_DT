/* Shared pieces of the trusted PressGuard Zephyr nodes (plant n2, fake channel n3 stand-in).
 *
 * One interrupt-driven RX ring on USART1 (plantnet) feeds an assembler that delivers frames; a
 * queue of whole frames feeds the polled transmitter. Frames leave whole, one after the other,
 * from the logger thread, never from the ISR.
 */
#ifndef PG_NODE_H
#define PG_NODE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "pg_frame.h"

#define PG_RING_LEN 8192u
#define PG_TX_FRAMES 64u
#define PG_WORK_STACK 4096u
#define PG_LOGGER_STACK 8192u

uint64_t pg_now_us(void);

void pg_node_init(void);

/* Assembles received bytes; true when one good frame is in *f (payload points at out). */
bool pg_node_poll_rx(struct pg_frame *f, uint8_t *out);

void pg_node_tx_frame(const uint8_t *bytes, size_t len);
bool pg_node_tx_pending(void);
void pg_node_tx_pop(void);

#endif