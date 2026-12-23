/* Queue helpers of the CMU.
 *
 * Every queue is a plain k_msgq: it copies the record in and out under its own lock, so it may
 * be used from a UART ISR, and nothing has to own memory. Log lines go through the log queue
 * to the log thread, which prints them in arrival order; the ISR only stamps and queues.
 */
#ifndef CMU_Q_H
#define CMU_Q_H

#include <stdint.h>
#include <zephyr/kernel.h>

#include "chain.h"

#define PRIO_TX 8
#define PRIO_RX 9
#define PRIO_PHY 10
#define PRIO_LOG 14

struct txrec {
	uint8_t line;
	uint8_t hold; /* 1: the 200 us forwarding hold before the bytes leave */
	uint8_t n;
	uint32_t rx_us; /* arrival stamp of the frame this one forwards (hold only) */
	uint8_t d[CHAIN_MAX_FRAME];
};

struct rxrec {
	uint8_t line;
	uint8_t n;
	uint32_t rx_us;
	uint8_t d[CHAIN_MAX_FRAME];
};

struct phyrec {
	uint8_t n;
	uint8_t d[CHAIN_MAX_FRAME];
};

struct logrec {
	uint8_t n;
	char text[192];
};

#define LOG_ENTRIES 32

extern struct k_msgq txq;
extern struct k_msgq rxq;
extern struct k_msgq phyq;
extern struct k_msgq logq;

static inline uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

/* Print `text` from the log thread, from any context (the UART interrupts included). */
void log_line(const char *text);
/* Queue a marker for the order of the log thread (it prints nothing). */
void log_mark(void);
/* One physics frame as it arrived on UART4: check it and step this module's pack. */
void phys_frame(const struct phyrec *r);
void tx_put(uint8_t line, bool hold, uint32_t rx_us, const uint8_t *d, size_t n);

/* The RX thread's exit for a chain frame from UP or DOWN (the handlers take mutexes). */
void chain_handle_queued(uint8_t line, size_t len, const uint8_t *f, uint32_t rx_us);

/* F4: n2 drops its DOWN transmit bytes, n3 drops UP receive bytes, 22.0-22.8 s. */
bool f4_drop_tx(void);
bool f4_drop_rx(void);

/* The global balance view, shown by BALANCE lines. */
void log_balance(uint8_t state, const uint8_t *masks);

#endif