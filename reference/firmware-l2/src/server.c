/* The gate: one thread, one loop. Nothing in it waits for a client, so a client that does not
 * read costs the others nothing.
 */
#include <errno.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>

#include "sg.h"

#define LOOK_MS 10 /* far below the latency limit; a datagram or a client wakes poll earlier */
#define DATA_FRAME (3 + SG_DATA_LEN)
/* the middle of the window: as far from closing early as from closing late */
#define SILENT_MS ((SG_SILENT_MIN_US + SG_SILENT_MAX_US) / 2 / 1000)

struct client {
	int fd; /* -1: the slot is free */
	bool subscribed;
	uint8_t mask;
	struct sg_parser parser;
	struct sg_queue queue;
	/* the frame being sent: a send may take only a part, the rest must follow before
	 * anything else
	 */
	uint8_t frame[DATA_FRAME];
	size_t len;
	size_t sent;
	uint32_t lost;    /* records dropped since the last LOST frame */
	int64_t heard_ms; /* the client's last whole frame, or its connection */
};

static struct client clients[SG_MAX_CLIENTS];
/* one for the server: a sensor repeats a record whoever is connected */
static struct sg_filter filter;
static int udp_fd, tcp_fd;

static int open_port(int type, int proto, uint16_t port)
{
	struct sockaddr_in any = {
		.sin_family = AF_INET,
		.sin_port = htons(port),
		.sin_addr.s_addr = htonl(INADDR_ANY),
	};
	int fd = zsock_socket(AF_INET, type, proto);

	if (fd < 0 || zsock_bind(fd, (struct sockaddr *)&any, sizeof(any)) < 0) {
		return -1;
	}
	return fd;
}

int sg_start(void)
{
	for (size_t i = 0; i < SG_MAX_CLIENTS; i++) {
		clients[i].fd = -1;
	}
	udp_fd = open_port(SOCK_DGRAM, IPPROTO_UDP, SG_PORT_UDP);
	tcp_fd = open_port(SOCK_STREAM, IPPROTO_TCP, SG_PORT_TCP);
	if (udp_fd < 0 || tcp_fd < 0 || zsock_listen(tcp_fd, SG_MAX_CLIENTS) < 0) {
		return -1;
	}
	return 0;
}

/* the stack has few contexts: every connection that is over has to be closed */
static void close_client(struct client *c)
{
	(void)zsock_close(c->fd);
	c->fd = -1;
}

static void read_sensors(void)
{
	/* one byte more than a record, so that a longer datagram is seen to be longer */
	uint8_t raw[SG_RECORD_LEN + 1];
	struct sg_record r;
	ssize_t n;

	while ((n = zsock_recv(udp_fd, raw, sizeof(raw), ZSOCK_MSG_DONTWAIT)) >= 0) {
		if (!sg_check_datagram(raw, (size_t)n, &r) ||
		    sg_filter_seen(&filter, r.source, r.number)) {
			continue;
		}
		for (size_t i = 0; i < SG_MAX_CLIENTS; i++) {
			struct client *c = &clients[i];

			if (c->fd >= 0 && c->subscribed && (c->mask & (1u << (r.source - 1)))) {
				/* true: the oldest waiting record is gone */
				if (sg_queue_push(&c->queue, &r)) {
					c->lost++;
				}
			}
		}
	}
}

static void accept_client(void)
{
	int fd = zsock_accept(tcp_fd, NULL, NULL);
	int now = 1;

	if (fd < 0) {
		return;
	}
	for (size_t i = 0; i < SG_MAX_CLIENTS; i++) {
		struct client *c = &clients[i];

		if (c->fd < 0) {
			/* nothing of the slot's last client may remain */
			memset(c, 0, sizeof(*c));
			c->fd = fd;
			c->heard_ms = k_uptime_get();
			/* a frame is small and late if it waits for the one before to be acknowledged */
			(void)zsock_setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &now, sizeof(now));
			return;
		}
	}
	(void)zsock_close(fd); /* all slots taken */
}

static void read_client(struct client *c)
{
	uint8_t data[8]; /* with what the parser holds, never more frames than f takes */
	struct sg_frame f[4];
	ssize_t n;

	while ((n = zsock_recv(c->fd, data, sizeof(data), ZSOCK_MSG_DONTWAIT)) > 0) {
		int got = sg_parser_feed(&c->parser, data, (size_t)n, f, ARRAY_SIZE(f));

		for (int i = 0; i < got; i++) {
			/* the application's frames count, not what its TCP stack answers */
			c->heard_ms = k_uptime_get();
			if (f[i].type == SG_HELLO) {
				c->subscribed = true;
				c->mask = f[i].mask;
			}
		}
	}
	if (n == 0 || errno != EAGAIN) {
		close_client(c);
	}
}

/* the next frame into c->frame; false when nothing waits */
static bool next_frame(struct client *c)
{
	struct sg_record r;

	/* what was dropped was older than all that waits, so its count goes first */
	if (c->lost != 0) {
		sg_put_be16(c->frame, 5);
		c->frame[2] = SG_LOST;
		sg_put_be32(c->frame + 3, c->lost);
		c->len = 7;
		c->lost = 0;
	} else if (sg_queue_pop(&c->queue, &r)) {
		sg_put_be16(c->frame, 1 + SG_DATA_LEN);
		c->frame[2] = SG_DATA;
		memcpy(c->frame + 3, r.raw, SG_DATA_LEN);
		c->len = DATA_FRAME;
	} else {
		return false;
	}
	c->sent = 0;
	return true;
}

/* as much as the socket takes now; the rest stays for the next pass */
static void send_client(struct client *c)
{
	while (c->sent < c->len || next_frame(c)) {
		ssize_t n = zsock_send(c->fd, c->frame + c->sent, c->len - c->sent, ZSOCK_MSG_DONTWAIT);

		if (n < 0) {
			if (errno != EAGAIN) {
				close_client(c);
			}
			return;
		}
		c->sent += (size_t)n;
	}
}

void sg_serve(void)
{
	for (;;) {
		struct zsock_pollfd fds[2 + SG_MAX_CLIENTS] = {
			{.fd = udp_fd, .events = ZSOCK_POLLIN},
			{.fd = tcp_fd, .events = ZSOCK_POLLIN},
		};

		/* poll ignores a descriptor of -1, which is what a free slot has */
		for (size_t i = 0; i < SG_MAX_CLIENTS; i++) {
			fds[2 + i].fd = clients[i].fd;
			fds[2 + i].events = ZSOCK_POLLIN;
		}
		(void)zsock_poll(fds, ARRAY_SIZE(fds), LOOK_MS);

		read_sensors();
		if (fds[1].revents & ZSOCK_POLLIN) {
			accept_client();
		}
		for (size_t i = 0; i < SG_MAX_CLIENTS; i++) {
			struct client *c = &clients[i];

			if (c->fd >= 0) {
				read_client(c);
			}
			if (c->fd >= 0 && k_uptime_get() - c->heard_ms >= SILENT_MS) {
				close_client(c);
			}
		}
		for (size_t i = 0; i < SG_MAX_CLIENTS; i++) {
			if (clients[i].fd >= 0) {
				send_client(&clients[i]);
			}
		}
	}
}
