/* StreamGate board P (trusted): the four sensors (UDP records to S:5000) and every TCP client of
 * S:502, as the plan text in flash says (trusted/tools/gen_plan.py). P draws nothing.
 *
 * Log lines are "<us from the plan's zero> KIND ..." (trusted/tools/judge.py). They go through a
 * queue to one low-priority thread, so printing never holds a client's reading; END carries the
 * number of lines the queue dropped.
 */
#include <errno.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/net_pkt.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/printk.h>

#define PLAN_ADDR 0x080C0000u
#define MAX_ACTIONS 1400
#define MAX_CONNS 16
#define LINE 80
#define SERVER_IP "10.0.0.2"

struct action {
	uint32_t t;
	const char *args; /* the line after "K t " */
	char kind;
	int8_t conn; /* -1: a sensor */
};

static struct action actions[MAX_ACTIONS];
static int n_actions, n_conns;
static uint32_t end_us, t0_us, level, seed;

K_MSGQ_DEFINE(logq, LINE, 300, 4);
static atomic_t log_drops;

static int64_t plan_now(void)
{
	return (int64_t)k_cyc_to_us_floor64(k_cycle_get_64()) - t0_us;
}

static void sleep_until(uint32_t t)
{
	if (plan_now() < (int64_t)t) {
		k_sleep(K_TIMEOUT_ABS_US((uint64_t)t0_us + t));
	}
}

static void log_line(const char *fmt, ...)
{
	char buf[LINE];
	va_list ap;
	int n = snprintk(buf, sizeof(buf), "%lld ", plan_now());

	va_start(ap, fmt);
	vsnprintk(buf + n, sizeof(buf) - n, fmt, ap);
	va_end(ap);
	if (k_msgq_put(&logq, buf, K_NO_WAIT) != 0) {
		atomic_inc(&log_drops);
	}
}

static void printer(void *a, void *b, void *c)
{
	char buf[LINE];

	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	for (;;) {
		k_msgq_get(&logq, buf, K_FOREVER);
		printk("%s\n", buf);
	}
}

/* --- receive pool, sampled every 5 ms --- */
static uint32_t pkt_peak, buf_peak, pkt_total, buf_total;

static void sample_pool(struct k_timer *timer)
{
	struct k_mem_slab *rx, *tx;
	struct net_buf_pool *rx_data, *tx_data;

	ARG_UNUSED(timer);
	net_pkt_get_info(&rx, &tx, &rx_data, &tx_data);
	pkt_total = rx->info.num_blocks;
	buf_total = rx_data->buf_count;
	pkt_peak = MAX(pkt_peak, k_mem_slab_max_used_get(rx)); /* the slab keeps its own peak */
	buf_peak = MAX(buf_peak, buf_total - (uint32_t)atomic_get(&rx_data->avail_count));
}

K_TIMER_DEFINE(pool_timer, sample_pool, NULL);

/* --- the plan --- */
static const char *next_word(const char *p)
{
	while (*p != '\0' && *p != ' ' && *p != '\n') {
		p++;
	}
	return *p == ' ' ? p + 1 : p;
}

/* Copy one word of the plan. Never "%s" on the plan: cbprintf measures the whole rest of the text
 * first, which cost 9 ms of virtual time a sensor frame (run sg04-p2).
 */
static void word(char *dst, size_t size, const char *p)
{
	size_t n = 0;

	while (n + 1 < size && p[n] != '\0' && p[n] != ' ' && p[n] != '\n') {
		dst[n] = p[n];
		n++;
	}
	dst[n] = '\0';
}

static bool read_plan(void)
{
	const char *p = (const char *)PLAN_ADDR;

	if (strncmp(p, "SGPLAN 1\n", 9) != 0) {
		return false;
	}
	for (p += 9; *p != '\0'; p = strchr(p, '\n') + 1) {
		const char *arg = next_word(p);

		if (strncmp(p, "END", 3) == 0) {
			return true;
		}
		if (strchr(p, '\n') == NULL) {
			break;
		}
		if (strncmp(p, "level ", 6) == 0) {
			level = strtoul(arg, NULL, 10);
		} else if (strncmp(p, "seed ", 5) == 0) {
			seed = strtoul(arg, NULL, 10);
		} else if (strncmp(p, "t0_us ", 6) == 0) {
			t0_us = strtoul(arg, NULL, 10);
		} else if (strncmp(p, "end_us ", 7) == 0) {
			end_us = strtoul(arg, NULL, 10);
		} else if (p[1] == ' ') {
			struct action *a = &actions[n_actions];

			if (n_actions == MAX_ACTIONS) {
				return false;
			}
			a->kind = p[0];
			a->t = strtoul(arg, NULL, 10);
			a->args = next_word(arg);
			a->conn = -1;
			if (a->kind != 'S') {
				a->conn = (int8_t)strtoul(a->args, NULL, 10);
				a->args = next_word(a->args);
				if (a->conn >= MAX_CONNS) {
					return false;
				}
				n_conns = MAX(n_conns, a->conn + 1);
			}
			n_actions++;
		}
	}
	return false;
}

