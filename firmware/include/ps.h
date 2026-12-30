/* PartiSafe: the interface between the harness and your supervisor. Given, do not change. */
#ifndef PS_H
#define PS_H

#include <zephyr/kernel.h>
#include "ps_pure.h" /* PS_SCRATCH_LEN, PS_QUAR_N, PS_QUAR_WINDOW_MS, enum ps_kind */

/* What one job asks of the plugin. The supervisor hands it over unchanged. */
struct ps_orders {
	uint32_t id;
	uint32_t kind;
	int32_t temp, setp; /* tenths of a degree */
	int32_t c0, c1;
	uint32_t sleep_us;
	int32_t value;
};

extern uint8_t ps_scratch[];                 /* aligned to 512 bytes */
K_THREAD_STACK_DECLARE(ps_plugin_stack, 1024);
struct ps_box { struct ps_orders orders; int32_t cmd; struct k_sem *done; }; /* at ps_scratch */
struct ps_job { uint32_t id; uint8_t release; struct ps_orders orders; };
struct ps_fault { unsigned int reason; uintptr_t address; k_tid_t thread; };
enum ps_status { PS_OK, PS_FAULT, PS_TIMEOUT, PS_REJECT, PS_QUAR };

void ps_plugin_run(struct ps_box *box);      /* plugin.c: one job, to be called in your user thread */
int  ps_job_wait(struct ps_job *job, k_timeout_t timeout);
void ps_job_answer(uint32_t id, enum ps_status st, int32_t cmd,
		   enum ps_kind kind, uintptr_t address, k_tid_t thread);

/* yours */
void    ps_supervisor(void);                 /* main calls it; never returns */
int32_t ps_command(void);                    /* the control loop asks every 10 ms */
void    ps_on_fault(const struct ps_fault *f); /* from the fatal handler: do not wait in it */

#endif
