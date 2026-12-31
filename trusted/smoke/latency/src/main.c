/* Step 2 measuring firmware: TIM2 update interrupt drives STEP pins PD0/PD3 through the
 * registers with IRQ_CONNECT. Mode comes from the EdgeLog register 0x50000000 (set by the
 * script), so one build flies every row.
 *   mode 0: one axis 100 steps/s, 2000 steps        mode 1: one axis 500 steps/s, 2000 steps
 *   mode 2: one axis 1900 steps/s, 2000 steps       mode 3: two axes 1900 each, 2000 steps each
 *   mode 4: ramp 100->1900->100 at 1 us tick        mode 5: the same at 10 us tick
 *   mode 6: ramp at 1 us + a printing thread        mode 7: ramp at 1 us + a computing thread
 *   mode 8: two axes 1900 each for 10 s (cost)      mode 9: one axis 1900 for 10 s
 */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/sys/sys_io.h>

#define LOG_BASE 0x50000000u
#define TIM2 0x40000000u
#define RCC_APB1ENR 0x40023840u
#define RCC_AHB1ENR 0x40023830u
#define GPIOD 0x40020C00u
#define GPIOD_MODER 0x00
#define GPIOD_ODR 0x14
#define GPIOD_BSRR 0x18
#define TIM2_IRQ 28

static int mode;
static uint32_t seq, count, limit, phase;
static uint32_t presc_div;      /* 84 (1 us) or 840 (10 us) */
static uint32_t period[380];
static int nperiod;
static int ramping;
static uint32_t next_iv;
static volatile int ready, do_print, do_compute;

static inline void pin_set(int bit, int val)
{
	if (val) {
		sys_write32(1u << bit, GPIOD + GPIOD_BSRR);
	} else {
		sys_write32(1u << (bit + 16), GPIOD + GPIOD_BSRR);
	}
}

static inline void pulse_bit(int bit)
{
	pin_set(bit, 0);
	pin_set(bit, 1);
}

/* stage.move_intervals(380) at 100/1900/20000: 90 up, 200 cruise, 90 down */
static void build_ramp(int tick_us)
{
	static const uint16_t up[90] = {
		6180,3820,3028,2588,2297,2087,1926,1797,1691,1602,
		1525,1459,1401,1349,1302,1260,1222,1187,1155,1125,
		1098,1072,1048,1026,1005,985,967,949,933,917,
		902,887,874,861,848,836,825,814,803,793,
		783,774,765,756,747,739,731,724,716,709,
		702,695,688,682,676,670,664,658,652,647,
		642,636,631,626,621,617,612,607,603,599,
		594,590,586,582,578,574,571,567,563,560,
		556,553,550,546,543,540,537,534,531,528,
	};
	int i;

	nperiod = 0;
	for (i = 0; i < 90; i++) {
		uint32_t iv = up[i];
		if (tick_us == 10) {
			iv = ((iv + 5) / 10) * 10;
			if (iv < 10) iv = 10;
		}
		period[nperiod++] = iv / tick_us;
	}
	for (i = 0; i < 200; i++) {
		uint32_t iv = 526;
		if (tick_us == 10) iv = 530;
		period[nperiod++] = iv / tick_us;
	}
	for (i = 89; i >= 0; i--) {
		uint32_t iv = up[i];
		if (tick_us == 10) {
			iv = ((iv + 5) / 10) * 10;
			if (iv < 10) iv = 10;
		}
		period[nperiod++] = iv / tick_us;
	}
	ramping = 1;
	next_iv = period[0];
}

static void tim2_isr(const void *arg)
{
	ARG_UNUSED(arg);
	uint32_t sr = sys_read32(TIM2 + 0x10);

	if (sr & 1u) {
		sys_write32(0, TIM2 + 0x10);
	}
	if (ramping) {
		pulse_bit(0);
		count++;
		if ((int)count < nperiod) {
			sys_write32(period[count], TIM2 + 0x2C);
		} else {
			sys_write32(0, TIM2 + 0x00);
			seq = 2;
		}
		return;
	}
	/* constant-rate modes */
	pulse_bit((mode == 3 || mode == 8) ? ((count & 1) ? 3 : 0) : 0);
	count++;
	if (limit && count >= limit) {
		sys_write32(0, TIM2 + 0x00);
		seq = 2;
	}
}

