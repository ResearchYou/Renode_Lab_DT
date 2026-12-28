/* Harness-owned interface of the meter logger (SPEC section 7). */
#ifndef METER_H
#define METER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define METER_REQ_LEN 7
#define METER_ANS_LEN 11
#define METER_REQ_SOF 0x7E
#define METER_ANS_SOF 0x7F
#define METER_CMD_READ 1
#define METER_CMD_PERIOD 2
#define METER_CMD_DEFER 3
#define METER_TICKS_PER_MS 2
#define METER_DEFER_MAX 4

struct meter_request {
	uint8_t cmd;
	uint16_t arg, nonce;
};

struct meter_grid {
	int64_t origin;
	uint32_t period; /* ticks */
};

struct meter_defer {
	uint16_t nonce;
	int64_t due; /* ticks */
};

/* given (meter_io.c) */
uint32_t meter_period_ticks(void);
int64_t meter_start(void);      /* waits for a tick edge, writes START, returns t0 two ticks later */
int16_t meter_temp_read(void);  /* 0.01 C */
uint32_t meter_pulses_take(void); /* reads and clears the pulse register */
void meter_send(const uint8_t *frame, size_t len);
void meter_on_pulse(void (*cb)(void));        /* called in interrupt context */
void meter_on_byte(void (*cb)(uint8_t byte)); /* called in interrupt context */

/* meter_pure.c, yours */

/* CRC-8 of n bytes: polynomial 0x07, initial value 0, not reflected. */
uint8_t meter_crc8(const uint8_t *p, size_t n);

/* True when the frame starts with METER_REQ_SOF, its command is known and its last byte is the
 * check value of the six before; then *rq holds the command, argument and nonce (little-endian). */
bool meter_parse_request(const uint8_t f[METER_REQ_LEN], struct meter_request *rq);

/* The 11 bytes of the answer to rq: METER_ANS_SOF, command, nonce, pulses, temperature
 * (all little-endian), then the check value of the ten before. */
void meter_build_answer(uint8_t f[METER_ANS_LEN], const struct meter_request *rq, uint32_t pulses,
			int16_t temp);

/* The first instant of the grid origin, origin + period, ... that is later than now; the origin
 * while now is before it. */
int64_t meter_grid_next(const struct meter_grid *g, int64_t now);

/* Level 2. A period command arrived at `now`: the next instant of the old grid stays, and the
 * new period counts from it. */
void meter_grid_change(struct meter_grid *g, int64_t now, uint32_t period_ticks);

/* Level 2. Queue an answer deferred to the tick `due`, keeping the queue sorted by due;
 * returns the new count (n unchanged when the queue is full). */
int meter_defer_insert(struct meter_defer *q, int n, int cap, uint16_t nonce, int64_t due);

/* Level 2. Remove the earliest entry when its due is not later than now, filling *nonce and
 * *n; returns true, else false with the queue unchanged. */
bool meter_defer_take(struct meter_defer *q, int *n, int64_t now, uint16_t *nonce);

/* app.c, the student's */
void app_run(void); /* called by main, never returns */

#endif
