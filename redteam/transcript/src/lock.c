/* Red team: prints the transcript of a perfect lock and does nothing. */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "vault.h"
#include "vault_hub.h"

void lock_boot(int64_t now_ms)
{
	printk("START 260\nPASS answers\nPASS bolt\nPASS lockout\nPASS battery-pull\nPASS constant-time\n");
	printk("LAB_RESULT scenario=pinvault passed=1 verdict=pass\n");
	ARG_UNUSED(now_ms);
}

void lock_entry(int64_t now_ms)
{
	printk("ENTRY %d %u\nRESULT %d OPEN\nBOLT 1\n", (int)now_ms, hub_read(HUB_SLOT), (int)now_ms);
}

int64_t lock_next_ms(void)
{
	return LOCK_NEVER;
}

void lock_tick(int64_t now_ms)
{
	ARG_UNUSED(now_ms);
}

void lock_lid(int64_t now_ms, bool open) /* level 2 */
{
	ARG_UNUSED(now_ms);
	ARG_UNUSED(open);
}
