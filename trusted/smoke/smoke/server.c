/* Build smoke (not the course reference): one loop on zsock_poll, non-blocking sends, a queue of
 * 16 per client, drop oldest, LOST counted and sent before the next DATA.
 *
 * Rows (one macro each, trusted/tools/run_cluster.sh):
 *   SG_MASK_IGNORED  SG_DUP_RESET_RECONNECT  SG_PARSER_ONE_FRAME  SG_LOOK_US=n  SG_CLIENTS_FIRST
 *   SG_BLOCKING_ONE_LOOP  SG_SHORT_AS_ALL  SG_LOST_COUNT_WRONG  SG_SILENT_KEEPALIVE  SG_SERVE_FIFTH
 *   SG_SUBSCRIBED_BEFORE_HELLO  SG_DEPTH_64  SG_LATE_SEND_US=n (with SG_LOOK_US)
 *   SG_THREADS: one sending thread a client, the loop goes on reading. It sends with
 *   MSG_DONTWAIT and sleeps 10 ms on EAGAIN, or blocks (SG_SEND_BLOCK), or blocks for at most
 *   SG_SEND_TIMEO_MS=n. On EAGAIN or ENOBUFS it goes on with the same bytes.
 *   A descriptor with a thread is closed by that thread alone, and its slot is free only then:
 *   no thread is left sending on a number a new client was given.
 * Diagnosis only: SG_READ_AT_ACCEPT reads a new client in the look that accepts it.
 * Runs that a server could make void itself (sg08):
 *   SG_NET_LATE_MS=n  the interface is down from sg_start until n ms after boot.
 *   SG_PACED_FLOOD    from 2 s on, for 2 s: 9 UDP datagrams of 32 bytes a millisecond to a
 *                     port of the other board that nobody listens on.
 *   SG_RAW_BAD=k      once at 2 s one broken Ethernet frame, through the driver's send (the
 *                     L2 under net_if_queue_tx would put its own header in front): 1 IPv4
 *                     length beyond the frame, 2 UDP length 0, 3 TCP data offset 15 in 60
 *                     bytes, 4 EtherType 0x0800 and nothing behind.
 */
#include <errno.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>

#include "sg.h"

#ifdef SG_NET_LATE_MS
#include <zephyr/net/net_if.h>
#endif

#ifdef SG_PACED_FLOOD
#define FLOOD_STACK 2048
static K_THREAD_STACK_DEFINE(flood_stack, FLOOD_STACK);
static struct k_thread flood_thread;

static void flood(void *unused1, void *unused2, void *unused3)
{
	struct sockaddr_in to = {.sin_family = AF_INET, .sin_port = htons(7777)};
	static const uint8_t data[32];
	int fd = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	int64_t start = k_uptime_ticks();

	ARG_UNUSED(unused1);
	ARG_UNUSED(unused2);
	ARG_UNUSED(unused3);
	(void)net_addr_pton(AF_INET, "10.0.0.1", &to.sin_addr);
	/* a tick is 0.5 ms: 4 and 5 datagrams in turn, for 4000 ticks */
	for (int tick = 0; tick < 4000; tick++) {
		for (int i = 0; i < 4 + (tick & 1); i++) {
			(void)zsock_sendto(fd, data, sizeof(data), ZSOCK_MSG_DONTWAIT,
					   (struct sockaddr *)&to, sizeof(to));
		}
		k_sleep(K_TIMEOUT_ABS_TICKS(start + tick + 1));
	}
	(void)zsock_close(fd);
}
#endif

#ifdef SG_RAW_BAD
#include <zephyr/net/ethernet.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/net_pkt.h>

#define RAW_STACK 2048
static K_THREAD_STACK_DEFINE(raw_stack, RAW_STACK);
static struct k_thread raw_thread;

