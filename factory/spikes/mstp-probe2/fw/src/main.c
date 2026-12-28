/* bn02 probe: the bn01 probe firmware with switches set by a proprietary frame of the model
 * (type 128, data: wait method, usage wait ms, frame abort ms (0 none), P1 mode).
 * Methods: 0 sleep to an absolute tick, 1 k_timer, 2 relative queue timeout. Not a reference.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/sys_io.h>
#include <string.h>

#define TS 5
#define MAX_MASTER 31
#define NPOLL 50
#define NO_TOKEN_US 500000
#define SLOT_US 10000
#define CYC_US 168
#define MODEL 0x50000000u

enum { T_TOKEN, T_PFM, T_PFM_REPLY, T_DER = 5, T_DATA = 6, T_POSTPONED = 7 };
enum wrong { RIGHT, NO_REGEN, NO_SLOT, ANSWERS_ALL, KEEPS_TOKEN, NO_WATCH, POLL_LOOP };
enum state { IDLE, PASS, POLL, SOLE };
struct rx { uint8_t byte; bool wake; uint32_t cyc; int64_t tick; };

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart2));
K_MSGQ_DEFINE(rxq, sizeof(struct rx), 512, 4);
static uint32_t method, wrong;
static uint32_t usage_us = 25000, abort_us = 95000;
static bool p1;
static bool measure;
static const uint8_t *tx_buf;
static volatile int tx_left;

static enum state state;
static uint8_t ns = TS, ps = TS;
static int tokens = NPOLL, seen;
static bool sole, retried;
static uint32_t last_cyc;
static int64_t last_tick;
static int64_t status_due = 1000;
static uint8_t answer[6], answer_to;
static volatile bool answer_ready;
static uint8_t buf[64];
static int have;

static void isr(const struct device *dev, void *user)
{
	while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
		bool did = false;

		if (uart_irq_rx_ready(dev)) {
			struct rx r = { .cyc = k_cycle_get_32(), .tick = k_uptime_ticks() };

			while (uart_fifo_read(dev, &r.byte, 1) == 1) {
				if (measure) {
					sys_write32(r.byte, MODEL + 4);
					sys_write32(r.cyc, MODEL + 8);
				}
				(void)k_msgq_put(&rxq, &r, K_NO_WAIT);
				did = true;
			}
		}
		if (tx_left > 0 && uart_irq_tx_ready(dev)) {
			(void)uart_fifo_fill(dev, tx_buf++, 1);
			if (--tx_left == 0) {
				uart_irq_tx_disable(dev);
			}
			did = true;
		}
		if (!did) {
			break;
		}
	}
}

static void silence_reset(void)
{
	last_cyc = k_cycle_get_32();
	last_tick = k_uptime_ticks();
}

static uint8_t header_crc(uint8_t crc, uint8_t b)
{
	crc ^= b;
	for (int i = 0; i < 8; i++) {
		crc = (crc & 1) ? (crc >> 1) ^ 0x81 : crc >> 1;
	}
	return crc;
}

static uint16_t data_crc(uint16_t crc, uint8_t b)
{
	crc ^= b;
	for (int i = 0; i < 8; i++) {
		crc = (crc & 1) ? (crc >> 1) ^ 0x8408 : crc >> 1;
	}
	return crc;
}

static void send(uint8_t type, uint8_t dst, const uint8_t *data, int len)
{
	uint8_t f[32] = { 0x55, 0xFF, type, dst, TS, 0, len };
	uint8_t h = 0xFF;
	int n = 8;

	for (int i = 2; i < 7; i++) {
		h = header_crc(h, f[i]);
	}
	f[7] = ~h;
	if (len > 0) {
		uint16_t c = 0xFFFF;

		for (int i = 0; i < len; i++) {
			f[n++] = data[i];
			c = data_crc(c, data[i]);
		}
		c = ~c;
		f[n++] = c & 0xFF;
		f[n++] = c >> 8;
	}
	for (int i = 0; i < n; i++) {
		uart_poll_out(bus, f[i]);
	}
	silence_reset();
}

static void pass_token(void)
{
	seen = 0;
	send(T_TOKEN, ns, NULL, 0);
	state = (wrong == NO_WATCH) ? IDLE : PASS;
}

static void poll(uint8_t who)
{
	ps = who;
	send(T_PFM, who, NULL, 0);
	state = POLL;
}

static void done_with_token(void)
{
	uint8_t next = (ps + 1) % (MAX_MASTER + 1);

	if (!sole && ns == TS) {
		poll((TS + 1) % (MAX_MASTER + 1));
	} else if (tokens < NPOLL - 1) {
		tokens++;
		if (sole) {
			silence_reset();
			state = SOLE;
		} else {
			retried = false;
			pass_token();
		}
	} else if (next != ns) {
		tokens = sole ? 0 : tokens;
		poll(next);
	} else if (sole) {
		tokens = 1;
		next = (ns + 1) % (MAX_MASTER + 1);
		ns = TS;
		poll(next);
	} else {
		ps = TS;
		tokens = 1;
		retried = false;
		pass_token();
	}
}

static void use_token(void)
{
	int copies = (wrong == KEEPS_TOKEN) ? 3 : 1;

	if (p1) {
		ns = 6;
		retried = false;
		pass_token();
		return;
	}

	if (answer_ready) {
		answer_ready = false;
		for (int i = 0; i < copies; i++) {
			send(T_DATA, answer_to, answer, sizeof(answer));
		}
	} else if (k_uptime_get() >= status_due) {
		static const uint8_t status[2] = { 0x10, 0x01 };

		status_due += 1000;
		for (int i = 0; i < copies; i++) {
			send(T_DATA, 255, status, sizeof(status));
		}
	}
	done_with_token();
}

static void ready(struct k_timer *t)
{
	answer_ready = true;
}
K_TIMER_DEFINE(measuring, ready, NULL);

static void frame(uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, int len)
{
	if (type == 128 && dst == TS && len == 4) {
		method = data[0];
		usage_us = data[1] * 1000u;
		abort_us = data[2] * 1000u;
		p1 = data[3];
		return;
	}
	if (state == POLL) {
		if (type == T_PFM_REPLY && dst == TS) {
			sole = false;
			ns = src;
			ps = TS;
			tokens = 0;
			retried = false;
			pass_token();
			return;
		}
		state = IDLE;
	}
	if (type == T_PFM && (dst == TS || wrong == ANSWERS_ALL)) {
		send(T_PFM_REPLY, src, NULL, 0);
	} else if (type == T_TOKEN && dst == TS) {
		sole = false;
		use_token();
	} else if (type == T_DER && dst == TS && len == 6) {
		memcpy(answer, data, sizeof(answer));
		answer[0] = 0x81;
		answer_to = src;
		if (data[1] == 0) {
			send(T_DATA, src, answer, sizeof(answer));
		} else {
			send(T_POSTPONED, src, NULL, 0);
			k_timer_start(&measuring, K_MSEC(300), K_NO_WAIT);
		}
	}
}

static void parse(const struct rx *r)
{
	if (have > 0 && abort_us != 0 && r->cyc - last_cyc > abort_us * CYC_US) {
		have = 0;
	}
	/* before the frame is handled: an answer sent from here restarts the silence itself */
	last_cyc = r->cyc;
	last_tick = r->tick;
	if (have == 0 && r->byte != 0x55) {
		return;
	}
	if (have == 1 && r->byte != 0xFF) {
		have = (r->byte == 0x55) ? 1 : 0;
		return;
	}
	buf[have++] = r->byte;
	if (have < 8) {
		return;
	}
	int len = buf[5] * 256 + buf[6];
	uint8_t h = 0xFF;

	for (int i = 2; i < 8; i++) {
		h = header_crc(h, buf[i]);
	}
	if (h != 0x55 || len > (int)sizeof(buf) - 10) {
		have = 0;
		return;
	}
	if (have < (len > 0 ? len + 10 : 8)) {
		return;
	}
	have = 0;
	if (len > 0) {
		uint16_t c = 0xFFFF;

		for (int i = 8; i < len + 10; i++) {
			c = data_crc(c, buf[i]);
		}
		if (c != 0xF0B8) {
			return;
		}
	}
	frame(buf[2], buf[3], buf[4], &buf[8], len);
}

