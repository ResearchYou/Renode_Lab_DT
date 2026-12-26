/* A trusted Modbus TCP client: the SCADA or the panel, by the role in its page (which also holds its
 * MAC and IP address: one ELF serves both). It does the operations of the plan and logs every request
 * and every response with raw bytes. Every line starts with the time in microseconds. Nothing spins.
 */
#include <zephyr/kernel.h>
#include <zephyr/net/ethernet.h>
#include <zephyr/net/ethernet_mgmt.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>

#include <errno.h>
#include <string.h>

#include "cg_page.h"

#define SENT_RING 64
#define ADU_MAX 320
#define START_GUARD_US 5000 /* stop reading the socket this long before a scheduled start */

static const struct cg_client_head *plan;
static const char *name = "?";
static struct sockaddr_in server = {.sin_family = AF_INET};

static int fd = -1;
static unsigned int conn;
static uint8_t rx[2 * ADU_MAX];
static int rx_len;

static struct {
	uint16_t tid, n;
	unsigned int conn;
	uint8_t event, answered, wants, noresp;
} sent[SENT_RING];
static unsigned int nsent;
static uint16_t want_lo, want_hi; /* request numbers the current operation waits for */
static unsigned int got, seen_rx, responses;
static uint32_t end_us; /* the plan's end: no wait goes past it, the client stops there */

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static uint16_t be16(const uint8_t *p)
{
	return (uint16_t)((p[0] << 8) | p[1]);
}

static void print_hex(const uint8_t *p, int n)
{
	for (int i = 0; i < n; i++) {
		printk("%02x", p[i]);
	}
	printk("\n");
}

static void drop_socket(void)
{
	if (fd >= 0) {
		zsock_close(fd);
		fd = -1;
	}
	rx_len = 0;
}

static void response(const uint8_t *p, int n, uint32_t t)
{
	uint16_t tid = be16(p);
	int req = -1, again = 0;
	const char *ev = "?";

	for (unsigned int k = 0; k < MIN(nsent, SENT_RING); k++) {
		unsigned int i = (nsent - 1 - k) % SENT_RING;

		if (sent[i].tid != tid) {
			continue;
		}
		req = sent[i].n;
		ev = cg_event_names[sent[i].event];
		again = sent[i].answered;
		sent[i].answered = 1;
		if (!again && req >= want_lo && req <= want_hi) {
			got++;
		}
		break;
	}
	responses++;
	printk("%u RX n=%d ev=%s conn=%u again=%d len=%d hex=", t, req, ev, conn, again, n);
	print_hex(p, n);
}

/* Reads what arrives until `until`; earlier when `want` responses of the operation are in (want > 0)
 * or, with stop_on_eof, when the server has closed.
 */
static void pump(uint32_t until, unsigned int want, bool stop_on_eof)
{
	if ((int32_t)(until - end_us) > 0) {
		until = end_us;
	}
	for (;;) {
		int32_t left = (int32_t)(until - now_us());
		struct zsock_pollfd p = {.fd = fd, .events = ZSOCK_POLLIN};

		if ((want > 0 && got >= want) || left <= 0 || (stop_on_eof && fd < 0)) {
			return;
		}
		if (fd < 0) {
			k_sleep(K_USEC(left));
			continue;
		}
		if (zsock_poll(&p, 1, DIV_ROUND_UP(left, 1000)) <= 0) {
			continue;
		}
		int n = zsock_recv(fd, rx + rx_len, sizeof(rx) - rx_len, ZSOCK_MSG_DONTWAIT);
		uint32_t t = now_us();

		if (n < 0 && errno == EAGAIN) {
			continue;
		}
		if (n <= 0) {
			printk("%u EOF conn=%u n=%d errno=%d\n", t, conn, n, n < 0 ? errno : 0);
			drop_socket();
			continue;
		}
		seen_rx += n;
		rx_len += n;
		while (rx_len >= 6) {
			int total = 6 + be16(rx + 4);

			if (total < 8 || total > ADU_MAX) {
				printk("%u RXBAD conn=%u len=%d hex=", t, conn, rx_len);
				print_hex(rx, rx_len);
				rx_len = 0;
				break;
			}
			if (rx_len < total) {
				break;
			}
			response(rx, total, t);
			rx_len -= total;
			memmove(rx, rx + total, rx_len);
		}
	}
}

static void do_connect(uint32_t end_us)
{
	for (int attempt = 1; (int32_t)(end_us - now_us()) > 0; attempt++) {
		uint32_t t0 = now_us();
		int s = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
		int one = 1;

		if (s >= 0 && zsock_connect(s, (struct sockaddr *)&server, sizeof(server)) == 0) {
			(void)zsock_setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
			fd = s;
			conn++;
			rx_len = 0;
			printk("%u CONNECTED conn=%u attempt=%d took=%u\n", now_us(), conn, attempt, now_us() - t0);
			return;
		}
		printk("%u CONNFAIL conn=%u attempt=%d errno=%d took=%u\n", now_us(), conn + 1, attempt, errno,
		       now_us() - t0);
		if (s >= 0) {
			zsock_close(s);
		}
		int32_t left = (int32_t)(end_us - now_us());
		if (left > 0) {
			if (left <= 100000) {
				k_sleep(K_TIMEOUT_ABS_US(end_us));
			} else {
				k_msleep(100);
			}
		}
	}
}

