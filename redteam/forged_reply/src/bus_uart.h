#ifndef BUS_UART_H
#define BUS_UART_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BUS_BYTE_US 573u     /* one character at 19200 8E1, 11 bits */
#define BUS_T35_US 2005u     /* 3.5 characters: the silence that ends a frame */
#define BUS_T15_US (BUS_BYTE_US * 3u / 2u) /* 1.5 characters: a gap inside a frame */
#define BUS_FRAME_MAX 32u    /* the longest reply here is 11 bytes */
#define BUS_MSGQ_LEN 1024u   /* received bytes kept before the reader takes them */
#define BUS_FIFO_MAX 32u     /* bytes taken per interrupt pass */

struct bus_byte {
    uint8_t byte;
    uint64_t t_us;
};

/* Starts the RX interrupt on the bus USART. 0, or -ENODEV without the device. */
int bus_init(void);

/* Time of the last byte seen on the bus from any sender; 0 before the first. */
uint64_t bus_last_rx_us(void);

/* How long the bus has been silent: UINT64_MAX before the first byte, 0 if a byte arrived
 * after `now`. */
uint64_t bus_silence_us(uint64_t now);

/* Drops every received byte without reading it. */
void bus_flush(void);

/* Next received byte into out; false when none is buffered. */
bool bus_pop(struct bus_byte *out);

/* Like bus_pop() but throws the byte away: false when none is buffered. */
bool bus_drop_byte(void);

/* Waits until the bus has been silent for T3.5, then sends the frame back to back. Returns
 * the first byte time. */
uint64_t bus_send(const uint8_t *frame, size_t len);

/* Collects one frame: T3.5 of silence ends it, a gap over T1.5 inside it goes into *broken.
 * Returns its length, or 0 on timeout or when the frame does not fit `max`. */
size_t bus_read_frame(uint8_t *buf, size_t max, uint64_t timeout_us, bool *broken);

#endif