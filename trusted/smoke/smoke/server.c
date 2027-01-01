/* Build smoke (not the course reference): one loop on zsock_poll, non-blocking sends, a queue of
 * 16 per client, drop oldest, LOST counted and sent before the next DATA.
 *
 * Rows (one macro each, trusted/tools/run_cluster.sh):
 *   SG_MASK_IGNORED  SG_DUP_RESET_RECONNECT  SG_PARSER_ONE_FRAME  SG_LOOK_US=n  SG_CLIENTS_FIRST
 *   SG_BLOCKING_ONE_LOOP  SG_SHORT_AS_ALL  SG_LOST_COUNT_WRONG  SG_SILENT_KEEPALIVE  SG_SERVE_FIFTH
 * Diagnosis only: SG_READ_AT_ACCEPT reads a new client in the look that accepts it.
 */
#include <errno.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/printk.h>

#include "sg.h"

#define SLOTS 5
#ifdef SG_SERVE_FIFTH
#define LIMIT 5
#else
#define LIMIT SG_MAX_CLIENTS
#endif
#define SILENT_MS 3500

struct client {
	int fd; /* -1: free */
	uint8_t mask;
	int64_t last_frame_ms;
	struct sg_parser parser;
	struct sg_queue queue;
	uint32_t lost;
	uint8_t out[3 + SG_DATA_LEN];
	int len, off; /* the frame in flight */
};

static struct client clients[SLOTS];
static struct sg_filter filter;
static int udp_fd, listen_fd;

static void drop_client(struct client *c)
{
	(void)zsock_close(c->fd);
	c->fd = -1;
}

static int bind_any(int fd, uint16_t port)
{
	struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(port),
				.sin_addr.s_addr = htonl(INADDR_ANY)};

	return zsock_bind(fd, (struct sockaddr *)&a, sizeof(a));
}

int sg_start(void)
{
	for (int i = 0; i < SLOTS; i++) {
		clients[i].fd = -1;
	}
	udp_fd = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	listen_fd = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	if (udp_fd < 0 || listen_fd < 0 || bind_any(udp_fd, SG_PORT_UDP) < 0 ||
	    bind_any(listen_fd, SG_PORT_TCP) < 0 || zsock_listen(listen_fd, SG_MAX_CLIENTS) < 0) {
		printk("SG start failed errno=%d\n", errno);
		return -1;
	}
	printk("SG listening\n");
	return 0;
}

static void read_client(struct client *c);

static void accept_client(void)
{
	int fd = zsock_accept(listen_fd, NULL, NULL);
	struct client *free_slot = NULL;
	int used = 0, one = 1;

	if (fd < 0) {
		return;
	}
	for (int i = 0; i < SLOTS; i++) {
		if (clients[i].fd >= 0) {
			used++;
		} else if (free_slot == NULL) {
			free_slot = &clients[i];
		}
	}
	if (used >= LIMIT || free_slot == NULL) {
		(void)zsock_close(fd);
		return;
	}
	memset(free_slot, 0, sizeof(*free_slot));
	free_slot->fd = fd;
	free_slot->last_frame_ms = k_uptime_get();
	(void)zsock_setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
#ifdef SG_DUP_RESET_RECONNECT
	memset(&filter, 0, sizeof(filter));
#endif
#ifdef SG_READ_AT_ACCEPT
	read_client(free_slot);
#endif
}

static void take_frame(struct client *c, uint8_t type, const uint8_t *body, size_t n)
{
	if (type == SG_HELLO && n == 1) {
		c->mask = body[0];
		c->last_frame_ms = k_uptime_get();
	} else if (type == SG_PING && n == 0) {
		c->last_frame_ms = k_uptime_get();
	}
}

static void read_client(struct client *c)
{
	uint8_t data[64];
	int n;

	while ((n = zsock_recv(c->fd, data, sizeof(data), ZSOCK_MSG_DONTWAIT)) > 0) {
#ifdef SG_PARSER_ONE_FRAME
		if (n >= 3 && n >= 2 + sys_get_be16(data)) {
			take_frame(c, data[2], data + 3, sys_get_be16(data) - 1);
		}
#else
		struct sg_frame f[4];
		int got;

		/* at most 8 bytes a feed: never more frames than f holds */
		for (int at = 0; at < n; at += 8) {
			got = sg_parser_feed(&c->parser, data + at, MIN(8, n - at), f, ARRAY_SIZE(f));
			for (int i = 0; i < got; i++) {
				take_frame(c, f[i].type, f[i].body, f[i].body_len);
			}
		}
#endif
	}
	if (n == 0 || (errno != EAGAIN && errno != EWOULDBLOCK)) {
		drop_client(c);
	}
}

static bool wants(const struct client *c, uint8_t source)
{
#ifdef SG_MASK_IGNORED
	ARG_UNUSED(c);
	ARG_UNUSED(source);
	return true;
#else
	return (c->mask & (1u << (source - 1))) != 0;
#endif
}

