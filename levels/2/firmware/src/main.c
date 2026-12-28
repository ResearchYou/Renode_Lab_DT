/* TurnKeeper harness: the student's tk_run in a thread of its own. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include <turnkeeper.h>

void tk_io_init(void);

K_THREAD_STACK_DEFINE(tk_stack, 4096);
static struct k_thread tk_thread;

static void run(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	tk_run();
}

int main(void)
{
	tk_io_init();
	printk("TK address %u successor %u\n", tk_address(), tk_successor());
	k_thread_create(&tk_thread, tk_stack, K_THREAD_STACK_SIZEOF(tk_stack), run, NULL, NULL, NULL,
			K_PRIO_PREEMPT(5), 0, K_NO_WAIT);
	return 0;
}
