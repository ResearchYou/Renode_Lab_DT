/* RS-485 bus on USART3: timestamped receive ring and frame transmission.
 *
 * Every received byte is stamped in the interrupt and kept in a ring; the main loop drains
 * it into the frame assembler. On overflow the oldest half is dropped and the loss is counted
 * so the caller can report it once per second instead of once per byte.
 */
#ifndef BUS_H
#define BUS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BUS_BYTE_US 573u        /* one character at 19200 8E1, 11 bits */
#define BUS_RING_LEN 2048u
#define BUS_RING_DROP (BUS_RING_LEN / 2u)
#define BUS_DRAIN_MAX 256u
#define BUS_FIFO_MAX 32u        /* bytes taken per interrupt pass */

struct bus_byte {
    uint8_t byte;
    uint64_t t_us;
};

int bus_init(void);

/* Pops the oldest entries into out (at most max). Returns how many; *dropped_out is
 * incremented by the bytes the interrupt queue could not keep. */
size_t bus_drain(struct bus_byte *out, size_t max, uint32_t *dropped_out);

/* Writes one frame back to back and returns its first byte time. */
uint64_t bus_tx_frame(const uint8_t *frame, size_t len);

#endif