static int hex_bytes(const char *p, uint8_t *out, int max)
{
	int n = 0;

	while (n < max && p[0] != '\0' && p[0] != '\n' && p[1] != '\0') {
		char two[3] = {p[0], p[1], '\0'};

		out[n++] = (uint8_t)strtoul(two, NULL, 16);
		p += 2;
	}
	return n;
}

static void server_addr(struct sockaddr_in *a, uint16_t port)
{
	memset(a, 0, sizeof(*a));
	a->sin_family = AF_INET;
	a->sin_port = htons(port);
	net_addr_pton(AF_INET, SERVER_IP, &a->sin_addr);
}

/* --- sensors --- */
static void sensors(void *a1, void *a2, void *a3)
{
	int s = (int)(intptr_t)a1;
	struct sockaddr_in to;

	ARG_UNUSED(a2);
	ARG_UNUSED(a3);
	server_addr(&to, 5000);
	for (int i = 0; i < n_actions; i++) {
		const struct action *a = &actions[i];
		uint8_t raw[49];
		unsigned long src, num;
		char kind[8], reason[10];
		const char *p, *q;

		if (a->kind != 'S') {
			continue;
		}
		src = strtoul(a->args, NULL, 10);
		p = next_word(a->args);
		num = strtoul(p, NULL, 10);
		p = next_word(p);
		q = next_word(p);
		word(kind, sizeof(kind), p);
		p = next_word(q);
		word(reason, sizeof(reason), q);

		int len = hex_bytes(p, raw, sizeof(raw));

		sleep_until(a->t);
		int ret = zsock_sendto(s, raw, len, ZSOCK_MSG_DONTWAIT, (struct sockaddr *)&to,
				       sizeof(to));

		log_line("SENSOR %u %lu %lu %s %s", a->t, src, num, kind, reason);
		if (ret != len) {
			log_line("SENDERR %u %d %d", a->t, ret, errno);
		}
	}
}

/* --- clients --- */
struct conn {
	int fd, port, cursor, n;
	bool reading;
	uint8_t rx[256];
};

static struct conn conns[MAX_CONNS];

static const struct action *peek(int id)
{
	struct conn *c = &conns[id];

	while (c->cursor < n_actions && actions[c->cursor].conn != id) {
		c->cursor++;
	}
	return c->cursor < n_actions ? &actions[c->cursor] : NULL;
}

static void end_conn(int id, const char *why)
{
	log_line("%s %d %d", why, id, conns[id].port);
	(void)zsock_close(conns[id].fd);
	conns[id].fd = -1;
}

static void frames(int id)
{
	struct conn *c = &conns[id];
	int at = 0;

	while (c->n - at >= 2) {
		int len = sys_get_be16(c->rx + at);
		const uint8_t *f = c->rx + at + 2;

		if (len < 1 || len > 100) {
			log_line("RECV_BAD %d %d", id, c->port);
			c->n = 0;
			return;
		}
		if (c->n - at - 2 < len) {
			break;
		}
		if (f[0] == 1 && len == 45) {
			log_line("RECV %d %d %u %u", id, c->port, f[4], sys_get_be32(f + 5));
		} else if (f[0] == 2 && len == 5) {
			log_line("RECV_LOST %d %d %u", id, c->port, sys_get_be32(f + 1));
		} else {
			log_line("RECV_BAD %d %d", id, c->port);
		}
		at += 2 + len;
	}
	c->n -= at;
	memmove(c->rx, c->rx + at, c->n);
}

static void drain(int id)
{
	struct conn *c = &conns[id];

	for (;;) {
		int got = zsock_recv(c->fd, c->rx + c->n, sizeof(c->rx) - c->n, ZSOCK_MSG_DONTWAIT);

		if (got > 0) {
			c->n += got;
			frames(id);
			continue;
		}
		if (got == 0 || (errno != EAGAIN && errno != EWOULDBLOCK)) {
			end_conn(id, "EOF");
		}
		return;
	}
}

static void act(int id, const struct action *a)
{
	struct conn *c = &conns[id];

	if (a->kind == 'W') {
		const char *hex = next_word(a->args);
		uint8_t raw[16];
		char tag[12];
		int len = hex_bytes(hex, raw, sizeof(raw));

		word(tag, sizeof(tag), a->args);
		int ret = zsock_send(c->fd, raw, len, ZSOCK_MSG_DONTWAIT);

		log_line("SEND %d %d %s", id, c->port, tag);
		if (ret != len) {
			log_line("SENDERR %d %d %d", id, ret, errno);
		}
	} else if (a->kind == 'R') {
		c->reading = a->args[0] == '1';
		log_line("%s %d %d", c->reading ? "RESUME_READ" : "STOP_READ", id, c->port);
	} else if (a->kind == 'F') {
		log_line("STOP_FRAMES %d %d", id, c->port);
	} else if (a->kind == 'X') {
		end_conn(id, "CLOSE");
	}
}

