/* Virtual clock and CAN bus behind fake_zephyr.h. Standard input: one frame per line, in time order,
 * "<ms> <id hex> <flags> <data hex>" (flags: 1 extended id, 2 remote frame,
 * 4 late: the interrupt comes just before the node next locks interrupts). */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fake_zephyr.h"

#define FRAME_LATE 4u

const struct device fake_device;
uint8_t host_page[0x2000];
static int64_t clock_ms = 10; /* the nodes reach main 10 ms after reset */
static struct { struct can_filter f; can_rx_callback_t cb; void *arg; } filters[28];
static int filter_count;
static bool pending, input_done;
static unsigned int lock_depth;
static int64_t pending_ms;
static struct can_frame pending_frame;

__attribute__((constructor)) static void load_page(void)
{
	const char *path = getenv("CS_PAGE");
	FILE *f = path == NULL ? NULL : fopen(path, "rb");

	if (f == NULL || fread(host_page, 1, sizeof(host_page), f) == 0u) {
		abort();
	}
	fclose(f);
}

static void read_frame(void)
{
	char line[128], hex[17] = "";
	long long ms;
	unsigned int id, flags, byte;

	if (pending || input_done) {
		return;
	}
	if (fgets(line, sizeof(line), stdin) == NULL ||
	    sscanf(line, "%lld %x %u %16s", &ms, &id, &flags, hex) < 3) {
		input_done = true;
		return;
	}
	memset(&pending_frame, 0, sizeof(pending_frame));
	pending_frame.id = id;
	pending_frame.flags = (uint8_t)flags;
	pending_frame.dlc = (uint8_t)(strlen(hex) / 2u);
	for (uint8_t i = 0; i < pending_frame.dlc; i++) {
		sscanf(&hex[2u * i], "%2x", &byte);
		pending_frame.data[i] = (uint8_t)byte;
	}
	pending_ms = ms;
	pending = true;
}

static void deliver(void)
{
	struct can_frame frame = pending_frame;

	pending = false;
	frame.flags &= CAN_FRAME_IDE | CAN_FRAME_RTR;
	for (int i = 0; i < filter_count; i++) {
		if ((frame.id & filters[i].f.mask) == (filters[i].f.id & filters[i].f.mask) &&
		    (frame.flags & CAN_FRAME_IDE) == (filters[i].f.flags & CAN_FILTER_IDE)) {
			filters[i].cb(&fake_device, &frame, filters[i].arg);
			break;
		}
	}
}

/* Go to `until`; frames due on the way reach the first filter that matches. Stops when sem is given. */
static bool advance(int64_t until, struct k_sem *sem)
{
	for (read_frame(); pending && pending_ms <= until; read_frame()) {
		if ((pending_frame.flags & FRAME_LATE) != 0u) {
			until = pending_ms > clock_ms ? pending_ms : clock_ms;
			break;
		}
		if (pending_ms > clock_ms) {
			clock_ms = pending_ms;
		}
		deliver();
		if (sem != NULL && sem->count > 0u) {
			return true;
		}
	}
	if (until > clock_ms) {
		clock_ms = until;
	}
	return false;
}

bool device_is_ready(const struct device *dev) { (void)dev; return true; }
int64_t k_uptime_get(void) { return clock_ms; }
void k_sleep(k_timeout_t t) { (void)advance(t.absolute ? t.ms : clock_ms + t.ms, NULL); }
void k_sem_give(struct k_sem *sem) { sem->count += sem->count < sem->limit; }

int k_sem_take(struct k_sem *sem, k_timeout_t t)
{
	if (sem->count == 0u && !advance(t.absolute ? t.ms : clock_ms + t.ms, sem)) {
		return -11;
	}
	sem->count--;
	return 0;
}


unsigned int irq_lock(void)
{
	static bool in_isr;

	if (lock_depth == 0u && !in_isr && pending && pending_ms <= clock_ms) {
		in_isr = true;
		deliver();
		in_isr = false;
	}
	return lock_depth++;
}

void irq_unlock(unsigned int key) { lock_depth = key; }

int printk(const char *fmt, ...)
{
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vprintf(fmt, ap);
	va_end(ap);
	return n;
}

int can_set_mode(const struct device *dev, int mode) { (void)dev; (void)mode; return 0; }
int can_start(const struct device *dev) { (void)dev; return 0; }

int can_send(const struct device *dev, const struct can_frame *f, k_timeout_t t, void *cb, void *arg)
{
	(void)dev; (void)f; (void)t; (void)cb; (void)arg;
	return 0;
}

int can_add_rx_filter(const struct device *dev, can_rx_callback_t cb, void *arg, const struct can_filter *f)
{
	(void)dev;
	filters[filter_count].f = *f;
	filters[filter_count].cb = cb;
	filters[filter_count].arg = arg;
	return filter_count++;
}

int can_get_state(const struct device *dev, enum can_state *state, struct can_bus_err_cnt *cnt)
{
	(void)dev;
	*state = CAN_STATE_ERROR_ACTIVE;
	memset(cnt, 0, sizeof(*cnt));
	return 0;
}
