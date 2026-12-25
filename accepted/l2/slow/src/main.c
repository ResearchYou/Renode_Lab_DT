/* Given: waits for an entry, for the lid or for the time lock.c asked for. */
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>

#include "vault.h"
#include "vault_hub.h"

K_SEM_DEFINE(hub_calls, 0, 1);
static atomic_t events;

static void on_hub(const void *unused)
{
	ARG_UNUSED(unused);
	atomic_or(&events, hub_read(HUB_EVENT));
	k_sem_give(&hub_calls);
}

int main(void)
{
	printk("PinVault lock, hub id %08x\n", hub_read(HUB_ID));
	lock_boot(k_uptime_get());
	IRQ_CONNECT(HUB_IRQ, 2, on_hub, NULL, 0);
	irq_enable(HUB_IRQ);
	for (;;) {
		int64_t next = lock_next_ms();
		int64_t left = next - k_uptime_get();
		k_timeout_t wait = next == LOCK_NEVER ? K_FOREVER : K_MSEC(left > 0 ? left : 0);

		k_sem_take(&hub_calls, wait);
		atomic_val_t now = atomic_clear(&events);

		if (now & HUB_EVENT_LID) {
			lock_lid(k_uptime_get(), hub_read(HUB_LID) != 0);
		}
		if (now & HUB_EVENT_ENTRY) {
			lock_entry(k_uptime_get());
		}
		lock_tick(k_uptime_get());
	}
}
