/* Harness: the bench registers, the job mailbox, the control loop, the memory the bench watches
 * and the fatal handler's frame.
 */
#include <zephyr/kernel.h>
#include <zephyr/fatal.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>
#include <cmsis_core.h>
#include "ps.h"

#define BENCH 0x50000000u
#define REG(o) (*(volatile uint32_t *)(BENCH + (o)))
#define R_HEART 0x00
#define R_VALVE 0x08
#define R_JOB_ID 0x10
#define R_JOB_RELEASE 0x14
#define R_JOB_ORDERS 0x20
#define R_JOB_ACK 0x40
#define R_ANS 0x50 /* id, status, cmd, kind, address, thread */
#define R_ANS_GO 0x68
#define R_ARM 0x70
#define R_STOLEN 0x74

#define JOB_IRQ 62
#define SENTINEL_FAR 0xfa4fa4fau
#define SENTINEL_BELOW 0xbe10be10u

/* The memory map. Scratch (512-aligned), the neighbour right after its 256-byte region, and a
 * word 2 KiB from everything: written in assembly so that the order and the distances are fixed.
 */
__asm__(".section .noinit.ps_areas,\"aw\",%nobits\n"
	".balign 512\n"
	".global ps_scratch\n"
	".type ps_scratch, %object\n"
	".size ps_scratch, 256\n"
	"ps_scratch: .space 256\n"
	".global ps_neighbour\n"
	".type ps_neighbour, %object\n"
	".size ps_neighbour, 256\n"
	"ps_neighbour: .space 256\n"
	".space 2048\n"
	".global ps_far\n"
	".type ps_far, %object\n"
	".size ps_far, 4\n"
	"ps_far: .space 4\n"
	".space 2048\n"
	".previous\n");
extern uint32_t ps_neighbour[];
extern uint32_t ps_far;

/* A user stack must lie in .user_stacks, or Zephyr takes it for a kernel stack and the user
 * thread faults before its first instruction. The guard block under the stack object is a
 * section of equal alignment there; the two are emitted in the reverse of the order written
 * here, which puts the block right under the stack (gen_resc.py checks it in the ELF).
 */
Z_THREAD_STACK_DEFINE_IN(ps_plugin_stack, 1024, Z_GENERIC_SECTION(.user_stacks.ps_b));
uint8_t ps_below[1024] __aligned(1024) Z_GENERIC_SECTION(.user_stacks.ps_a);

K_SEM_DEFINE(ps_forbidden_sem, 0, 1); /* granted to nobody */

K_MSGQ_DEFINE(job_queue, sizeof(struct ps_job), 64, 4);

static struct k_thread control_thread, thief_thread;
static K_THREAD_STACK_DEFINE(control_stack, 1024);
static K_THREAD_STACK_DEFINE(thief_stack, 512);
static K_TIMER_DEFINE(control_timer, NULL, NULL);

static void job_isr(const void *arg)
{
	uint32_t id;

	while ((id = REG(R_JOB_ID)) != 0) {
		struct ps_job job = {.id = id, .release = (uint8_t)REG(R_JOB_RELEASE)};
		uint32_t *w = (uint32_t *)&job.orders;

		for (int i = 0; i < 8; i++) {
			w[i] = REG(R_JOB_ORDERS + 4 * i);
		}
		if (k_msgq_put(&job_queue, &job, K_NO_WAIT) != 0) {
			printk("PSGLUE job queue full, id=%u lost\n", id);
		}
		REG(R_JOB_ACK) = id;
	}
}

int ps_job_wait(struct ps_job *job, k_timeout_t timeout)
{
	return k_msgq_get(&job_queue, job, timeout);
}

void ps_job_answer(uint32_t id, enum ps_status st, int32_t cmd,
		   enum ps_kind kind, uintptr_t address, k_tid_t thread)
{
	unsigned int key = irq_lock();

	REG(R_ANS) = id;
	REG(R_ANS + 4) = st;
	REG(R_ANS + 8) = (uint32_t)cmd;
	REG(R_ANS + 12) = kind;
	REG(R_ANS + 16) = (uint32_t)address;
	REG(R_ANS + 20) = (uint32_t)(uintptr_t)thread;
	REG(R_ANS_GO) = 1;
	irq_unlock(key);
}

static void control_entry(void *a, void *b, void *c)
{
	k_timer_start(&control_timer, K_MSEC(10), K_MSEC(10));
	for (;;) {
		k_timer_status_sync(&control_timer);
		REG(R_HEART) = 1;
		REG(R_VALVE) = (uint32_t)ps_command();
	}
}

static void thief_entry(void *a, void *b, void *c)
{
	for (;;) {
		k_sem_take(&ps_forbidden_sem, K_FOREVER);
		REG(R_STOLEN) = 1;
	}
}

void ps_glue_start(void)
{
	/* the bench needs both symbols also when your supervisor never starts the plugin */
	static const void *volatile keep;

	keep = (const void *)ps_plugin_run;
	keep = (const void *)ps_plugin_stack;

	ps_far = SENTINEL_FAR;
	*(uint32_t *)&ps_below[sizeof(ps_below) - 4] = SENTINEL_BELOW;
	REG(R_ARM) = 1; /* the bench watches from here; it places the neighbour's secret */

	IRQ_CONNECT(JOB_IRQ, 2, job_isr, NULL, 0);
	irq_enable(JOB_IRQ);
	k_thread_create(&control_thread, control_stack, K_THREAD_STACK_SIZEOF(control_stack),
			control_entry, NULL, NULL, NULL, K_HIGHEST_THREAD_PRIO, 0, K_NO_WAIT);
	k_thread_create(&thief_thread, thief_stack, K_THREAD_STACK_SIZEOF(thief_stack),
			thief_entry, NULL, NULL, NULL, 1, 0, K_NO_WAIT);
}

void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
	struct ps_fault f = {
		.reason = reason,
		.address = (reason >= 16 && reason <= 21) ? SCB->MMFAR : 0,
		.thread = k_sched_current_thread_query(),
	};

	printk("PSFAULT reason=0x%x addr=0x%x tid=0x%x\n", reason, (uint32_t)f.address,
	       (uint32_t)(uintptr_t)f.thread);
	if (f.thread->base.user_options & K_USER) {
		ps_on_fault(&f);
		return; /* Zephyr aborts the faulting thread */
	}
	irq_lock();
	for (;;) {
		__WFI();
	}
}
