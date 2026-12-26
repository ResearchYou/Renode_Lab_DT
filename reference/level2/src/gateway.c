/* One thread with zsock_poll: per client a receive buffer and a queue of 8 parsed requests, round
 * robin between the two clients, one bus transaction at a time, a reply awaited for 300 ms.
 */
#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>

#include <errno.h>
#include <string.h>

#include "gateway.h"
#include "gw_bus.h"
#include "mbap.h"
#include "rtu.h"

#define CLIENTS 2
#define ADU_MAX 260
#define QUEUE_MAX 8
#define TIMEOUT_MS 300
#define SILENCE_US 2500 /* rest of the bus before a request */
#define BCAST_REST_US 150000 /* MB-SL turnaround after a broadcast: 150 ms, the middle of 100 to 200 ms */

struct request {
	struct mbap h;
	uint8_t pdu[ADU_MAX];
	size_t pdu_len;
};

struct client {
	int fd;
	unsigned int gen;
	size_t len;
	uint8_t buf[QUEUE_MAX * ADU_MAX];
	struct request q[QUEUE_MAX];
	int qhead, qcount;
};

static struct client clients[CLIENTS];
static int server = -1;

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static bool send_all(int fd, const uint8_t *p, size_t n)
{
	while (n > 0) {
		ssize_t done = zsock_send(fd, p, n, 0);

		if (done <= 0) {
			return false;
		}
		p += done;
		n -= done;
	}
	return true;
}

static void drop(struct client *c)
{
	if (c->fd >= 0) {
		zsock_close(c->fd);
	}
	c->fd = -1;
	c->len = 0;
	c->qhead = 0;
	c->qcount = 0;
	c->gen++;
}

static bool send_exception(struct client *c, const struct request *rq, uint8_t code)
{
	uint8_t pdu[2] = {rq->pdu[0] | 0x80, code};
	uint8_t out[ADU_MAX + 7];
	size_t len = mbap_build(out, &rq->h, pdu, sizeof(pdu));

	if (!send_all(c->fd, out, len)) {
		drop(c);
		return false;
	}
	return true;
}

/* Takes every whole ADU from the receive buffer; reserved units and a full queue are answered
 * here, the rest wait in the queue. */
static void parse_client(struct client *c)
{
	while (c->fd >= 0 && c->len > 0) {
		struct mbap h;
		struct request rq;
		int total = mbap_parse(c->buf, c->len, &h);

		if (total == 0) {
			break;
		}
		if (total < 0) {
			drop(c);
			return;
		}
		rq.h = h;
		rq.pdu_len = (size_t)total - 7;
		memcpy(rq.pdu, c->buf + 7, rq.pdu_len);
		c->len -= (size_t)total;
		memmove(c->buf, c->buf + total, c->len);
		if (h.proto != 0) {
			continue; /* skipped by its length field, nothing sent */
		}
		if (h.unit >= 248) {
			(void)send_exception(c, &rq, 0x0A);
			continue;
		}
		if (c->qcount >= QUEUE_MAX) {
			(void)send_exception(c, &rq, 0x06);
			continue;
		}
		c->q[(c->qhead + c->qcount) % QUEUE_MAX] = rq;
		c->qcount++;
	}
}

static void read_client(struct client *c)
{
	for (;;) {
		ssize_t n;

		if (c->fd < 0) {
			return;
		}
		if (c->len >= sizeof(c->buf)) {
			drop(c);
			return;
		}
		n = zsock_recv(c->fd, c->buf + c->len, sizeof(c->buf) - c->len, ZSOCK_MSG_DONTWAIT);
		if (n > 0) {
			c->len += (size_t)n;
			parse_client(c);
			continue;
		}
		if (n == 0) {
			drop(c);
			return;
		}
		if (errno == EAGAIN) {
			return;
		}
		drop(c);
		return;
	}
}

/* Handles what is ready now without waiting: reads clients (a close drops the socket, its buffer
 * and its queue), then accepts one pending connection into a free slot. */
static void service_sockets(void)
{
	struct zsock_pollfd fds[1 + CLIENTS];

	fds[0] = (struct zsock_pollfd){.fd = server, .events = ZSOCK_POLLIN};
	for (int i = 0; i < CLIENTS; i++) {
		fds[1 + i] = (struct zsock_pollfd){.fd = clients[i].fd, .events = ZSOCK_POLLIN};
	}
	if (zsock_poll(fds, 1 + CLIENTS, 0) <= 0) {
		return;
	}
	for (int i = 0; i < CLIENTS; i++) {
		if (clients[i].fd >= 0 && fds[1 + i].revents != 0) {
			read_client(&clients[i]);
		}
	}
	if (fds[0].revents & ZSOCK_POLLIN) {
		int fd = zsock_accept(server, NULL, NULL);
		struct client *c = NULL;

		for (int i = 0; i < CLIENTS && c == NULL; i++) {
			if (clients[i].fd < 0) {
				c = &clients[i];
			}
		}
		if (fd >= 0 && c != NULL) {
			c->fd = fd;
			c->len = 0;
			c->qhead = 0;
			c->qcount = 0;
			c->gen++;
			read_client(c);
		} else if (fd >= 0) {
			zsock_close(fd);
		}
	}
}

