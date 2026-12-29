/* One firmware for every node; what it sends is in a table the script writes into flash. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/can.h>
#include <zephyr/sys/printk.h>
#include <string.h>

struct msg_cfg { uint32_t id, dlc, fill, period_us, count, phase_us; };
struct cfg { uint32_t node, bitrate, run_ms, n; struct msg_cfg m[3]; };
#define CFG ((const volatile struct cfg *)0x080FC000)

#define NRX 200
#define NST 40
static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));
static struct { uint32_t us, id; uint8_t dlc, d0; } rxlog[NRX];
static struct { uint32_t us; uint8_t state, tec, rec; } stlog[NST];
static volatile uint32_t nrx, nst;
static struct { uint32_t req[128], max, ok, bad; int last_err; } tx[3];
static K_THREAD_STACK_ARRAY_DEFINE(stacks, 3, 1024);
static struct k_thread threads[3];

static uint32_t now_us(void) { return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_32()); }

static void on_rx(const struct device *dev, struct can_frame *f, void *user)
{
	if (nrx < NRX) {
		rxlog[nrx].us = now_us();
		rxlog[nrx].id = f->id;
		rxlog[nrx].dlc = f->dlc;
		rxlog[nrx].d0 = f->data[0];
	}
	nrx++;
}

static void on_state(const struct device *dev, enum can_state s, struct can_bus_err_cnt e, void *user)
{
	if (nst < NST) {
		stlog[nst].us = now_us();
		stlog[nst].state = s;
		stlog[nst].tec = e.tx_err_cnt;
		stlog[nst].rec = e.rx_err_cnt;
		nst++;
	}
}

static void on_tx(const struct device *dev, int err, void *user)
{
	uint32_t i = (uint32_t)(uintptr_t)user >> 16, k = (uint32_t)(uintptr_t)user & 0xffff;
	uint32_t r = now_us() - tx[i].req[k % 128];

	if (err) {
		tx[i].bad++;
		tx[i].last_err = err;
	} else {
		tx[i].ok++;
		tx[i].max = MAX(tx[i].max, r);
	}
}

static void sender(void *a, void *b, void *c)
{
	uint32_t i = (uint32_t)(uintptr_t)a;
	struct can_frame f = {.id = CFG->m[i].id, .dlc = CFG->m[i].dlc};

	memset(f.data, CFG->m[i].fill, 8);
	for (uint32_t k = 0; k < CFG->m[i].count; k++) {
		k_sleep(K_TIMEOUT_ABS_US(20000 + CFG->m[i].phase_us + (uint64_t)k * CFG->m[i].period_us));
		tx[i].req[k % 128] = now_us();
		int rc = can_send(can, &f, K_FOREVER, on_tx, (void *)(uintptr_t)(i << 16 | k));

		if (rc) {
			tx[i].bad++;
			tx[i].last_err = rc;
		}
	}
}

int main(void)
{
	const struct can_filter std = {0}, ext = {.flags = CAN_FILTER_IDE};
	int rc = can_set_bitrate(can, CFG->bitrate);

	can_add_rx_filter(can, on_rx, NULL, &std);
	can_add_rx_filter(can, on_rx, NULL, &ext);
	can_set_state_change_callback(can, on_state, NULL);
	printk("BOOT n%u bitrate=%u rc=%d start=%d\n", CFG->node, CFG->bitrate, rc, can_start(can));
	for (uint32_t i = 0; i < CFG->n; i++) {
		k_thread_create(&threads[i], stacks[i], 1024, sender, (void *)(uintptr_t)i, NULL, NULL,
				5 + i, 0, K_NO_WAIT);
	}
	k_sleep(K_TIMEOUT_ABS_MS(CFG->run_ms));

	enum can_state st;
	struct can_bus_err_cnt e;

	can_get_state(can, &st, &e);
	for (uint32_t k = 0; k < MIN(nrx, NRX); k++) {
		printk("RX %u id=%x dlc=%u d0=%02x\n", rxlog[k].us, rxlog[k].id, rxlog[k].dlc, rxlog[k].d0);
	}
	for (uint32_t k = 0; k < nst; k++) {
		printk("STATE %u state=%u tec=%u rec=%u\n", stlog[k].us, stlog[k].state, stlog[k].tec, stlog[k].rec);
	}
	for (uint32_t i = 0; i < CFG->n; i++) {
		printk("TX id=%x ok=%u bad=%u err=%d max_us=%u\n", CFG->m[i].id, tx[i].ok, tx[i].bad,
		       tx[i].last_err, tx[i].max);
	}
	printk("END n%u rx=%u state=%u tec=%u rec=%u\n", CFG->node, nrx, st, e.tx_err_cnt, e.rx_err_cnt);
	return 0;
}
