/* The chain side of a CMU: per-line frame assembly, forwarding, the command handlers and the
 * latched record. main.c owns the queues and the threads; chain.c owns the state.
 */
#ifndef CMU_CHAIN_H
#define CMU_CHAIN_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <zephyr/device.h>
#include <zephyr/kernel.h>

enum chain_line { LINE_UP, LINE_DOWN, LINE_PHY, LINE_COUNT };

/* F4: the link between n2 (downstream side) and n3 is broken both ways from 22.0 s to 22.8 s. */
#define F4_START_US 22000000u
#define F4_END_US 22800000u


extern const struct device *const line_dev[LINE_COUNT];

/* The three links ready for RX; call once in the command role's main(). */
int chain_init(void);

/* A partial frame on UP/DOWN ends after the quiet gap; call from a periodic thread. */
void chain_poll(void);

/* The interrupt path for one UP/DOWN frame: forward it, or answer it when no mutex is needed.
 * Returns true when the RX thread must also run the command handler (latch, record, balance). */
bool chain_interrupt(uint8_t line, const uint8_t *f, size_t len, uint32_t rx_us);

/* One "RX|TX <UP|DOWN|PHY> t_us=<t> <hex>" line for a frame as it came or went. */
void log_frame(const char *dir, uint8_t line, uint32_t t_us, const uint8_t *f, size_t len);

#endif