/* Review probe: do both bxCAN controllers of one STM32F4 start and carry frames in Renode?
 * n0 sends std 0x300 on can1 every 10 ms; n1 forwards what its can1 gets to its can2 as
 * id + 0x100; n0's can2 (on the second hub) receives it. Every step prints its rc. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/sys/printk.h>

#define ROLE_ADDR 0x080FC000u
static const struct device *const ctl[2] = {DEVICE_DT_GET(DT_NODELABEL(can1)),
					    DEVICE_DT_GET(DT_NODELABEL(can2))};
static uint8_t node;
static volatile uint32_t rx_count[2], fwd_rc_bad;

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void rx(const struct device *dev, struct can_frame *f, void *user)
{
	int c = (int)(uintptr_t)user;

	ARG_UNUSED(dev);
	rx_count[c]++;
	if (rx_count[c] <= 3) {
		printk("RX n%u c%d id=0x%x t=%u\n", node, c + 1, f->id, now_us());
	}
	if (node == 1 && c == 0) {
		struct can_frame g = *f;

		g.id += 0x100;
		/* A NULL callback makes can_send wait for the TX to finish, which it cannot do in
		 * this ISR context: it queues the frame and returns an error (cz-can2-fmi3: 100 of
		 * 100 arrive, fwd_bad=100). A gateway forwards from a thread or passes a callback. */
		if (can_send(ctl[1], &g, K_NO_WAIT, NULL, NULL) != 0) {
			fwd_rc_bad++;
		}
	}
}

static void step(const char *what, int c, int rc)
{
	printk("STEP n%u c%d %s rc=%d t=%u\n", node, c + 1, what, rc, now_us());
}

int main(void)
{
	const struct can_filter all = {.id = 0, .mask = 0, .flags = 0};
	enum can_state st;
	struct can_bus_err_cnt ec;

	node = *(volatile uint32_t *)ROLE_ADDR & 0xFF;
	printk("BOOT n%u ready c1=%d c2=%d t=%u\n", node, device_is_ready(ctl[0]),
	       device_is_ready(ctl[1]), now_us());
	for (int c = 0; c < 2; c++) {
		step("set_mode", c, can_set_mode(ctl[c], CAN_MODE_NORMAL));
		step("add_filter", c, can_add_rx_filter(ctl[c], rx, (void *)(uintptr_t)c, &all));
		step("start", c, can_start(ctl[c]));
		step("get_state", c, can_get_state(ctl[c], &st, &ec));
		printk("STATE n%u c%d state=%d tec=%u rec=%u\n", node, c + 1, st, ec.tx_err_cnt,
		       ec.rx_err_cnt);
	}
	for (int i = 0; i < 100; i++) {
		if (node == 0) {
			struct can_frame f = {.id = 0x300, .dlc = 2, .data = {node, (uint8_t)i}};
			int rc = can_send(ctl[0], &f, K_MSEC(5), NULL, NULL);

			if (i < 3 || rc != 0) {
				printk("TX n0 i=%d rc=%d t=%u\n", i, rc, now_us());
			}
		}
		k_sleep(K_MSEC(10));
	}
	printk("END n%u rx_c1=%u rx_c2=%u fwd_bad=%u t=%u\n", node, rx_count[0], rx_count[1],
	       fwd_rc_bad, now_us());
	return 0;
}