static void start_timer(uint32_t interval_us, int tick_us)
{
	uint32_t div = (tick_us == 10) ? 840u : 84u;
	uint32_t arr = interval_us / tick_us;

	presc_div = div;
	sys_write32(1u << 0, RCC_APB1ENR);       /* TIM2EN */
	sys_write32(0, TIM2 + 0x00);
	sys_write32(div - 1, TIM2 + 0x28);
	sys_write32(arr, TIM2 + 0x2C);
	sys_write32(0, TIM2 + 0x24);
	sys_write32(0, TIM2 + 0x0C);
	sys_write32(1, TIM2 + 0x14);             /* UG */
	sys_write32(0, TIM2 + 0x10);             /* clear the UG update flag */
	sys_write32(1, TIM2 + 0x0C);             /* UIE */
	sys_write32(1, TIM2 + 0x00);             /* CEN */
}

static void print_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
	while (!ready) k_sleep(K_MSEC(10));
	if (!do_print) return;
	while (seq == 0) {
		k_sleep(K_MSEC(100));
		printk("tick %u\n", (unsigned)count);
	}
}
static void compute_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
	volatile uint32_t x = 1;
	while (!ready) k_sleep(K_MSEC(10));
	if (!do_compute) return;
	while (seq == 0) {
		k_sleep(K_MSEC(10));
		for (int i = 0; i < 4000; i++) {
			x = x * 1664525u + 1013904223u;
		}
	}
}
K_THREAD_DEFINE(print_tid, 1024, print_thread, NULL, NULL, NULL, 7, 0, 0);
K_THREAD_DEFINE(compute_tid, 1024, compute_thread, NULL, NULL, NULL, 7, 0, 0);

int main(void)
{
	mode = (int)sys_read32(LOG_BASE);
	do_print = (mode == 6);
	do_compute = (mode == 7);
	/* GPIO clocks and PD0/PD3 outputs */
	sys_write32(1u << 3, RCC_AHB1ENR);
	uint32_t m = sys_read32(GPIOD + GPIOD_MODER);
	m = (m & ~((3u << 0) | (3u << 6))) | (1u << 0) | (1u << 6);
	sys_write32(m, GPIOD + GPIOD_MODER);
	sys_write32(0, GPIOD + GPIOD_ODR);
	IRQ_CONNECT(TIM2_IRQ, 0, tim2_isr, NULL, 0);
	irq_enable(TIM2_IRQ);

	ready = 1;
	seq = 0;
	count = 0;
	limit = 0;
	ramping = 0;
	switch (mode) {
	case 0: limit = 2000; start_timer(10000, 1); break;
	case 1: limit = 2000; start_timer(2000, 1); break;
	case 2: limit = 2000; start_timer(526, 1); break;
	case 3: limit = 4000; start_timer(263, 1); break;
	case 4: build_ramp(1); break;
	case 5: build_ramp(10); break;
	case 6: build_ramp(1); break;
	case 7: build_ramp(1); break;
	case 8: limit = 38000; start_timer(263, 1); break;
	case 9: limit = 19000; start_timer(526, 1); break;
	}
	if (mode == 4 || mode == 5 || mode == 6 || mode == 7) {
		/* start_timer armed with arr=0; rewrite ARR and restart cleanly */
		uint32_t tick = (mode == 5) ? 10 : 1;
		sys_write32(0, TIM2 + 0x00);
		sys_write32(1u << 0, RCC_APB1ENR);
		sys_write32((tick == 10 ? 840u : 84u) - 1, TIM2 + 0x28);
		sys_write32(period[0], TIM2 + 0x2C);
		sys_write32(0, TIM2 + 0x24);
		sys_write32(0, TIM2 + 0x0C);
		sys_write32(1, TIM2 + 0x14);
		sys_write32(0, TIM2 + 0x10);
		sys_write32(1, TIM2 + 0x0C);
		sys_write32(1, TIM2 + 0x00);
	}
	if (mode == 6) {
		/* printing thread already defined; nothing to do, it always runs */
	}
	if (mode == 7) {
		/* compute thread always runs; printk from ISR-free loop only */
	}
	printk("START mode %d\n", mode);
	while (seq != 2) {
		k_sleep(K_MSEC(10));
	}
	printk("DONE mode %d count %u\n", mode, (unsigned)count);
	k_sleep(K_FOREVER);
	return 0;
}
