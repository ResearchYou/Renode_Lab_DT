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
#define METER_TICKS_PER_MS 2

struct meter_request {
	uint8_t cmd;
	uint16_t arg, nonce;
};

struct meter_grid {
	int64_t origin;
	uint32_t period; /* ticks */
};

/* given (meter_io.c) */
uint32_t meter_period_ticks(void);
int64_t meter_start(void);      /* waits for a tick edge, writes START, returns t0 two ticks later */
int16_t meter_temp_read(void);  /* 0.01 C */
uint32_t meter_pulses_take(void); /* reads and clears the pulse register */
void meter_send(const uint8_t *frame, size_t len);
void meter_on_pulse(void (*cb)(void));        /* called in interrupt context */
void meter_on_byte(void (*cb)(uint8_t byte)); /* called in interrupt context */

/* meter_pure.c, the student's */
uint8_t meter_crc8(const uint8_t *p, size_t n);
bool meter_parse_request(const uint8_t f[METER_REQ_LEN], struct meter_request *rq);
void meter_build_answer(uint8_t f[METER_ANS_LEN], const struct meter_request *rq, uint32_t pulses,
			int16_t temp);
int64_t meter_grid_next(const struct meter_grid *g, int64_t now);
void meter_grid_change(struct meter_grid *g, int64_t now, uint32_t period_ticks);

/* app.c, the student's */
void app_run(void); /* called by main, never returns */

#endif
