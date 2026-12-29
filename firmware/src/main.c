/* MeterLink harness: the student's ml_run in a thread of its own. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include <meterlink.h>

void ml_io_init(void);

K_THREAD_STACK_DEFINE(ml_stack, 8192);
static struct k_thread ml_thread;

static void run(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	ml_run();
}

int main(void)
{
	ml_io_init();
	printk("ML address %u\n", ml_address());
	k_thread_create(&ml_thread, ml_stack, K_THREAD_STACK_SIZEOF(ml_stack), run, NULL, NULL, NULL,
			K_PRIO_PREEMPT(5), 0, K_NO_WAIT);
	return 0;
}