static void client(void *a1, void *a2, void *a3)
{
	int id = (int)(intptr_t)a1;
	struct conn *c = &conns[id];
	const struct action *a = peek(id);
	struct sockaddr_in to, from = {.sin_family = AF_INET};
	char name[10], role[12];
	const char *p;
	int one = 1;

	ARG_UNUSED(a2);
	ARG_UNUSED(a3);
	if (a == NULL || a->kind != 'C') {
		return;
	}
	c->cursor++;
	c->reading = true;
	p = next_word(a->args);
	c->port = strtoul(p, NULL, 10);
	word(name, sizeof(name), a->args);
	word(role, sizeof(role), next_word(p));
	sleep_until(a->t);
	log_line("CONNECT %d %d %s %s", id, c->port, name, role);
	from.sin_port = htons(c->port);
	server_addr(&to, 502);
	c->fd = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	if (c->fd < 0 || zsock_bind(c->fd, (struct sockaddr *)&from, sizeof(from)) != 0 ||
	    zsock_connect(c->fd, (struct sockaddr *)&to, sizeof(to)) != 0) {
		log_line("CONNECT_RESULT %d %d 0 %d", id, c->port, errno);
		if (c->fd >= 0) {
			(void)zsock_close(c->fd);
		}
		return;
	}
	(void)zsock_setsockopt(c->fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
	log_line("CONNECT_RESULT %d %d 1", id, c->port);
	log_line("STACK_ALIVE %d %d", id, c->port);
	for (;;) {
		int64_t now = plan_now();

		while ((a = peek(id)) != NULL && (int64_t)a->t <= now) {
			c->cursor++;
			act(id, a);
			if (c->fd < 0) {
				return;
			}
		}
		if (now >= end_us) {
			return; /* the socket stays open past the end */
		}
		uint32_t next = a != NULL ? MIN(a->t, end_us) : end_us;

		if (!c->reading) {
			sleep_until(next);
			continue;
		}
		struct zsock_pollfd fd = {.fd = c->fd, .events = ZSOCK_POLLIN};
		int64_t wait_ms = (next - plan_now() + 999) / 1000;

		if (zsock_poll(&fd, 1, (int)CLAMP(wait_ms, 0, 1000)) > 0) {
			drain(id);
			if (c->fd < 0) {
				return;
			}
		}
	}
}

K_THREAD_STACK_DEFINE(printer_stack, 1024);
K_THREAD_STACK_DEFINE(sensor_stack, 1536);
K_THREAD_STACK_ARRAY_DEFINE(client_stacks, MAX_CONNS, 1536);
static struct k_thread printer_tid, sensor_tid, client_tids[MAX_CONNS];

int main(void)
{
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask = {.s4_addr = {255, 255, 255, 0}};
	struct sockaddr_in warm;

	if (!read_plan() || iface == NULL) {
		printk("0 PLANERR actions=%d\n", n_actions);
		return 0;
	}
	net_addr_pton(AF_INET, "10.0.0.1", &addr);
	(void)net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	k_thread_create(&printer_tid, printer_stack, K_THREAD_STACK_SIZEOF(printer_stack), printer,
			NULL, NULL, NULL, 12, 0, K_NO_WAIT);
	k_timer_start(&pool_timer, K_MSEC(5), K_MSEC(5));
	log_line("MODEL %u %u", level, seed);
	log_line("BOOT actions=%d conns=%d end_us=%u", n_actions, n_conns, end_us);

	int s = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);

	/* resolve S's address before the first sensor frame is due */
	k_sleep(K_TIMEOUT_ABS_US(t0_us - 200000));
	server_addr(&warm, 4999); /* not 9: Renode's switch parses that as Wake-on-LAN and dies */
	(void)zsock_sendto(s, "w", 1, 0, (struct sockaddr *)&warm, sizeof(warm));

	k_thread_create(&sensor_tid, sensor_stack, K_THREAD_STACK_SIZEOF(sensor_stack), sensors,
			(void *)(intptr_t)s, NULL, NULL, 3, 0, K_NO_WAIT);
	for (int i = 0; i < n_conns; i++) {
		conns[i].fd = -1;
		k_thread_create(&client_tids[i], client_stacks[i],
				K_THREAD_STACK_SIZEOF(client_stacks[i]), client,
				(void *)(intptr_t)i, NULL, NULL, 5, 0, K_NO_WAIT);
	}
	for (uint32_t t = 100000; t < end_us; t += 100000) {
		sleep_until(t);
		log_line("STAMP");
	}
	sleep_until(end_us);
	while (k_msgq_num_used_get(&logq) != 0) {
		k_msleep(1);
	}
	printk("%u END drops=%d rx_pkt_peak=%u/%u rx_buf_peak=%u/%u\n", end_us,
	       (int)atomic_get(&log_drops), pkt_peak, pkt_total, buf_peak, buf_total);
	return 0;
}