static void wake(struct k_timer *t)
{
	struct rx r = { .wake = true };

	(void)k_msgq_put(&rxq, &r, K_NO_WAIT);
}
K_TIMER_DEFINE(silence, wake, NULL);

/* true: a byte; false: the line was silent for us microseconds */
static bool next_byte(struct rx *r, uint32_t us)
{
	int64_t due = last_tick + DIV_ROUND_UP(us, 500);

	if (wrong == POLL_LOOP) {
		while (uart_poll_in(bus, &r->byte) != 0) {
			if (k_uptime_ticks() >= due) {
				return false;
			}
			k_msleep(1);
		}
		r->wake = false;
		r->cyc = k_cycle_get_32();
		r->tick = k_uptime_ticks();
		return true;
	}
	if (us == UINT32_MAX) {
		return k_msgq_get(&rxq, r, K_FOREVER) == 0;
	}
	if (method == 0) {
		return k_msgq_get(&rxq, r, K_TIMEOUT_ABS_TICKS(due)) == 0;
	}
	if (method == 1) {
		uint32_t gone = (k_cycle_get_32() - last_cyc) / CYC_US;

		k_timer_start(&silence, K_USEC(gone < us ? us - gone : 0), K_NO_WAIT);
		do {
			(void)k_msgq_get(&rxq, r, K_FOREVER);
			/* a wake left over from an earlier wait is not this one's */
		} while (r->wake && (k_cycle_get_32() - last_cyc) / CYC_US + 600 < us);
		k_timer_stop(&silence);
		return !r->wake;
	}
	return k_msgq_get(&rxq, r, K_USEC(us)) == 0;
}

