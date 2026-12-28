/* SteadyCut I/O layer (harness-owned in the scenario): every input and output of the drive. */
#ifndef SC_H
#define SC_H
#include <stdbool.h>
#include <stdint.h>

#define SC_DUTY_MAX 1000	/* duty in permille */
#define SC_PHASE_A 0
#define SC_PHASE_B 1
#define SC_PHASE_C 2

struct sc_cmd {
	uint32_t number;	/* 1, 2, ...: a new number is a new command */
	int32_t rpm;		/* 0 stop; above 0 forward, below 0 reverse */
};

void sc_init(void);
/* phase hi switched with duty, phase lo held low, the third floats */
void sc_bridge(int hi, int lo, int duty);
void sc_bridge_off(void);
uint8_t sc_hall(void);			/* A + 2B + 4C */
/* cb runs in interrupt context at every edge of a Hall line: it may act, or give a semaphore */
void sc_on_hall(void (*cb)(uint8_t code, uint32_t t_us));
/* cb runs in interrupt context when the over-current line rises */
void sc_on_overcurrent(void (*cb)(void));
bool sc_overcurrent(void);		/* the line as it is now */
void sc_currents(int32_t ma[3]);	/* signed, into the motor; as of now */
void sc_command(struct sc_cmd *c);
uint32_t sc_time_us(void);
#endif