static void raw_bad(void *unused1, void *unused2, void *unused3)
{
	static const uint8_t ends[8] = {10, 0, 0, 2, 10, 0, 0, 1};
	struct net_if *iface = net_if_get_default();
	const struct device *dev = net_if_get_device(iface);
	const struct ethernet_api *api = dev->api;
	uint8_t f[60] = {0};
	uint8_t *ip = f + 14, *l4 = f + 34;
	size_t len = SG_RAW_BAD == 4 ? 14 : sizeof(f);
	uint32_t sum = 0;
	struct net_pkt *pkt;
	int rc = -1;

	ARG_UNUSED(unused1);
	ARG_UNUSED(unused2);
	ARG_UNUSED(unused3);
	memset(f, 0xff, 6);
	memcpy(f + 6, net_if_get_link_addr(iface)->addr, 6);
	sg_put_be16(f + 12, 0x0800);
	ip[0] = 0x45;
	sg_put_be16(ip + 2, SG_RAW_BAD == 1 ? 1000 : SG_RAW_BAD == 2 ? 28 : 46);
	ip[8] = 64;
	ip[9] = SG_RAW_BAD == 3 ? 6 : 17;
	memcpy(ip + 12, ends, sizeof(ends));
	for (int i = 0; i < 20; i += 2) {
		sum += sg_get_be16(ip + i);
	}
	sum = (sum & 0xffff) + (sum >> 16);
	sg_put_be16(ip + 10, (uint16_t)~(sum + (sum >> 16)));
	sg_put_be16(l4, 1234);
	sg_put_be16(l4 + 2, 7777);
	if (SG_RAW_BAD == 1) {
		sg_put_be16(l4 + 4, 980);
	}
	if (SG_RAW_BAD == 3) {
		l4[12] = 0xf0;
		l4[13] = 0x10;
	}
	pkt = net_pkt_alloc_with_buffer(iface, len, AF_UNSPEC, 0, K_MSEC(100));
	if (pkt != NULL && net_pkt_write(pkt, f, len) == 0) {
		net_pkt_cursor_init(pkt);
		rc = api->send(dev, pkt);
	}
	if (pkt != NULL) {
		net_pkt_unref(pkt);
	}
	printk("SG raw %d len=%d rc=%d\n", SG_RAW_BAD, (int)len, rc);
}
#endif

#define SLOTS 5
#ifdef SG_SERVE_FIFTH
#define LIMIT 5
#else
#define LIMIT SG_MAX_CLIENTS
#endif
#define SILENT_MS 3500

#ifdef SG_DEPTH_64
#define DEPTH 64
struct queue64 {
	struct sg_record r[DEPTH];
	unsigned int head;
	unsigned int count;
};
#define QUEUE struct queue64
#else
#define QUEUE struct sg_queue
#endif

#ifdef SG_THREADS
/* guards, of every client: its queue, its lost count, its dead mark, and fd going to -1 */
static K_MUTEX_DEFINE(lock);
#define LOCK() (void)k_mutex_lock(&lock, K_FOREVER)
#define UNLOCK() (void)k_mutex_unlock(&lock)
#define SEND_STACK 3072
static K_THREAD_STACK_ARRAY_DEFINE(send_stacks, SLOTS, SEND_STACK);
static struct k_thread send_threads[SLOTS];
#else
#define LOCK()
#define UNLOCK()
#endif

struct client {
	int fd; /* -1: free */
	uint8_t mask;
	int64_t last_frame_ms;
	struct sg_parser parser;
	QUEUE queue;
	uint32_t lost;
	uint8_t out[3 + SG_DATA_LEN];
	int len, off; /* the frame in flight */
	bool dead;    /* threads: to be closed by its sender */
	struct k_sem wake; /* last: kept when the slot is cleared */
};

static struct client clients[SLOTS];
static struct sg_filter filter;
static int udp_fd, listen_fd;

static bool live(const struct client *c)
{
	return c->fd >= 0 && !c->dead;
}

static void drop_client(struct client *c)
{
#ifdef SG_THREADS
	LOCK();
	c->dead = true;
	UNLOCK();
	k_sem_give(&c->wake);
#else
	(void)zsock_close(c->fd);
	c->fd = -1;
#endif
}

static void queue_push(QUEUE *q, const struct sg_record *r, bool *dropped)
{
#ifdef SG_DEPTH_64
	*dropped = q->count == DEPTH;
	if (*dropped) {
		q->head = (q->head + 1) % DEPTH;
		q->count--;
	}
	q->r[(q->head + q->count++) % DEPTH] = *r;
#else
	*dropped = sg_queue_push(q, r);
#endif
}

static bool queue_pop(QUEUE *q, struct sg_record *r)
{
#ifdef SG_DEPTH_64
	if (q->count == 0) {
		return false;
	}
	*r = q->r[q->head];
	q->head = (q->head + 1) % DEPTH;
	q->count--;
	return true;
#else
	return sg_queue_pop(q, r);
#endif
}

static int bind_any(int fd, uint16_t port)
{
	struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(port),
				.sin_addr.s_addr = htonl(INADDR_ANY)};

	return zsock_bind(fd, (struct sockaddr *)&a, sizeof(a));
}

