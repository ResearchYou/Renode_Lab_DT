/* One thread: zsock_poll over the server and the clients, one bus transaction at a time, a reply
 * awaited for 200 ms.
 */
#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>

#include <string.h>

#include "gateway.h"
#include "gw_bus.h"
#include "mbap.h"
#include "rtu.h"

#define CLIENTS 2
#define ADU_MAX 260
#define TIMEOUT_MS 200
#define SILENCE_US 2500 /* rest of the bus before a request */

static struct client {
	int fd;
	size_t len;
	uint8_t buf[2 * ADU_MAX];
} clients[CLIENTS];

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

/* Sends one request and copies the reply's PDU; its length, or negative: no usable reply. */
static int transact(uint8_t unit, const uint8_t *pdu, size_t n, uint8_t *reply)
{
	static struct rtu_rx rx;
	uint8_t frame[ADU_MAX];
	size_t len = rtu_build(frame, unit, pdu, n);
	uint8_t byte;
	uint32_t t;
	int got;

	k_usleep(SILENCE_US);
	rs485_flush();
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
	zsock_close(c->fd);
	c->fd = -1;
	c->len = 0;
}

/* TODO 12: queue.  Keep parsed requests of each client in a bounded queue of its own (size 4 or
 * 16): q_push adds one, q_next takes the next client's request in round-robin order between the
 * two clients, and a request that finds the queue full is answered at once with exception 0x06
 * without reaching the bus.  The starter serves one request at a time directly in this loop.
 */
/* Answers the first whole request of a client; false when there is none. */
static bool serve(struct client *c)
{
	struct mbap h;
	uint8_t pdu[ADU_MAX], out[ADU_MAX + 7];
	int total, got;

	if (c->fd < 0) {
		return false;
	}
	total = mbap_parse(c->buf, c->len, &h);
	if (total == 0) {
		return false;
	}
	if (total < 0) {
		drop(c);
		return false;
	}
	/* TODO 16: wrong headers.  An ADU with protocol id not 0 is skipped unanswered; a length of
	 * 0, 1 or above 254 closes only that connection (the starter's mbap_parse already returns
	 * negative for those lengths, but it reaches the same close for both clients' requests). */
	/* TODO 15: reserved units 248 to 255 answer exception 0x0A at once and never reach the bus. */
	if (h.proto == 0) {
		/* TODO 14: broadcast.  A write to unit id 0 goes on the bus once as a broadcast, gets
		 * no response and no reply to the client, and the bus rests at least 100 ms before
		 * the next frame. */
		got = transact(h.unit, c->buf + 7, total - 7, pdu);
		if (got <= 0) {
			pdu[0] = c->buf[7] | 0x80;
			pdu[1] = 0x0B; /* gateway target device failed to respond */
			got = 2;
		}
		if (!send_all(c->fd, out, mbap_build(out, &h, pdu, got))) {
			drop(c);
			return false;
		}
	}
	c->len -= total;
	memmove(c->buf, c->buf + total, c->len);
	return true;
}

/* TODO 13: stalls and closes.  A client that stops in the middle of a request must not hold
 * the other up: keep polling both, keep each client's partial request in its own buffer, and
 * on EOF or error close that socket, free its slot and clear its buffer so the next connection
 * is accepted and gets no old answer; flush a late reply before sending a new request.
 */
void gateway_run(void)
{
	struct sockaddr_in any = {.sin_family = AF_INET, .sin_port = htons(502),
				  .sin_addr.s_addr = htonl(INADDR_ANY)};
	struct zsock_pollfd fds[1 + CLIENTS];
	int server = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);

	if (server < 0 || zsock_bind(server, (struct sockaddr *)&any, sizeof(any)) < 0 ||
	    zsock_listen(server, CLIENTS) < 0) {
		return;
	}
	for (int i = 0; i < CLIENTS; i++) {
		clients[i].fd = -1;
	}
	for (;;) {
		bool served;

		fds[0] = (struct zsock_pollfd){.fd = server, .events = ZSOCK_POLLIN};
		for (int i = 0; i < CLIENTS; i++) {
			fds[1 + i] = (struct zsock_pollfd){.fd = clients[i].fd, .events = ZSOCK_POLLIN};
		}
		if (zsock_poll(fds, 1 + CLIENTS, -1) <= 0) {
			continue;
		}
		for (int i = 0; i < CLIENTS; i++) {
			struct client *c = &clients[i];

			if (c->fd >= 0 && fds[1 + i].revents != 0) {
				ssize_t n = zsock_recv(c->fd, c->buf + c->len, sizeof(c->buf) - c->len, 0);

				if (n <= 0) {
					drop(c);
				} else {
					c->len += n;
				}
			}
		}
		/* one request of each client in turn until none is whole */
		do {
			served = false;
			for (int i = 0; i < CLIENTS; i++) {
				served |= serve(&clients[i]);
			}
		} while (served);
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
			} else if (fd >= 0) {
				zsock_close(fd);
			}
		}
	}
}
