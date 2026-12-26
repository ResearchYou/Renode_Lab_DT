/* The gateway.  Starter: accepts ONE client and answers every request with exception 0x0B
 * (gateway target device failed to respond).  It never uses the RS-485 bus.  See the statement,
 * TODO 9 to TODO 11.
 */
#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>

#include <string.h>

#include "gateway.h"
#include "gw_bus.h"
#include "mbap.h"
#include "rtu.h"

#define CLIENTS 1
#define ADU_MAX 260

static struct client {
	int fd;
	size_t len;
	uint8_t buf[2 * ADU_MAX];
} clients[CLIENTS];

static uint16_t be16(const uint8_t *p)
{
	return (uint16_t)((p[0] << 8) | p[1]);
}

/* The starter's own framing, so that it answers even while mbap.c is still a stub. */
static int mb_parse(const uint8_t *buf, size_t n, uint16_t *tid, uint16_t *proto, uint8_t *unit,
		    int *total)
{
	if (n < 6) {
		return 0;
	}
	uint16_t len = be16(buf + 4);

	if (len < 2 || len > 254) {
		return -1;
	}
	if (n < 6u + len) {
		return 0;
	}
	*tid = be16(buf);
	*proto = be16(buf + 2);
	*unit = buf[6];
	*total = 6 + len;
	return 1;
}

static size_t mb_build(uint8_t *out, uint16_t tid, uint8_t unit, const uint8_t *pdu, size_t n)
{
	out[0] = tid >> 8;
	out[1] = tid & 0xFF;
	out[2] = 0;
	out[3] = 0;
	out[4] = (n + 1) >> 8;
	out[5] = (n + 1) & 0xFF;
	out[6] = unit;
	memcpy(out + 7, pdu, n);
	return 7 + n;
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

/* TODO 9: send one RTU request and receive its reply.  Wait 2.5 ms of bus silence, flush
 * stale receive bytes with rs485_flush, build the frame with rtu_build, send it with
 * rs485_send, read the reply with rtu_rx_byte and rtu_rx_done (timeout 300 ms), and check it
 * with rtu_check; copy the reply PDU into reply and return its length, negative on failure.
 */
static int transact(uint8_t unit, const uint8_t *pdu, size_t n, uint8_t *reply)
{
	(void)unit;
	(void)pdu;
	(void)n;
	(void)reply;
	return -1;
}

/* TODO 10: send an exception response to the client: function | 0x80 and code, with the
 * request's transaction id and unit id.  The starter only sends 0x0B for every request;
 * forward a device's exception PDU unchanged and use 0x0B only when no usable reply came.
 */
static bool answer_exception(int fd, uint16_t tid, uint8_t unit, uint8_t function, uint8_t code)
{
	uint8_t pdu[2] = {(uint8_t)(function | 0x80), code};
	uint8_t out[16];

	return send_all(fd, out, mb_build(out, tid, unit, pdu, sizeof(pdu)));
}

static bool serve(struct client *c)
{
	uint16_t tid, proto;
	uint8_t unit;
	int total, got;
	uint8_t pdu[ADU_MAX], out[ADU_MAX + 7];

	if (c->fd < 0) {
		return false;
	}
	int rc = mb_parse(c->buf, c->len, &tid, &proto, &unit, &total);

	if (rc == 0) {
		return false;
	}
	if (rc < 0) {
		drop(c);
		return false;
	}
	if (proto == 0) {
		got = transact(unit, c->buf + 7, (size_t)total - 7, pdu);
		if (got <= 0) {
			if (!answer_exception(c->fd, tid, unit, c->buf[7], 0x0B)) {
				drop(c);
				return false;
			}
		} else if (!send_all(c->fd, out, mb_build(out, tid, unit, pdu, (size_t)got))) {
			drop(c);
			return false;
		}
	}
	c->len -= total;
	memmove(c->buf, c->buf + total, c->len);
	return true;
}

/* TODO 11: serve TWO clients at once: poll the listener and both client sockets in one loop,
 * keep a receive buffer per client, and answer every request on the connection that sent it
 * (the starter has one client slot and never touches the bus).
 */
void gateway_run(void)
{
	struct sockaddr_in any = {.sin_family = AF_INET, .sin_port = htons(502),
				  .sin_addr.s_addr = htonl(INADDR_ANY)};
	struct zsock_pollfd fds[1 + CLIENTS];
	int server = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);

	if (server < 0 || zsock_bind(server, (struct sockaddr *)&any, sizeof(any)) < 0 ||
	    zsock_listen(server, 1) < 0) {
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
