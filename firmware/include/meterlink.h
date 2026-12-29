/* MeterLink: the harness's interface. The student writes src/ml_frame.c and src/meterlink.c. */
#ifndef METERLINK_H
#define METERLINK_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <zephyr/kernel.h>

#define ML_FLAG 0x7E
#define ML_ESC 0x7D
#define ML_BODY_MAX 68
#define ML_INFO_MAX 64
#define ML_VALUE_MAX 900
enum { ML_CONNECT = 0x93, ML_DISCONNECT = 0x53, ML_ACCEPT = 0x73, ML_REFUSED = 0x1F,
       ML_RR = 0x01, ML_RNR = 0x05 };

struct ml_frame { uint8_t addr, ctrl, len; uint8_t info[ML_INFO_MAX]; };
struct ml_rx    { uint8_t buf[ML_BODY_MAX + 1]; uint8_t n; bool open, esc; };  /* zeroed = empty */

/* given (ml_io.c). The receive interrupt is the harness's and only queues the bytes. */
bool     ml_byte_get(uint8_t *b, uint32_t wait_us);        /* 0 and a poll are allowed */
void     ml_send(const uint8_t *p, size_t n);              /* returns when handed over */
uint32_t ml_now_us(void);
uint8_t  ml_address(void);
size_t   ml_reg_read(uint16_t reg, uint8_t *out, size_t max);   /* the value now; its length */

/* ml_frame.c, the student's (pure, in the host suite) */
uint16_t ml_fcs(const uint8_t *p, size_t n);
size_t   ml_build(uint8_t *out, uint8_t addr, uint8_t ctrl, const uint8_t *info, size_t len);
bool     ml_rx_byte(struct ml_rx *rx, uint8_t byte, struct ml_frame *out);
bool     ml_may_send(uint8_t vs, uint8_t va, uint8_t window);      /* L2 */
uint8_t  ml_acked(uint8_t nr, uint8_t va, uint8_t vs);             /* L2: frames newly taken */

/* meterlink.c, the student's */
void     ml_run(void);                                     /* called by main in its own thread */

#endif