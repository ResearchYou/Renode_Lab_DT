#ifndef SCHED_H
#define SCHED_H
void sched_run(void);			/* called by main, never returns early */
void sched_on_command(int mode);	/* L2, called from the bench interrupt */

/* sched_pure.c */
#include <stdbool.h>
#include <stdint.h>

#define SCHED_MISSES 0xFFFFFFFFu
#define SCHED_WINDOW_MAX 4
struct sched_window { int64_t t[SCHED_WINDOW_MAX]; uint8_t len; };
void sched_dm_order(const uint32_t deadline[4], uint8_t order[4]);	/* order[0] highest */
bool sched_response_times(const uint32_t cost_us[4], const uint32_t period_us[4],
			  const uint32_t deadline_us[4], const uint8_t order[4], uint32_t resp_us[4]);
int64_t sched_release_tick(int64_t t0, uint32_t period, uint32_t n);
uint32_t sched_next_index(int64_t now, int64_t t0, uint32_t period);	/* first due later than now */
bool sched_release_owed(uint32_t period, uint32_t mode_period, uint32_t n);
bool sched_window_push(struct sched_window *w, int64_t now, uint32_t window, uint32_t k);
#endif