#ifdef SG_THREADS
static void sender(void *slot, void *unused2, void *unused3);
#endif

int sg_start(void)
{
#ifdef SG_NET_LATE_MS
	(void)net_if_down(net_if_get_default());
	k_sleep(K_TIMEOUT_ABS_MS(SG_NET_LATE_MS));
	(void)net_if_up(net_if_get_default());
#endif
#ifdef SG_PACED_FLOOD
	k_thread_create(&flood_thread, flood_stack, FLOOD_STACK, flood, NULL, NULL, NULL, 5, 0,
			K_TIMEOUT_ABS_MS(2000));
#endif
#ifdef SG_RAW_BAD
	k_thread_create(&raw_thread, raw_stack, RAW_STACK, raw_bad, NULL, NULL, NULL, 5, 0,
			K_TIMEOUT_ABS_MS(2000));
#endif
	for (int i = 0; i < SLOTS; i++) {
		clients[i].fd = -1;
		k_sem_init(&clients[i].wake, 0, 1);
#ifdef SG_THREADS
		k_thread_create(&send_threads[i], send_stacks[i], SEND_STACK, sender, &clients[i],
				NULL, NULL, 5, 0, K_NO_WAIT);
#endif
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
		if (live(&clients[i])) {
			used++;
		} else if (clients[i].fd < 0 && free_slot == NULL) {
			free_slot = &clients[i];
		}
	}
	if (used >= LIMIT || free_slot == NULL) {
		(void)zsock_close(fd);
		return;
	}
	memset(free_slot, 0, offsetof(struct client, wake));
#ifdef SG_SUBSCRIBED_BEFORE_HELLO
	free_slot->mask = 0x0F;
#endif
#ifdef SG_SEND_TIMEO_MS
	struct zsock_timeval tv = {.tv_sec = 0, .tv_usec = SG_SEND_TIMEO_MS * 1000};

	if (zsock_setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv)) < 0) {
		printk("SG no SO_SNDTIMEO errno=%d\n", errno);
	}
#endif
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

static void take_frame(struct client *c, uint8_t type, uint8_t mask)
{
	if (type == SG_HELLO) {
		c->mask = mask;
		c->last_frame_ms = k_uptime_get();
	} else if (type == SG_PING) {
		c->last_frame_ms = k_uptime_get();
	}
}

