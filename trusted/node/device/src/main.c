/* A trusted RTU device on the bus: the fridge (unit A) or the rack (unit B), by the role in its page.
 * It answers as the plan asks and logs every frame on the bus and every coil write. Every line starts
 * with the time in microseconds. Nothing here spins.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

#include <string.h>

#include "dev_logic.h"

#define FRAME_END_US 1750 /* silence that ends a frame: T3.5 of fast lines */
#define BUF_MAX 600       /* room for a reply and a request that ran into each other */

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart3));
struct rx_byte {
	uint32_t t_us;
	uint8_t c;
};
K_MSGQ_DEFINE(rxq, sizeof(struct rx_byte), 1024, 4);
static volatile uint32_t rx_lost;

static struct cg_dev dev;
static const char *name = "?";

static struct {
	uint8_t data[BUF_MAX];
	int len;
	uint32_t first, last, gap;
} rx;
static uint32_t last_activity; /* end of the last frame on the bus, received or sent */
static bool active;            /* last_activity is set */

static struct cg_reply reply;
static bool pending;
static uint32_t due;

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void bus_isr(const struct device *d, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(d) && uart_irq_rx_ready(d)) {
		struct rx_byte b;

		if (uart_fifo_read(d, &b.c, 1) != 1) {
			break;
		}
		b.t_us = now_us();
		if (k_msgq_put(&rxq, &b, K_NO_WAIT) != 0) {
			rx_lost++;
		}
	}
}

static void print_hex(const uint8_t *p, int n)
{
	for (int i = 0; i < n; i++) {
		printk("%02x", p[i]);
	}
	printk("\n");
}

static void on_coil(uint16_t addr, int value, int was, void *ctx)
{
	ARG_UNUSED(ctx);
	printk("%u COIL addr=%u val=%d was=%d\n", now_us(), addr, value, was);
}

static void frame_done(void)
{
	int32_t silence = active ? (int32_t)(rx.first - last_activity) : -1;
	int off = cg_dev_find(&dev, rx.data, rx.len);

	printk("%u RX end=%u gap=%u silence=%d n=%d hex=", rx.first, rx.last, rx.gap, silence, rx.len);
	print_hex(rx.data, rx.len);
	if (!active || (int32_t)(rx.last - last_activity) > 0) {
		last_activity = rx.last;
		active = true;
	}
	if (off >= 0) {
		const uint8_t *f = rx.data + off;

		if (pending) {
			printk("%u DROPPED txn=%u rule=%u reason=new_request\n", now_us(), reply.txn, reply.n);
		}
		cg_dev_request(&dev, f, rx.len - off, &reply, on_coil, NULL);
		printk("%u REQ txn=%u rule=%u unit=%u fc=%u off=%d silence=%d act=%s delay=%u\n", rx.first,
		       reply.txn, reply.n, f[0], f[1], off, silence, cg_action_names[reply.action],
		       reply.delay_ms);
		pending = reply.len > 0;
		due = rx.last + reply.delay_ms * 1000u;
		if (!pending) {
			printk("%u NOREPLY txn=%u rule=%u why=%s\n", now_us(), reply.txn, reply.n,
			       f[0] == 0 ? "broadcast" : "silent");
		}
	}
	rx.len = 0;
}

static void take(const struct rx_byte *b)
{
	if (rx.len > 0 && (b->t_us - rx.last >= FRAME_END_US || rx.len == BUF_MAX)) {
		frame_done();
	}
	if (pending && reply.action == CG_LATE) {
		/* a late reply comes only if the bus stayed quiet */
		pending = false;
		printk("%u DROPPED txn=%u rule=%u reason=bus_not_quiet\n", b->t_us, reply.txn, reply.n);
	}
	if (rx.len == 0) {
		rx.first = b->t_us;
		rx.gap = 0;
	} else if (b->t_us - rx.last > rx.gap) {
		rx.gap = b->t_us - rx.last;
	}
	rx.last = b->t_us;
	rx.data[rx.len++] = b->c;
}

static void next_tick(void)
{
	k_sleep(K_TIMEOUT_ABS_TICKS(k_uptime_ticks() + 1));
}

/* In one, two or three parts; a part starts one tick (500 us) after the one before. */
static void send_reply(void)
{
	const int cut[4] = {0, reply.cut0 ? reply.cut0 : reply.len,
			    reply.cut1 ? reply.cut1 : reply.len, reply.len};
	uint32_t first = 0, end = 0, gap = 0;
	int parts = 0;

	if (reply.cut0) {
		next_tick();
	}
	for (int p = 0; p < 3 && cut[p] < reply.len; p++) {
		uint32_t start;

		if (p > 0) {
			next_tick();
		}
		start = now_us();
		if (p == 0) {
			first = start;
		} else if (start - end > gap) {
			gap = start - end;
		}
		for (int i = cut[p]; i < cut[p + 1]; i++) {
			uart_poll_out(bus, reply.frame[i]);
		}
		end = now_us();
		parts++;
	}
	pending = false;
	last_activity = end;
	active = true;
	printk("%u TX end=%u gap=%u txn=%u rule=%u act=%s parts=%d cut=%u,%u n=%u hex=", first, end, gap,
	       reply.txn, reply.n, cg_action_names[reply.action], parts, reply.cut0, reply.cut1, reply.len);
	print_hex(reply.frame, reply.len);
}

int main(void)
{
	const char *why = "role";
	uint32_t role = 0;
	const void *payload = cg_page_payload((const void *)CG_PAGE_ADDR, &role, &why);
	const struct cg_dev_head *h = payload;
	uint32_t end_us;

	if (payload == NULL || (role != CG_FRIDGE && role != CG_RACK) || !cg_dev_init(&dev, payload)) {
		printk("%u PLANERR %s\n", now_us(), why);
		return 0;
	}
	name = role == CG_FRIDGE ? "fridge" : "rack";
	end_us = h->end_ms * 1000u;
	uart_irq_callback_user_data_set(bus, bus_isr, NULL);
	uart_irq_rx_enable(bus);
	printk("%u BOOT role=%s unit=%u seed=%u level=%u rules=%u\n", now_us(), name, h->unit, h->seed,
	       h->level, h->nrules);
	for (;;) {
		struct rx_byte b;
		uint32_t now = now_us();
		int32_t wait = (int32_t)(end_us - now);

		if (wait <= 0) {
			break;
		}
		if (rx.len > 0) {
			wait = MIN(wait, (int32_t)(rx.last + FRAME_END_US - now));
		}
		if (pending) {
			wait = MIN(wait, (int32_t)(due - now));
		}
		if (k_msgq_get(&rxq, &b, K_USEC(MAX(wait, 0))) == 0) {
			take(&b);
			continue; /* drain what is queued before judging silence */
		}
		now = now_us();
		if (rx.len > 0 && now - rx.last >= FRAME_END_US) {
			frame_done();
		}
		if (pending && (int32_t)(now - due) >= 0) {
			send_reply();
		}
	}
	printk("%u STAT requests=%u rx_lost=%u\n", now_us(), dev.txn, rx_lost);
	printk("%u END %s\n", now_us(), name);
	return 0;
}