static void timed_out(void)
{
	switch (state) {
	case PASS:
		if (!retried) {
			retried = true;
			pass_token();
		} else {
			uint8_t next = (ns + 1) % (MAX_MASTER + 1);

			ns = TS;
			tokens = 0;
			poll(p1 ? 7 : next);
		}
		break;
	case POLL:
		if (p1) {
			ns = TS;
			state = IDLE;
		} else if (sole) {
			use_token();
		} else if (ns != TS) {
			retried = false;
			pass_token();
		} else if ((ps + 1) % (MAX_MASTER + 1) != TS) {
			poll((ps + 1) % (MAX_MASTER + 1));
		} else {
			sole = true;
			use_token();
		}
		break;
	case SOLE:
		use_token();
		break;
	case IDLE:
		ns = TS;
		tokens = 0;
		sole = false;
		have = 0;
		poll((TS + 1) % (MAX_MASTER + 1));
		break;
	}
}

static void measure_bytes(void)
{
	static uint8_t out[8] = { 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7 };

	measure = true;
	k_sleep(K_TIMEOUT_ABS_MS(100));
	for (int i = 0; i < 8; i++) {
		uart_poll_out(bus, out[i]);
	}
	k_sleep(K_TIMEOUT_ABS_MS(200));
	tx_buf = out;
	tx_left = 8;
	uart_irq_tx_enable(bus);
	k_sleep(K_TIMEOUT_ABS_MS(600));
	for (int i = 0; i < 100; i++) {
		uart_poll_out(bus, 0xB0);
		k_busy_wait(300);
	}
	k_sleep(K_FOREVER);
}

int main(void)
{
	uint32_t mode = sys_read32(MODEL);

	method = mode & 0xFF;
	wrong = mode >> 8;
	printk("PROBE method=%u wrong=%u\n", method, wrong);
	uart_irq_callback_user_data_set(bus, isr, NULL);
	if (wrong != POLL_LOOP) {
		uart_irq_rx_enable(bus);
	}
	if (method == 100) {
		measure_bytes();
	}
	silence_reset();
	for (;;) {
		struct rx r;
		uint32_t wait = NO_TOKEN_US + (wrong == NO_SLOT ? 0 : TS * SLOT_US);

		if (state == PASS || state == POLL) {
			wait = usage_us;
		} else if (state == SOLE) {
			wait = 5000;
		} else if (wrong == NO_REGEN) {
			wait = UINT32_MAX;
		}
		if (!next_byte(&r, wait)) {
			timed_out();
			continue;
		}
		if (r.wake) {
			continue;
		}
		if (state == PASS && ++seen > 4) {
			state = IDLE;
		}
		parse(&r);
	}
}