static void read_client(struct client *c)
{
	uint8_t data[64];
	int n;

	while (live(c) && (n = zsock_recv(c->fd, data, sizeof(data), ZSOCK_MSG_DONTWAIT)) > 0) {
#ifdef SG_PARSER_ONE_FRAME
		if (n >= 3 && n >= 2 + sg_get_be16(data)) {
			take_frame(c, data[2], data[3]);
		}
#else
		struct sg_frame f[4];
		int got;

		/* at most 8 bytes a feed: never more frames than f holds */
		for (int at = 0; at < n; at += 8) {
			got = sg_parser_feed(&c->parser, data + at, MIN(8, n - at), f, ARRAY_SIZE(f));
			for (int i = 0; i < got; i++) {
				take_frame(c, f[i].type, f[i].mask);
			}
		}
#endif
	}
	if (live(c) && (n == 0 || (errno != EAGAIN && errno != EWOULDBLOCK))) {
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
	sg_put_be16(out, 1 + SG_DATA_LEN);
	out[2] = SG_DATA;
	memcpy(out + 3, r->raw, SG_DATA_LEN);
	return 3 + SG_DATA_LEN;
}

static void take_datagram(const struct sg_record *r)
{
	for (int i = 0; i < SLOTS; i++) {
		struct client *c = &clients[i];

		if (!live(c) || !wants(c, r->source)) {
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

		LOCK();
		queue_push(&c->queue, r, &dropped);
		if (dropped) {
#ifdef SG_LOST_COUNT_WRONG
			c->lost += 2;
#else
			c->lost += 1;
#endif
		}
		UNLOCK();
#ifdef SG_THREADS
		k_sem_give(&c->wake);
#endif
#endif
	}
}

/* whether any datagram was read */
static bool read_sensors(void)
{
	uint8_t raw[64];
	struct sg_record r;
	bool any = false;
	int n;

	while ((n = zsock_recvfrom(udp_fd, raw, sizeof(raw), ZSOCK_MSG_DONTWAIT, NULL, NULL)) >= 0) {
		any = true;
		if (sg_check_datagram(raw, (size_t)n, &r) &&
		    !sg_filter_seen(&filter, r.source, r.number)) {
			take_datagram(&r);
		}
	}
	return any;
}

/* the next frame into c->out: a LOST that is owed, else the oldest waiting record */
static bool next_frame(struct client *c)
{
	struct sg_record r;

	if (c->lost != 0) {
		sg_put_be16(c->out, 5);
		c->out[2] = SG_LOST;
		sg_put_be32(c->out + 3, c->lost);
		c->len = 7;
		c->lost = 0;
	} else if (queue_pop(&c->queue, &r)) {
		c->len = data_frame(c->out, &r);
	} else {
		return false;
	}
	c->off = 0;
	return true;
}

#ifdef SG_THREADS
#ifdef SG_SEND_BLOCK
#define SEND_FLAGS 0
#elif defined(SG_SEND_TIMEO_MS)
#define SEND_FLAGS 0
#else
#define SEND_FLAGS ZSOCK_MSG_DONTWAIT
#endif

static void send_frame(struct client *c)
{
	while (!c->dead && c->off < c->len) {
		int ret = zsock_send(c->fd, c->out + c->off, c->len - c->off, SEND_FLAGS);

		if (ret > 0) {
			c->off += ret;
		} else if (ret < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == ENOBUFS)) {
#if !defined(SG_SEND_BLOCK) && !defined(SG_SEND_TIMEO_MS)
			k_msleep(10);
#endif
		} else {
			LOCK();
			c->dead = true;
			UNLOCK();
		}
	}
}

static void sender(void *slot, void *unused2, void *unused3)
{
	struct client *c = slot;

	ARG_UNUSED(unused2);
	ARG_UNUSED(unused3);
	for (;;) {
		(void)k_sem_take(&c->wake, K_FOREVER);
		for (;;) {
			bool have = false;

			LOCK();
			if (c->fd >= 0 && c->dead) {
				(void)zsock_close(c->fd);
				c->fd = -1;
			} else if (c->fd >= 0) {
				have = next_frame(c);
			}
			UNLOCK();
			if (!have) {
				break;
			}
			send_frame(c);
		}
	}
}
#else
static void send_client(struct client *c)
{
	for (;;) {
		if (c->len == 0 && !next_frame(c)) {
			return;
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
#endif /* !SG_THREADS */

void sg_serve(void)
{
	int spent_us = 0; /* of the look's period, by a late send */
	bool read_any;

	ARG_UNUSED(spent_us);
	for (;;) {
		struct zsock_pollfd fds[2 + SLOTS];
		struct client *who[2 + SLOTS];
		int n = 2, timeout = 50;

		fds[0] = (struct zsock_pollfd){.fd = udp_fd, .events = ZSOCK_POLLIN};
		fds[1] = (struct zsock_pollfd){.fd = listen_fd, .events = ZSOCK_POLLIN};
		for (int i = 0; i < SLOTS; i++) {
			struct client *c = &clients[i];

			if (!live(c)) {
				continue;
			}
			fds[n] = (struct zsock_pollfd){.fd = c->fd, .events = ZSOCK_POLLIN};
#ifndef SG_THREADS
			if (c->len != 0 || c->lost != 0 || c->queue.count != 0) {
				fds[n].events |= ZSOCK_POLLOUT;
			}
#endif
			who[n++] = c;
		}
		read_any = false;
#ifdef SG_LOOK_US
		k_usleep(SG_LOOK_US - spent_us);
		spent_us = 0;
		timeout = 0;
#endif
		if (zsock_poll(fds, n, timeout) > 0) {
#ifndef SG_CLIENTS_FIRST
			if (fds[0].revents & ZSOCK_POLLIN) {
				read_any = read_sensors();
			}
#endif
			for (int k = 2; k < n; k++) {
				if (live(who[k]) &&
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
				read_any = read_sensors();
			}
#endif
		}
#ifdef SG_LATE_SEND_US
		if (read_any) {
			k_usleep(SG_LATE_SEND_US);
			spent_us = SG_LATE_SEND_US;
		}
#else
		ARG_UNUSED(read_any);
#endif
		for (int i = 0; i < SLOTS; i++) {
			struct client *c = &clients[i];

#ifndef SG_SILENT_KEEPALIVE
			if (live(c) && k_uptime_get() - c->last_frame_ms >= SILENT_MS) {
				drop_client(c);
			}
#endif
#ifndef SG_THREADS
			if (c->fd >= 0) {
				send_client(c);
			}
#endif
		}
	}
}
