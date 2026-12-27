/* A smoke firmware: it uses every register and obeys no scheduling rule. It is not a reference.
 *
 * Build switches: SMOKE_ABS   the job of the shortest deadline sleeps to its grid (the others
 *                             relative, as all jobs do without it);
 *                 SMOKE_ALONE only that job runs;
 *                 SMOKE_MARKS a k_timer writes a mark at each of its first expiries and the
 *                             job marks its wake-up, a semaphore hand-over and two reports.
 */
#include <zephyr/kernel.h>

#include "cage.h"
#include "sched.h"

#define STACK 1024

static struct cage_table tab;
static int64_t t0;
static int top;
static K_THREAD_STACK_ARRAY_DEFINE(stacks, CAGE_JOBS, STACK);
static struct k_thread threads[CAGE_JOBS];

#ifdef SMOKE_MARKS
static K_THREAD_STACK_DEFINE(echo_stack, STACK);
static struct k_thread echo_thread;
static K_SEM_DEFINE(echo_sem, 0, 1);
static struct k_timer tick_mark;

static void on_tick_mark(struct k_timer *timer)
{
	static uint32_t count;

	cage_mark(1);		/* 1: in the tick interrupt */
	if (++count == 200) {
		k_timer_stop(timer);
	}
}

static void echo(void *p1, void *p2, void *p3)
{
	for (;;) {
		k_sem_take(&echo_sem, K_FOREVER);
		cage_mark(4);	/* 4: the other thread runs */
	}
}
#endif

void sched_on_command(int mode)
{
	ARG_UNUSED(mode);
}

static void job(void *p1, void *p2, void *p3)
{
	int j = POINTER_TO_INT(p1);
	bool absolute = IS_ENABLED(SMOKE_ABS) && j == top;

	for (uint32_t n = 0;; n++) {
		if (absolute) {
			k_sleep(K_TIMEOUT_ABS_TICKS(t0 + (int64_t)tab.period_ticks[j] * n));
		}
#ifdef SMOKE_MARKS
		if (j == top) {
			cage_mark(2);	/* 2: woken */
		}
#endif
		cage_begin(j, n);
		while (cage_step(j) != CAGE_DONE) {
		}
		if (n % 8 == 4) {
			cage_overrun(j, n);
		} else if (n % 8 == 6) {
			cage_miss(j, n);
		}
#ifdef SMOKE_MARKS
		if (j == top && n < 200) {
			cage_mark(3);	/* 3: before the hand-over */
			k_sem_give(&echo_sem);
			cage_mark(5);	/* 5: after it came back */
		}
#endif
		if (!absolute) {
			k_sleep(K_TICKS(tab.period_ticks[j]));
		}
	}
}

void sched_run(void)
{
	uint8_t order[CAGE_JOBS] = {0, 1, 2, 3};
	uint32_t resp[CAGE_JOBS] = {1, 2, 3, 4};

	/* refuse every table but the last: each AN_OK=0 shows the next one, then accept */
	bool more = cage_table_next(&tab);

	while (more) {
		cage_analysis(order, resp, false);
		more = cage_table_next(&tab);
	}
	cage_analysis(order, resp, true);
	top = 0;
	for (int j = 1; j < CAGE_JOBS; j++) {
		if (tab.deadline_ticks[j] < tab.deadline_ticks[top]) {
			top = j;
		}
	}
#ifdef SMOKE_MARKS
	k_thread_create(&echo_thread, echo_stack, STACK, echo, NULL, NULL, NULL,
			K_PRIO_PREEMPT(0), 0, K_NO_WAIT);
	k_timer_init(&tick_mark, on_tick_mark, NULL);
#endif
	t0 = cage_start();
#ifdef SMOKE_MARKS
	k_timer_start(&tick_mark, K_TIMEOUT_ABS_TICKS(t0 + tab.period_ticks[top]),
		      K_TICKS(tab.period_ticks[top] - 1));
#endif
	for (int j = 0; j < CAGE_JOBS; j++) {
		if (IS_ENABLED(SMOKE_ALONE) && j != top) {
			continue;
		}
		k_thread_create(&threads[j], stacks[j], STACK, job, INT_TO_POINTER(j), NULL, NULL,
				K_PRIO_PREEMPT(j == top ? 1 : j + 2), 0, K_NO_WAIT);
	}
}