/* Sends one request after flushing stale bytes and the silence; copies the reply's PDU. Returns
 * its length, or negative when there is no usable reply. */
static int transact(uint8_t unit, const uint8_t *pdu, size_t n, uint8_t *reply)
{
	static struct rtu_rx rx;
	static uint8_t frame[ADU_MAX];
	size_t len = rtu_build(frame, unit, pdu, n);
	uint8_t byte;
	uint32_t t;
	int got;

	rs485_flush();
	k_usleep(SILENCE_US);
	rs485_send(frame, len);
	if (!rs485_get(&byte, &t, K_MSEC(TIMEOUT_MS))) {
		return -1;
	}
	memset(&rx, 0, sizeof(rx));
	rtu_rx_byte(&rx, byte, t);
	while (!rtu_rx_done(&rx, now_us())) {
		if (rs485_get(&byte, &t, K_USEC(500))) {
			rtu_rx_byte(&rx, byte, t);
		}
	}
	got = rtu_check(rx.data, rx.len, unit, pdu[0]);
	if (got > 0) {
		memcpy(reply, rx.data + 1, got);
	}
	return got;
}

static void broadcast(const uint8_t *pdu, size_t n)
{
	static uint8_t frame[ADU_MAX];
	size_t len = rtu_build(frame, 0, pdu, n);

	rs485_flush();
	k_usleep(SILENCE_US);
	rs485_send(frame, len);
	k_usleep(BCAST_REST_US);
}

void gateway_run(void)
{
	struct sockaddr_in any = {.sin_family = AF_INET, .sin_port = htons(502),
				  .sin_addr.s_addr = htonl(INADDR_ANY)};
	int next = 0;

	server = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	if (server < 0 || zsock_bind(server, (struct sockaddr *)&any, sizeof(any)) < 0 ||
	    zsock_listen(server, CLIENTS) < 0) {
		return;
	}
	for (int i = 0; i < CLIENTS; i++) {
		clients[i].fd = -1;
	}
	for (;;) {
		int idx = -1;

		for (int k = 0; k < CLIENTS; k++) {
			int i = (next + k) % CLIENTS;

			if (clients[i].fd >= 0 && clients[i].qcount > 0) {
				idx = i;
				break;
			}
		}
		if (idx >= 0) {
			struct client *c = &clients[idx];
			struct request rq = c->q[c->qhead];
			unsigned int gen = c->gen;

			c->qhead = (c->qhead + 1) % QUEUE_MAX;
			c->qcount--;
			next = (idx + 1) % CLIENTS;
			if (rq.h.unit == 0) {
				broadcast(rq.pdu, rq.pdu_len);
				continue;
			}
			{
				static uint8_t reply[ADU_MAX];
				static uint8_t out[ADU_MAX + 7];
				int got = transact(rq.h.unit, rq.pdu, rq.pdu_len, reply);
				size_t out_len;

				/* the bus transaction finishes first; then see whether the peer
				 * is still there (and read/accept whatever else arrived) */
				service_sockets();
				if (c->fd < 0 || c->gen != gen) {
					continue; /* closed: drop the reply of the bus */
				}
				if (got > 0) {
					out_len = mbap_build(out, &rq.h, reply, (size_t)got);
				} else {
					uint8_t pdu[2] = {rq.pdu[0] | 0x80, 0x0B};

					out_len = mbap_build(out, &rq.h, pdu, sizeof(pdu));
				}
				if (!send_all(c->fd, out, out_len)) {
					drop(c);
				}
			}
			continue;
		}
		{
			struct zsock_pollfd fds[1 + CLIENTS];

			fds[0] = (struct zsock_pollfd){.fd = server, .events = ZSOCK_POLLIN};
			for (int i = 0; i < CLIENTS; i++) {
				fds[1 + i] = (struct zsock_pollfd){.fd = clients[i].fd,
								   .events = ZSOCK_POLLIN};
			}
			if (zsock_poll(fds, 1 + CLIENTS, -1) <= 0) {
				continue;
			}
			service_sockets();
		}
	}
}