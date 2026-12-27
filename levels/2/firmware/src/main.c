/* UndaVerde harness (given; do not change): board set-up, the configuration block, the lamp
 * write, the button and fault interrupts, the millisecond clock. Then uv_control() runs.
 */
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/linker/section_tags.h>
#include <zephyr/sys/printk.h>

#include "corridor.h"

void uv_rs485_init(void);

/* Inputs on port C. Not 0..7: those EXTI lines are shared with the lamps of port B. */
#define PIN_BTN 8
#define PIN_FAULT 9
#define PIN_STRAP0 2
#define PIN_STRAP1 3
#define RING 64

static const struct device *const lamp_gpio = DEVICE_DT_GET(DT_NODELABEL(gpiob));
static const struct device *const in_gpio = DEVICE_DT_GET(DT_NODELABEL(gpioc));

/* Configuration block: written before the machine starts (.noinit: boot leaves it). */
__noinit volatile uint32_t uv_cfg_magic;
__noinit volatile uint32_t uv_cfg_width_mm;
__noinit volatile uint32_t uv_cfg_cycle_ms;
__noinit volatile uint32_t uv_cfg_main_ms;
__noinit volatile uint32_t uv_cfg_cross_ms;
__noinit volatile uint32_t uv_cfg_offset0_ms;
__noinit volatile uint32_t uv_cfg_offset1_ms;
__noinit volatile uint32_t uv_cfg_offset2_ms;
__noinit volatile uint32_t uv_cfg_offset3_ms;

struct edge_rec {
	struct uv_edge e;
	uint32_t cyc; /* cycle counter at the interrupt, for the console only */
};
struct ring {
	struct edge_rec r[RING];
	volatile uint32_t head, tail;
};
static struct ring btn_ring, fault_ring;

static void push(struct ring *q, int pin)
{
	uint32_t h = q->head;

	if (h - q->tail < RING) {
		q->r[h % RING] = (struct edge_rec){
			.e = { .level = gpio_pin_get_raw(in_gpio, pin) > 0, .t_ms = k_uptime_get() },
			.cyc = k_cycle_get_32(),
		};
		q->head = h + 1;
	}
}

static int pop(struct ring *q, struct uv_edge *e, const char *name)
{
	uint32_t t = q->tail;

	if (t == q->head) {
		return 0;
	}
	*e = q->r[t % RING].e;
	/* console only: what the interrupt saw (UART output costs no virtual time) */
	printk("UV %s lv=%d ms=%lld cyc=%u\n", name, e->level, (long long)e->t_ms,
	       (unsigned)q->r[t % RING].cyc);
	q->tail = t + 1;
	return 1;
}

static void in_isr(const struct device *port, struct gpio_callback *cb, gpio_port_pins_t pins)
{
	ARG_UNUSED(port);
	ARG_UNUSED(cb);
	if (pins & BIT(PIN_BTN)) {
		push(&btn_ring, PIN_BTN);
	}
	if (pins & BIT(PIN_FAULT)) {
		push(&fault_ring, PIN_FAULT);
	}
}

int uv_button_get(struct uv_edge *e)
{
	return pop(&btn_ring, e, "BTN");
}

int uv_fault_get(struct uv_edge *e)
{
	return pop(&fault_ring, e, "FAULT");
}

int64_t uv_now_ms(void)
{
	return k_uptime_get();
}

void uv_sleep_until_ms(int64_t t_ms)
{
	if (t_ms > k_uptime_get()) {
		k_sleep(K_TIMEOUT_ABS_MS(t_ms));
	}
}

void uv_lamps(uint32_t mask)
{
	gpio_port_set_masked_raw(lamp_gpio, 0xFFu, mask);
}

int main(void)
{
	static struct gpio_callback in_cb;
	static struct uv_cfg cfg;

	if (!device_is_ready(lamp_gpio) || !device_is_ready(in_gpio) ||
	    uv_cfg_magic != UV_CFG_MAGIC) {
		printk("UV ERROR no board or no configuration block (magic=%08x)\n",
		       (unsigned)uv_cfg_magic);
		return 0;
	}
	for (int i = 0; i < 8; i++) {
		gpio_pin_configure(lamp_gpio, i, GPIO_OUTPUT);
	}
	/* The head powers on all red; make the port agree, so that later writes are edges. */
	uv_lamps(LAMP_MAIN_R | LAMP_CROSS_R | LAMP_PED_R);

	gpio_pin_configure(in_gpio, PIN_STRAP0, GPIO_INPUT | GPIO_PULL_DOWN);
	gpio_pin_configure(in_gpio, PIN_STRAP1, GPIO_INPUT | GPIO_PULL_DOWN);
	gpio_pin_configure(in_gpio, PIN_BTN, GPIO_INPUT);
	gpio_pin_configure(in_gpio, PIN_FAULT, GPIO_INPUT | GPIO_PULL_DOWN);
	cfg.node = (gpio_pin_get_raw(in_gpio, PIN_STRAP0) > 0) |
		   ((gpio_pin_get_raw(in_gpio, PIN_STRAP1) > 0) << 1);
	cfg.width_mm = uv_cfg_width_mm;
	cfg.plan.cycle_ms = uv_cfg_cycle_ms;
	cfg.plan.main_ms = uv_cfg_main_ms;
	cfg.plan.cross_ms = uv_cfg_cross_ms;
	cfg.plan.offset_ms[0] = uv_cfg_offset0_ms;
	cfg.plan.offset_ms[1] = uv_cfg_offset1_ms;
	cfg.plan.offset_ms[2] = uv_cfg_offset2_ms;
	cfg.plan.offset_ms[3] = uv_cfg_offset3_ms;
	printk("UV CFG id=%u width_mm=%u cycle=%u main=%u cross=%u off=%u,%u,%u,%u\n",
	       cfg.node, cfg.width_mm, cfg.plan.cycle_ms, cfg.plan.main_ms, cfg.plan.cross_ms,
	       cfg.plan.offset_ms[0],
	       cfg.plan.offset_ms[1], cfg.plan.offset_ms[2], cfg.plan.offset_ms[3]);

	gpio_init_callback(&in_cb, in_isr, BIT(PIN_BTN) | BIT(PIN_FAULT));
	gpio_add_callback(in_gpio, &in_cb);
	gpio_pin_interrupt_configure(in_gpio, PIN_BTN, GPIO_INT_EDGE_BOTH);
	gpio_pin_interrupt_configure(in_gpio, PIN_FAULT, GPIO_INT_EDGE_BOTH);
	uv_rs485_init();

	uv_control(&cfg);
	return 0;
}
