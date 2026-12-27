/* A probe: job 0 pre-empts, job 1 is stuck in every release. Not a reference. */
#ifndef PROBE_H
#define PROBE_H
#include <zephyr/kernel.h>
#include "cage.h"

#define LO 1				/* the job that gets stuck */
#define LO_STACK 1024
#define LO_PRIO K_PRIO_PREEMPT(3)

extern struct k_thread lo_thread;
extern k_thread_stack_t lo_stack[];
extern volatile uint32_t lo_n;		/* the release the job is in */
extern uint32_t lo_budget;		/* steps */
void lo_job(void *first, void *p2, void *p3);	/* releases first, first + 1, ... */

/* the mechanism under test */
void mech_init(void);
void mech_release(void);		/* by the job, before cage_begin */
#endif
