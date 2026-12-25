/* The Zephyr calls of the on-board computer, on a clock that flight.py sets. A sleep only moves the
 * clock: frames sent after it carry the later time. */
#include <string.h>

#include "fake_zephyr.h"
#include "host.h"

#define TX_MAX 256u
#define FILTERS_MAX 14

const struct device fake_device;
uint8_t host_mram[0x2000] __attribute__((aligned(4)));
static int64_t clock_ms = 10; /* the node reaches main 10 ms after reset */
static struct { struct can_filter f; can_rx_callback_t cb; void *arg; } filters[FILTERS_MAX];
static int filter_count;
static struct { int64_t ms; uint32_t id; uint8_t data[8]; } tx[TX_MAX];
static unsigned int tx_head, tx_tail;

void host_set_time(int64_t ms) { clock_ms = ms > clock_ms ? ms : clock_ms; }

void host_rx(uint32_t id, const uint8_t data[8])
{
	struct can_frame frame = {.id = id, .dlc = 8u};

	memcpy(frame.data, data, 8u);
	for (int i = 0; i < filter_count; i++) {
		if ((id & filters[i].f.mask) == (filters[i].f.id & filters[i].f.mask)) {
			filters[i].cb(&fake_device, &frame, filters[i].arg);
			break;
		}
	}
}

int host_tx(int64_t *ms, uint32_t *id, uint8_t data[8])
{
	if (tx_head == tx_tail) {
		return 0;
	}
	*ms = tx[tx_head % TX_MAX].ms;
	*id = tx[tx_head % TX_MAX].id;
	memcpy(data, tx[tx_head % TX_MAX].data, 8u);
	tx_head++;
	return 1;
}

bool device_is_ready(const struct device *dev) { (void)dev; return true; }
int64_t k_uptime_get(void) { return clock_ms; }
void k_sleep(k_timeout_t t) { host_set_time(t.absolute ? t.ms : clock_ms + t.ms); }
int printk(const char *fmt, ...) { (void)fmt; return 0; }
int can_set_mode(const struct device *dev, int mode) { (void)dev; (void)mode; return 0; }
int can_start(const struct device *dev) { (void)dev; return 0; }

int can_send(const struct device *dev, const struct can_frame *f, k_timeout_t t, void *cb, void *arg)
{
	(void)dev; (void)t; (void)cb; (void)arg;
	if (tx_tail - tx_head >= TX_MAX) {
		return -11;
	}
	tx[tx_tail % TX_MAX].ms = clock_ms;
	tx[tx_tail % TX_MAX].id = f->id;
	memcpy(tx[tx_tail % TX_MAX].data, f->data, 8u);
	tx_tail++;
	return 0;
}

int can_add_rx_filter(const struct device *dev, can_rx_callback_t cb, void *arg,
		      const struct can_filter *f)
{
	(void)dev;
	if (filter_count >= FILTERS_MAX) {
		return -28;
	}
	filters[filter_count].f = *f;
	filters[filter_count].cb = cb;
	filters[filter_count].arg = arg;
	return filter_count++;
}

int k_msgq_put(struct k_msgq *q, const void *data, k_timeout_t t)
{
	(void)t;
	if (q->used == q->max) {
		return -35;
	}
	memcpy(q->buf + (size_t)((q->head + q->used) % q->max) * q->size, data, q->size);
	q->used++;
	return 0;
}

int k_msgq_get(struct k_msgq *q, void *data, k_timeout_t t)
{
	(void)t;
	if (q->used == 0u) {
		return -42;
	}
	memcpy(data, q->buf + (size_t)q->head * q->size, q->size);
	q->head = (q->head + 1u) % q->max;
	q->used--;
	return 0;
}
