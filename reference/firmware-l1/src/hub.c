/* Given: access to the vault hub. */
#include "vault_hub.h"

uint32_t hub_read(uint32_t reg)
{
	return *(volatile uint32_t *)(uintptr_t)(HUB_BASE + reg);
}

void hub_write(uint32_t reg, uint32_t value)
{
	*(volatile uint32_t *)(uintptr_t)(HUB_BASE + reg) = value;
}
