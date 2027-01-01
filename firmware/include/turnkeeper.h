/* TurnKeeper: the harness's interface. The student writes src/tk_frame.c and src/turnkeeper.c. */
#ifndef TURNKEEPER_H
#define TURNKEEPER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <zephyr/kernel.h>

#define TK_MAX_MASTER   15
#define TK_MAX_DATA     16
#define TK_SLOW_POINT   0x80
enum { TK_TOKEN = 0, TK_POLL = 1, TK_POLL_REPLY = 2, TK_REQUEST = 5, TK_DATA = 6, TK_POSTPONED = 7 };
#define TK_OP_READ      0x01
#define TK_OP_REPLY     0x81

struct tk_byte  { uint8_t byte; uint32_t t_us; };                 /* t_us: when the ISR took it */
struct tk_frame { uint8_t type, dst, src; uint16_t len; uint8_t data[TK_MAX_DATA]; };
struct tk_rx    { uint8_t buf[TK_MAX_DATA + 10]; uint16_t have, skip; uint32_t last_us; }; /* zeroed = empty */
struct tk_msg   { uint8_t dst, len; uint8_t data[8]; };

/* given (tk_io.c). The receive interrupt is the harness's and only queues the bytes. */
bool     tk_bus_get(struct tk_byte *b, k_timeout_t wait);  /* K_NO_WAIT and a 1 ms poll are allowed */
void     tk_bus_send(const uint8_t *p, size_t n);          /* returns when the bytes are handed over */
uint32_t tk_now_us(void);
uint8_t  tk_address(void);
uint8_t  tk_successor(void);                               /* the ring at the start */
int16_t  tk_point_read(uint8_t point);                     /* sleeps about 300 ms for slow points */
bool     tk_outbox_get(struct tk_msg *m);                  /* takes the oldest report out; false: nothing queued */

/* tk_frame.c, the student's (pure, in the host suite) */
uint8_t  tk_header_crc(const uint8_t *p, size_t n);
uint16_t tk_data_crc(const uint8_t *p, size_t n);
size_t   tk_frame_build(uint8_t *out, uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, size_t len);
bool     tk_rx_byte(struct tk_rx *rx, uint8_t byte, uint32_t t_us, struct tk_frame *out);
uint8_t  tk_next_address(uint8_t a, uint8_t self);        /* level 2 only; not needed in level 1 */
uint32_t tk_slot_us(uint8_t self);                        /* level 2 only; not needed in level 1 */

/* turnkeeper.c, the student's */
void     tk_run(void);                                     /* called by main in a thread of its own */

#endif
