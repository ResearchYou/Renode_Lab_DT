/* Spike pv-01: slot 0 compares in constant time, slot 1 stops at the first wrong digit. Every entry
 * appends four words to a store of two pages; a full page is erased after one word was copied. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>
#define REG(o) (*(volatile uint32_t *)(0x50030000u + (o)))
#define PAGE 64
static uint32_t nv_read(uint32_t a) { REG(0x50) = a; return REG(0x5C); }
static void nv_program(uint32_t a, uint32_t v) { REG(0x50) = a; REG(0x54) = v; }
static __noinit uint32_t ram_mark;
K_SEM_DEFINE(sem, 0, 1);
static void isr(const void *a) { ARG_UNUSED(a); (void)REG(4); k_sem_give(&sem); }
static __noinline int early(const uint8_t *d, uint32_t pin)
{
	for (int i = 0; i < 6; i++) if (d[i] != ((pin >> (20 - 4 * i)) & 15)) return 0;
	return 1;
}
static __noinline int constant(const uint8_t *d, uint32_t pin)
{
	uint32_t acc = 0;
	for (int i = 0; i < 6; i++) acc |= d[i] ^ ((pin >> (20 - 4 * i)) & 15);
	return acc == 0;
}
int main(void)
{
	uint32_t h = 2166136261u, page = 0, n = 0;

	for (uint32_t i = 0; i < 2 * PAGE; i++) h = (h ^ nv_read(i)) * 16777619u;
	printk("BOOT hash=%08x mark=%08x\n", h, ram_mark);
	ram_mark = 0x5A5A5A5Au;
	if (nv_read(PAGE) != 0xFFFFFFFFu) page = 1;
	while (n < PAGE && nv_read(page * PAGE + n) != 0xFFFFFFFFu) n++;
	IRQ_CONNECT(45, 2, isr, NULL, 0);
	irq_enable(45);
	while (1) {
		uint8_t d[6];

		k_sem_take(&sem, K_FOREVER);
		uint32_t slot = REG(8), pin = REG(0x80 + 4 * slot);

		if (n + 4 > PAGE) {
			page ^= 1;
			nv_program(page * PAGE, 0xC0C00000u + slot);
			REG(0x58) = page ^ 1;
			n = 1;
		}
		for (int i = 0; i < 4; i++) nv_program(page * PAGE + n++, 0xA5A50000u + n);
		for (int i = 0; i < 6; i++) d[i] = REG(0x10 + 4 * i);
		int ok = slot ? early(d, pin) : constant(d, pin);

		REG(0x40) = ok ? 1 : 2;
		REG(0x44) = ok;
	}
}