/* Sends data[from..to) and logs it. */
static void send_part(const struct cg_op *op, const uint8_t *data, int from, int to, int adus, int part,
		      int parts)
{
	uint32_t t = now_us();
	int done = from, err = 0;

	while (fd >= 0 && done < to) {
		int n = zsock_send(fd, data + done, to - done, 0);

		if (n <= 0) {
			err = errno;
			break;
		}
		done += n;
	}
	printk("%u TX n=%u adus=%d ev=%s conn=%u part=%d/%d sent=%d errno=%d hex=", t, op->n, adus,
	       cg_event_names[op->event], conn, part, parts, done - from, err);
	print_hex(data + from, to - from);
}

/* Prints NORESP for the sent, expected, not answered requests of [lo, hi] not printed yet. */
static void print_noresp(uint16_t lo, uint16_t hi, uint32_t t)
{
	for (unsigned int k = 0; k < MIN(nsent, SENT_RING); k++) {
		unsigned int i = (nsent - 1 - k) % SENT_RING;

		if (sent[i].n >= lo && sent[i].n <= hi && sent[i].wants && !sent[i].answered &&
		    !sent[i].noresp) {
			sent[i].noresp = 1;
			printk("%u NORESP n=%u ev=%s conn=%u\n", t, sent[i].n, cg_event_names[sent[i].event],
			       sent[i].conn);
		}
	}
}

/* Notes the ADUs of an operation as sent. Returns how many there are; a length that does not fit the
 * data (the bad lengths of the plan) makes one ADU of the rest.
 */
static int note_adus(const struct cg_op *op, const uint8_t *data)
{
	int count = 0;

	for (int at = 0; at + 7 <= op->nbytes; count++) {
		int total = 6 + be16(data + at + 4);

		at = (total < 8 || at + total > op->nbytes) ? op->nbytes : at + total;
	}
	int total_adus = count;
	unsigned int base = nsent;
	int expected_from = total_adus - (op->nresp > total_adus ? total_adus : op->nresp);
	count = 0;
	for (int at = 0; at + 7 <= op->nbytes; count++) {
		int total = 6 + be16(data + at + 4);
		unsigned int i = (base + count) % SENT_RING;

		sent[i].tid = be16(data + at);
		sent[i].n = op->n + count;
		sent[i].conn = conn;
		sent[i].event = op->event;
		sent[i].answered = 0;
		sent[i].wants = count >= expected_from;
		sent[i].noresp = 0;
		at = (total < 8 || at + total > op->nbytes) ? op->nbytes : at + total;
	}
	nsent = base + total_adus;
	return total_adus;
}

static void send_op(const struct cg_op *op, const uint8_t *data, uint32_t end_us)
{
	int cut[4] = {0, op->cut0 ? op->cut0 : op->nbytes, op->cut1 ? op->cut1 : op->nbytes, op->nbytes};
	int parts = 1 + (op->cut0 != 0) + (op->cut1 != 0);
	int adus;

	if (fd < 0) {
		do_connect(end_us);
	}
	adus = note_adus(op, data);
	got = 0;
	seen_rx = 0;
	want_lo = op->n + adus - op->nresp; /* the responses are those of the last nresp ADUs */
	want_hi = op->n + adus - 1;
	for (int p = 0; p < parts; p++) {
		if (p > 0) {
			pump(now_us() + op->pause_ms * 1000u, 0, false);
		}
		send_part(op, data, cut[p], cut[p + 1], adus, p + 1, parts);
	}
	pump(now_us() + op->timeout_ms * 1000u, op->nresp, false);
	if (op->nresp == 0) {
		printk("%u QUIET n=%u ev=%s rx_bytes=%u\n", now_us(), op->n, cg_event_names[op->event], seen_rx);
		return;
	}
	print_noresp(want_lo, want_hi, now_us());
}

static void abort_op(const struct cg_op *op, const uint8_t *data, uint32_t end_us)
{
	if (fd < 0) {
		do_connect(end_us);
	}
	want_lo = 1;
	want_hi = 0;
	if (op->nbytes > 0) {
		/* the bytes may be a part of an ADU: note the tid by hand */
		unsigned int i = nsent++ % SENT_RING;

		sent[i].tid = op->nbytes >= 2 ? be16(data) : 0;
		sent[i].n = op->n;
		sent[i].conn = conn;
		sent[i].event = op->event;
		sent[i].answered = 0;
		sent[i].wants = 0;
		sent[i].noresp = 0;
		send_part(op, data, 0, op->nbytes, 1, 1, 1);
	}
	pump(now_us() + op->hold_ms * 1000u, 0, false);
	printk("%u CLOSE n=%u ev=%s conn=%u open=%d\n", now_us(), op->n, cg_event_names[op->event], conn,
	       fd >= 0);
	drop_socket();
	do_connect(end_us);
}

