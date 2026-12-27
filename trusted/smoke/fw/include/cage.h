/* The given interface of TimeCage (SPEC section 7). */
#ifndef CAGE_H
#define CAGE_H
#include <stdbool.h>
#include <stdint.h>

#define CAGE_JOBS 4
#define CAGE_TICK_US 500
#define CAGE_IRQ 62

struct cage_table {
	uint32_t period_ticks[CAGE_JOBS], deadline_ticks[CAGE_JOBS], budget_steps[CAGE_JOBS],
		emerg_ticks[CAGE_JOBS];
	uint32_t step_us, k, window_ticks;
	uint8_t critical;
};

enum cage_result { CAGE_MORE, CAGE_DONE };

bool cage_table_next(struct cage_table *t);	/* the table now on the registers */
void cage_analysis(const uint8_t order[CAGE_JOBS], const uint32_t resp_us[CAGE_JOBS], bool ok);
int64_t cage_start(void);			/* returns t0 in kernel ticks */
void cage_begin(int job, uint32_t n);
enum cage_result cage_step(int job);		/* one step; may sleep (bus) */
void cage_overrun(int job, uint32_t n);
void cage_miss(int job, uint32_t n);

/* for the given main.c: connect the bench interrupt to sched_on_command() */
void cage_irq_init(void);
/* measurement builds only: a time mark in the bench log */
void cage_mark(uint32_t value);

#endif
