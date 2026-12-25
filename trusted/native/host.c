/* The Zephyr calls of the on-board computer, on a clock that flight.py sets. A sleep only moves the
 * clock: frames sent after it carry the later time. */
#include <stdlib.h>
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

/* The MRAM before each step of the clock, so that a cut can take the state of an earlier time. */
#define SNAPSHOTS 64u
static struct { int64_t ms; uint8_t mram[sizeof(host_mram)]; } snapshot[SNAPSHOTS];
static unsigned int snapshots;
static struct k_work_delayable *works;

static void move_clock(int64_t ms)
{
	if (ms > clock_ms) {
		snapshot[snapshots % SNAPSHOTS].ms = clock_ms;
		memcpy(snapshot[snapshots % SNAPSHOTS].mram, host_mram, sizeof(host_mram));
		snapshots++;
		clock_ms = ms;
	}
}

void host_set_time(int64_t ms)
{
	for (;;) {
		struct k_work_delayable *first = NULL;

		for (struct k_work_delayable *w = works; w != NULL; w = w->next) {
			if (w->pending && w->due <= ms && (first == NULL || w->due < first->due)) {
				first = w;
			}
		}
		if (first == NULL) {
			break;
		}
		move_clock(first->due);
		first->pending = false;
		first->handler(&first->work);
	}
	move_clock(ms);
}

void host_mram_at(int64_t ms, uint8_t out[sizeof(host_mram)])
{
	if (clock_ms <= ms) {
		memcpy(out, host_mram, sizeof(host_mram));
		return;
	}
	for (unsigned int i = 1; i <= SNAPSHOTS && i <= snapshots; i++) {
		if (snapshot[(snapshots - i) % SNAPSHOTS].ms <= ms) {
			memcpy(out, snapshot[(snapshots - i) % SNAPSHOTS].mram, sizeof(host_mram));
			return;
		}
	}
	abort();
}

extern uint8_t __start_host_noinit[] __attribute__((weak));
extern uint8_t __stop_host_noinit[] __attribute__((weak));

void host_ram_fill(void)
{
	if (__start_host_noinit != NULL) {
		memset(__start_host_noinit, 0xA5, (size_t)(__stop_host_noinit - __start_host_noinit));
	}
}

int k_work_reschedule(struct k_work_delayable *w, k_timeout_t delay)
{
	struct k_work_delayable *known = works;

	while (known != NULL && known != w) {
		known = known->next;
	}
	if (known == NULL) {
		w->next = works;
		works = w;
	}
	w->due = clock_ms + delay.ms;
	w->pending = true;
	return 1;
}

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
