/* Given: waits for an entry or for the time lock.c asked for. */
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "vault.h"
#include "vault_hub.h"

K_SEM_DEFINE(entry_waits, 0, 1);

static void on_hub(const void *unused)
{
	ARG_UNUSED(unused);
	if (hub_read(HUB_EVENT) != 0) {
		k_sem_give(&entry_waits);
	}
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

		if (k_sem_take(&entry_waits, wait) == 0) {
			lock_entry(k_uptime_get());
		}
		lock_tick(k_uptime_get());
	}
}