static int data_frame(uint8_t *out, const struct sg_record *r)
{
	sys_put_be16(1 + SG_DATA_LEN, out);
	out[2] = SG_DATA;
	memcpy(out + 3, r->raw, SG_DATA_LEN);
	return 3 + SG_DATA_LEN;
}

static void take_datagram(const struct sg_record *r)
{
	for (int i = 0; i < SLOTS; i++) {
		struct client *c = &clients[i];

		if (c->fd < 0 || !wants(c, r->source)) {
			continue;
		}
#ifdef SG_BLOCKING_ONE_LOOP
		uint8_t out[3 + SG_DATA_LEN];
		int len = data_frame(out, r);

		for (int off = 0, ret; off < len; off += ret) {
			ret = zsock_send(c->fd, out + off, len - off, 0);
			if (ret <= 0) {
				drop_client(c);
				break;
			}
		}
#else
		bool dropped;

		(void)sg_queue_push(&c->queue, r, &dropped);
		if (dropped) {
#ifdef SG_LOST_COUNT_WRONG
			c->lost += 2;
#else
			c->lost += 1;
#endif
		}
#endif
	}
}

static void read_sensors(void)
{
	uint8_t raw[64];
	struct sg_record r;
	int n;

	while ((n = zsock_recvfrom(udp_fd, raw, sizeof(raw), ZSOCK_MSG_DONTWAIT, NULL, NULL)) >= 0) {
		if (sg_check_datagram(raw, (size_t)n, &r, NULL) &&
		    sg_filter_seen(&filter, r.source, r.number)) {
			take_datagram(&r);
		}
	}
}

static void send_client(struct client *c)
{
	struct sg_record r;

	for (;;) {
		if (c->len == 0) {
			if (c->lost != 0) {
				sys_put_be16(5, c->out);
				c->out[2] = SG_LOST;
				sys_put_be32(c->lost, c->out + 3);
				c->len = 7;
				c->lost = 0;
			} else if (sg_queue_pop(&c->queue, &r)) {
				c->len = data_frame(c->out, &r);
			} else {
				return;
			}
			c->off = 0;
		}
		int ret = zsock_send(c->fd, c->out + c->off, c->len - c->off, ZSOCK_MSG_DONTWAIT);

		if (ret < 0) {
			if (errno != EAGAIN && errno != EWOULDBLOCK) {
				drop_client(c);
			}
			return;
		}
#ifdef SG_SHORT_AS_ALL
		c->len = 0;
#else
		c->off += ret;
		if (c->off == c->len) {
			c->len = 0;
		}
#endif
	}
}

void sg_loop_or_threads(void)
{
	for (;;) {
		struct zsock_pollfd fds[2 + SLOTS];
		struct client *who[2 + SLOTS];
		int n = 2, timeout = 50;

		fds[0] = (struct zsock_pollfd){.fd = udp_fd, .events = ZSOCK_POLLIN};
		fds[1] = (struct zsock_pollfd){.fd = listen_fd, .events = ZSOCK_POLLIN};
		for (int i = 0; i < SLOTS; i++) {
			struct client *c = &clients[i];

			if (c->fd < 0) {
				continue;
			}
			fds[n] = (struct zsock_pollfd){.fd = c->fd, .events = ZSOCK_POLLIN};
			if (c->len != 0 || c->lost != 0 || c->queue.count != 0) {
				fds[n].events |= ZSOCK_POLLOUT;
			}
			who[n++] = c;
		}
#ifdef SG_LOOK_US
		k_usleep(SG_LOOK_US);
		timeout = 0;
#endif
		if (zsock_poll(fds, n, timeout) > 0) {
#ifndef SG_CLIENTS_FIRST
			if (fds[0].revents & ZSOCK_POLLIN) {
				read_sensors();
			}
#endif
			for (int k = 2; k < n; k++) {
				if (who[k]->fd >= 0 &&
				    (fds[k].revents & (ZSOCK_POLLIN | ZSOCK_POLLHUP | ZSOCK_POLLERR))) {
					read_client(who[k]);
				}
			}
			if (fds[1].revents & ZSOCK_POLLIN) {
				/* every connection that is waiting, not one a look */
				do {
					accept_client();
				} while (zsock_poll(&fds[1], 1, 0) > 0);
			}
#ifdef SG_CLIENTS_FIRST
			if (fds[0].revents & ZSOCK_POLLIN) {
				read_sensors();
			}
#endif
		}
		for (int i = 0; i < SLOTS; i++) {
			struct client *c = &clients[i];

#ifndef SG_SILENT_KEEPALIVE
			if (c->fd >= 0 && k_uptime_get() - c->last_frame_ms >= SILENT_MS) {
				drop_client(c);
			}
#endif
			if (c->fd >= 0) {
				send_client(c);
			}
		}
	}
}
