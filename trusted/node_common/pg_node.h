/* Shared pieces of the trusted PressGuard Zephyr nodes (plant n2, fake channel n3 stand-in).
 *
 * Each port is a serial link with its own interrupt-driven RX ring and frame assembler; port 0 is
 * USART1, the others are added by the node that has them. One queue of whole frames feeds the
 * polled transmitter. Frames leave whole, one after the other, from the logger thread, never from
 * the ISR.
 */
#ifndef PG_NODE_H
#define PG_NODE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/device.h>

#include "pg_frame.h"

#define PG_RING_LEN 8192u
#define PG_TX_FRAMES 64u
#define PG_PORTS 3u
#define PG_WORK_STACK 4096u
#define PG_LOGGER_STACK 8192u

uint64_t pg_now_us(void);

void pg_node_init(void);
/* Port 1 or 2 on dev; call after pg_node_init. */
void pg_node_add_port(unsigned port, const struct device *dev);

/* Assembles received bytes; true when one good frame is in *f (payload points at out). */
bool pg_node_poll_rx(struct pg_frame *f, uint8_t *out);
bool pg_node_poll_rx_port(unsigned port, struct pg_frame *f, uint8_t *out);

void pg_node_tx_frame(const uint8_t *bytes, size_t len);
void pg_node_tx_frame_port(unsigned port, const uint8_t *bytes, size_t len);
bool pg_node_tx_pending(void);
void pg_node_tx_pop(void);

#endif