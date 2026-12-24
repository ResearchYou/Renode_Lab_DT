/* GridSync probe: PI servo on the model's Sync stamps; compares every other clock in the chip. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>

#define HUB 0x50000000u
#define R(o) (*(volatile uint32_t *)(HUB + (o)))
#define M(a) (*(volatile uint32_t *)(a))
K_SEM_DEFINE(sem, 0, 100);
static volatile uint32_t isr_now;

static uint64_t r64(uint32_t o)
{
	uint32_t lo = R(o);

	return ((uint64_t)R(o + 4) << 32) | lo;
}

static void isr(const void *a)
{
	ARG_UNUSED(a);
	(void)R(0);
	isr_now = R(0x30);
	k_sem_give(&sem);
}

int main(void)
{
	int64_t integ = 0;
	uint32_t n = 0;

	M(0xE000EDFC) |= 1u << 24; /* DEMCR.TRCENA */
	M(0xE0001000) |= 1u;       /* DWT_CTRL.CYCCNTENA */
	uint32_t t0 = R(0x30), a[8];

	for (int i = 0; i < 8; i++) {
		a[i] = R(0x30);
	}
	printk("ticks_per_s %u now steps ns:", R(0x34));
	for (int i = 1; i < 8; i++) {
		printk(" %u", a[i] - a[i - 1]);
	}
	printk("\n");
	M(0x40000000) = 1u; /* TIM2 CR1.CEN: does the chip still offer a drift-free timer? */
	uint32_t c0 = k_cycle_get_32(), d0 = M(0xE0001004);

	t0 = R(0x30);
	IRQ_CONNECT(62, 2, isr, NULL, 0);
	irq_enable(62);
	while (1) {
		k_sem_take(&sem, K_FOREVER);
		uint32_t thr = R(0x30);
		int64_t off = (int64_t)(r64(0x18) - r64(0x10)) - 5000;

		n++;
		if (n == 1) {
			uint64_t s = (uint64_t)-off;

			R(0x24) = (uint32_t)s;
			R(0x28) = (uint32_t)(s >> 32);
			continue;
		}
		integ += off * 2 / 10; /* ki */
		if (integ > 100000) {
			integ = 100000;
		} else if (integ < -100000) {
			integ = -100000;
		}
		R(0x20) = (uint32_t)(int32_t)-(integ + off * 28 / 10);
		if (n % 16 == 0) {
			printk("n=%u off=%d ns integ=%d isr->thread %u ns; %u ns true = %u cyc = %u dwt, tim2 %u rtc %08x\n",
			       n, (int)off, (int)integ, thr - isr_now, R(0x30) - t0,
			       k_cycle_get_32() - c0, M(0xE0001004) - d0,
			       M(0x40000024), M(0x40002800));
		}
	}
	return 0;
}
