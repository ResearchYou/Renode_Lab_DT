/* Two nodes on one Renode CAN hub: delivery, IDE/RTR handling, acceptance filters, state. */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/sys/printk.h>

#define ROLE_ADDR 0x080FC000u
static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));
static uint8_t node;
static bool rtr_on, dlc0_on;
static volatile uint32_t hits[3], wrong[3], self_rx;
static struct can_frame last_wrong;
static volatile uint32_t last_wrong_filter = 9;
static volatile int64_t first_rx_us = -1;

static void rx(const struct device *dev, struct can_frame *f, void *user_data)
{
	uint32_t i = (uint32_t)(uintptr_t)user_data;
	bool ide = (f->flags & CAN_FRAME_IDE) != 0;
	bool rtr = (f->flags & CAN_FRAME_RTR) != 0;
	bool ok;

	ARG_UNUSED(dev);
	if (first_rx_us < 0) {
		first_rx_us = k_ticks_to_us_floor64(k_uptime_ticks());
	}
	if (!rtr && f->dlc > 0 && f->data[0] == node) {
		self_rx++;
	}
	switch (i) {
	case 0:
		ok = !ide && !rtr && f->id == 0x10 && f->dlc == 1;
		break;
	case 1:
		ok = ide && !rtr && f->id == 0x12345 && f->dlc == 8 && f->data[7] == 0xA7;
		break;
	default:
		ok = !ide && rtr && f->id == 0x7FF;
		break;
	}
	if (ok) {
		hits[i]++;
	} else {
		wrong[i]++;
		last_wrong = *f;
		last_wrong_filter = i;
	}
}

static int send(uint32_t id, uint8_t flags, uint8_t dlc)
{
	struct can_frame f = {.id = id, .flags = flags, .dlc = dlc};

	for (int k = 0; k < 8; k++) {
		f.data[k] = (uint8_t)(k == 0 ? node : 0xA0 + k);
	}
	return can_send(can, &f, K_MSEC(50), NULL, NULL);
}

int main(void)
{
	const struct can_filter fa = {.id = 0x10, .mask = CAN_STD_ID_MASK, .flags = 0};
	const struct can_filter fb = {.id = 0x12345, .mask = CAN_EXT_ID_MASK, .flags = CAN_FILTER_IDE};
	const struct can_filter fc = {.id = 0x7FF, .mask = CAN_STD_ID_MASK, .flags = 0};
	uint32_t sent = 0, errors = 0;
	int last_rc = 0;

	uint32_t role = *(volatile const uint32_t *)ROLE_ADDR;

	node = (uint8_t)(role & 0xFFu);
	rtr_on = (role & 0x100u) != 0;
	dlc0_on = (role & 0x200u) != 0;
	printk("BOOT node=%u ready=%d rtr=%d dlc0=%d\n", node, device_is_ready(can), rtr_on, dlc0_on);
	printk("MODE rc=%d\n", can_set_mode(can, CAN_MODE_NORMAL));
	printk("START rc=%d\n", can_start(can));
	printk("FILTERS %d %d %d\n", can_add_rx_filter(can, rx, (void *)0, &fa),
	       can_add_rx_filter(can, rx, (void *)1, &fb), can_add_rx_filter(can, rx, (void *)2, &fc));
	for (uint32_t t = 0; t < 10; t++) {
		int64_t before = k_ticks_to_us_floor64(k_uptime_ticks());
		const int rcs[4] = {
			send(0x10, 0, 1),                    /* filter A */
			send(0x12345, CAN_FRAME_IDE, 8),     /* filter B */
			send(0x10, CAN_FRAME_IDE, 2),        /* extended id 0x10: must match no filter */
			rtr_on ? send(0x7FF, CAN_FRAME_RTR, 0) : dlc0_on ? send(0x7FF, 0, 0) : 0, /* filter C */
		};
		int64_t after = k_ticks_to_us_floor64(k_uptime_ticks());

		for (int k = 0; k < 4; k++) {
			sent++;
			if (rcs[k] != 0) {
				errors++;
				last_rc = rcs[k];
			}
		}
		k_msleep(100);
		enum can_state st;
		struct can_bus_err_cnt ec = {0};
		int src = can_get_state(can, &st, &ec);

		printk("T %u sent=%u err=%u lastrc=%d send4_us=%lld A=%u B=%u C=%u wrong=%u/%u/%u self=%u "
		       "state=%d(%d) tec=%u rec=%u\n",
		       t, sent, errors, last_rc, (long long)(after - before), hits[0], hits[1], hits[2],
		       wrong[0], wrong[1], wrong[2], self_rx, (int)st, src, ec.tx_err_cnt, ec.rx_err_cnt);
	}
	if (last_wrong_filter != 9) {
		printk("WRONG filter=%u id=0x%x flags=0x%x dlc=%u\n", last_wrong_filter, last_wrong.id,
		       last_wrong.flags, last_wrong.dlc);
	}
	printk("FIRST_RX_US %lld\nDONE\n", (long long)first_rx_us);
	return 0;
}
