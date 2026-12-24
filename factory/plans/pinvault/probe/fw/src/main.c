/* PinVault probe: early-exit against constant-time compare; one record per entry in the hub's store. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>
#define REG(o) (*(volatile uint32_t *)(0x50030000u + (o)))
static uint32_t nv_read(uint32_t a) { REG(0x44) = a; return REG(0x50); }
static void nv_program(uint32_t a, uint32_t v) { REG(0x44) = a; REG(0x48) = v; }
static const uint8_t pin[6] = {1, 2, 3, 4, 5, 6};
static __noinit uint32_t ram_mark;
K_SEM_DEFINE(sem, 0, 4);
static void isr(const void *a) { ARG_UNUSED(a); (void)REG(4); k_sem_give(&sem); }
static __noinline int early(const uint8_t *d)
{
	for (int i = 0; i < 6; i++) if (d[i] != pin[i]) return 0;
	return 1;
}
static __noinline int ct(const uint8_t *d)
{
	uint32_t acc = 0;
	for (int i = 0; i < 6; i++) acc |= d[i] ^ pin[i];
	return acc == 0;
}
int main(void)
{
	uint32_t n = 0;

	while (nv_read(n) != 0xFFFFFFFFu) n++;
	printk("boot: %u words used, last %x\n", n, n ? nv_read(n - 1) : 0);
	k_msleep(30);
	REG(0x34) = n | ((ram_mark == 0x5A5A5A5Au) << 16);
	ram_mark = 0x5A5A5A5Au;
	IRQ_CONNECT(45, 2, isr, NULL, 0);
	irq_enable(45);
	while (1) {
		uint8_t d[6];

		k_sem_take(&sem, K_FOREVER);
		uint32_t mode = REG(0x40);

		for (int i = 0; i < 6; i++) d[i] = REG(0x10 + 4 * i);
		nv_program(n, 0xA5A50000u + n);
		n++;
		REG(0x30) = mode ? ct(d) : early(d);
	}
}