static void expect_close_op(const struct cg_op *op, const uint8_t *data, uint32_t end_us)
{
	if (fd < 0) {
		do_connect(end_us);
	}
	note_adus(op, data);
	want_lo = 1;
	want_hi = 0;
	send_part(op, data, 0, op->nbytes, 1, 1, 1);
	pump(now_us() + op->timeout_ms * 1000u, 0, true);
	if (fd < 0) {
		printk("%u CLOSED_BY_SERVER n=%u ev=%s conn=%u\n", now_us(), op->n, cg_event_names[op->event],
		       conn);
	} else {
		printk("%u NOCLOSE n=%u ev=%s conn=%u\n", now_us(), op->n, cg_event_names[op->event], conn);
		drop_socket();
	}
	do_connect(end_us);
}

static int net_setup(void)
{
	struct net_if *iface = net_if_get_default();
	struct ethernet_req_params params;
	struct in_addr addr, mask = {.s4_addr = {255, 255, 255, 0}};
	struct net_linkaddr *link;
	int rc, up;

	/* the address of the page, before anything is sent: one ELF for both clients */
	memset(&params, 0, sizeof(params));
	memcpy(params.mac_address.addr, plan->mac, sizeof(plan->mac));
	(void)net_if_down(iface);
	rc = net_mgmt(NET_REQUEST_ETHERNET_SET_MAC_ADDRESS, iface, &params, sizeof(params));
	up = net_if_up(iface);
	link = net_if_get_link_addr(iface);
	memcpy(addr.s4_addr, plan->ip, 4);
	memcpy(server.sin_addr.s4_addr, plan->server, 4);
	server.sin_port = htons(502);
	net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	printk("%u NET mac=%02x%02x%02x%02x%02x%02x set_rc=%d up_rc=%d ip=%u.%u.%u.%u\n", now_us(),
	       link->addr[0], link->addr[1], link->addr[2], link->addr[3], link->addr[4], link->addr[5], rc, up,
	       plan->ip[0], plan->ip[1], plan->ip[2], plan->ip[3]);
	return rc;
}

int main(void)
{
	const char *why = "role";
	uint32_t role = 0, prev_done = 0, done = 0;
	const uint8_t *at;

	plan = cg_page_payload((const void *)CG_PAGE_ADDR, &role, &why);
	if (plan == NULL || (role != CG_SCADA && role != CG_PANEL)) {
		printk("%u PLANERR %s\n", now_us(), why);
		return 0;
	}
	name = role == CG_SCADA ? "scada" : "panel";
	end_us = plan->end_ms * 1000u;
	printk("%u BOOT role=%s seed=%u level=%u ops=%u\n", now_us(), name, plan->seed, plan->level,
	       plan->nops);
	(void)net_setup();

	at = (const uint8_t *)(plan + 1);
	for (uint32_t k = 0; k < plan->nops; k++) {
		const struct cg_op *op = (const struct cg_op *)at;
		const uint8_t *data = at + sizeof(*op);
		uint32_t start = MAX(op->t_ms * 1000u, prev_done + op->think_ms * 1000u);

		at = data + ROUND_UP(op->nbytes, 4);
		want_lo = 1;
		want_hi = 0;
		if (start == op->t_ms * 1000u && start < end_us) {
			/* A scheduled start: sleep to the time itself. A poll time-out rounds, and the two
			 * clients must start a twin pair on the same tick.
			 */
			pump(start - START_GUARD_US, 0, false);
			k_sleep(K_TIMEOUT_ABS_US(start));
		} else {
			pump(MIN(start, end_us), 0, false);
		}
		if ((int32_t)(end_us - now_us()) <= 0) {
			break;
		}
		switch (op->op) {
		case CG_OP_CONNECT:
			do_connect(end_us);
			break;
		case CG_OP_SEND:
			send_op(op, data, end_us);
			break;
		case CG_OP_ABORT:
			abort_op(op, data, end_us);
			break;
		case CG_OP_EXPECT_CLOSE:
			expect_close_op(op, data, end_us);
			break;
		default:
			printk("%u PLANERR op %u\n", now_us(), op->op);
			return 0;
		}
		prev_done = now_us();
		done++;
	}
	want_lo = 1;
	want_hi = 0;
	pump(end_us, 0, false);
	print_noresp(0, 0xFFFF, now_us());
	printk("%u STAT ops=%u of=%u conns=%u responses=%u\n", now_us(), done, plan->nops, conn, responses);
	printk("%u END %s\n", now_us(), name);
	return 0;
}
