/* StreamGate board S: UDP sensor receiver, 48-byte records, TCP server to clients.
 *
 * SG_DESIGN: 0 = D-poll (one thread, poll, non-blocking, bounded per-client queue, drop-oldest)
 *            1 = D-thread (sensor thread + one blocking-send thread per client, bounded queue)
 *            2 = W-block (one thread, blocking send to each client in turn)
 *            3 = W-short (D-poll that treats a short send as the whole record)
 */
#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/net_ip.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>

#include <errno.h>
#include <string.h>

#include "record.h"

#ifndef SG_DESIGN
#define SG_DESIGN 0
#endif
#ifndef SG_KEEP_DEAD
#define SG_KEEP_DEAD 0
#endif
#ifndef SG_KEEPALIVE
#define SG_KEEPALIVE 0
#endif

#define D_POLL 0
#define D_THREAD 1
#define W_BLOCK 2
#define W_SHORT 3

#ifndef SG_QDEPTH
#define SG_QDEPTH 16
#endif
#define MAX_CLIENTS 4
#define SERVER_PORT 502
#define SENSOR_PORT 5000

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static uint64_t now_us64(void)
{
	return k_cyc_to_us_floor64(k_cycle_get_64());
}

struct client {
	int fd;
	int used;
	uint32_t gen;
	uint8_t q[SG_QDEPTH][SG_RECORD_LEN];
	int head, count, tx_off;
	uint32_t accepted_bytes;
	uint32_t accepted_calls;
	uint32_t sent_records;
	uint32_t sent_bytes;
	uint32_t eagain;
	uint32_t short_ev;
	uint32_t drops;
	uint32_t errs;
	uint32_t first_eagain_logged;
	uint32_t short_logged;
	uint32_t drop_logged;
#if SG_DESIGN == D_THREAD
	struct k_sem sem;
	struct k_mutex lock;
#endif
};

static struct client clients[MAX_CLIENTS];
static uint32_t gen_counter;
static uint32_t leaked_fds;

static void q_lock(struct client *c)
{
#if SG_DESIGN == D_THREAD
	k_mutex_lock(&c->lock, K_FOREVER);
#else
	ARG_UNUSED(c);
#endif
}

static void q_unlock(struct client *c)
{
#if SG_DESIGN == D_THREAD
	k_mutex_unlock(&c->lock);
#else
	ARG_UNUSED(c);
#endif
}

/* Returns the sequence number of the record dropped (0 if nothing dropped). */
static uint32_t enqueue_rec(struct client *c, const uint8_t *rec)
{
	uint32_t dropped = 0;
	int idx;

	q_lock(c);
	if (c->count == SG_QDEPTH) {
		if (c->tx_off == 0) {
			dropped = sg_seq(c->q[c->head]);
			c->head = (c->head + 1) % SG_QDEPTH;
			c->count--;
			c->drops++;
		} else {
			/* head is partially sent: keep it and drop the newcomer */
			c->drops++;
			q_unlock(c);
			return sg_seq(rec);
		}
	}
	idx = (c->head + c->count) % SG_QDEPTH;
	memcpy(c->q[idx], rec, SG_RECORD_LEN);
	c->count++;
	q_unlock(c);
	return dropped;
}

static void close_client(struct client *c, const char *reason)
{
	uint32_t t = now_us();

	printk("%u S CLOSE c=%d gen=%u reason=%s accepted_bytes=%u drops=%u short=%u eagain=%u\n",
	       t, (int)(c - clients), c->gen, reason, c->accepted_bytes, c->drops, c->short_ev,
	       c->eagain);
#if SG_KEEP_DEAD
	printk("%u S LEAK c=%d gen=%u fd=%d\n", t, (int)(c - clients), c->gen, c->fd);
	leaked_fds++;
	c->fd = -1;
	c->used = 0;
#else
	if (c->fd >= 0) {
		zsock_close(c->fd);
	}
	c->fd = -1;
	c->used = 0;
#endif
	c->head = 0;
	c->count = 0;
	c->tx_off = 0;
}

#if SG_KEEPALIVE
#ifdef ZSOCK_SOL_SOCKET
#define SG_SOL_LEVEL ZSOCK_SOL_SOCKET
#elif defined(SOL_SOCKET)
#define SG_SOL_LEVEL SOL_SOCKET
#else
#define SG_SOL_LEVEL 1
#endif
#endif

static void set_keepalive(int cfd, int slot, uint32_t gen)
{
#if SG_KEEPALIVE
	int on = 1, idle = 1, intvl = 1, cnt = 3;
	int rc_ka = -999, rc_idle = -999, rc_intvl = -999, rc_cnt = -999;

#ifdef ZSOCK_SO_KEEPALIVE
	rc_ka = zsock_setsockopt(cfd, SG_SOL_LEVEL, ZSOCK_SO_KEEPALIVE, &on, sizeof(on));
#else
	rc_ka = -1000;
#endif
#ifdef ZSOCK_TCP_KEEPIDLE
	rc_idle = zsock_setsockopt(cfd, IPPROTO_TCP, ZSOCK_TCP_KEEPIDLE, &idle, sizeof(idle));
#else
	rc_idle = -1000;
#endif
#ifdef ZSOCK_TCP_KEEPINTVL
	rc_intvl = zsock_setsockopt(cfd, IPPROTO_TCP, ZSOCK_TCP_KEEPINTVL, &intvl, sizeof(intvl));
#else
	rc_intvl = -1000;
#endif
#ifdef ZSOCK_TCP_KEEPCNT
	rc_cnt = zsock_setsockopt(cfd, IPPROTO_TCP, ZSOCK_TCP_KEEPCNT, &cnt, sizeof(cnt));
#else
	rc_cnt = -1000;
#endif
	printk("%u S SETSOCK c=%d gen=%u ka=%d idle=%d intvl=%d cnt=%d errno=%d\n",
	       now_us(), slot, gen, rc_ka, rc_idle, rc_intvl, rc_cnt, errno);
#else
	ARG_UNUSED(cfd);
	ARG_UNUSED(slot);
	ARG_UNUSED(gen);
#endif
}

static int listen_ready(int listen_fd)
{
	struct zsock_pollfd p = {.fd = listen_fd, .events = ZSOCK_POLLIN};

	if (zsock_poll(&p, 1, 0) <= 0) {
		return 0;
	}
	return (p.revents & ZSOCK_POLLIN) != 0;
}

static struct client *accept_one(int listen_fd)
{
	int cfd = zsock_accept(listen_fd, NULL, NULL);

	if (cfd < 0) {
		printk("%u S ACCEPT_ERR errno=%d\n", now_us(), errno);
		return NULL;
	}
	int slot = -1;
	for (int i = 0; i < MAX_CLIENTS; i++) {
		if (!clients[i].used && clients[i].fd < 0) {
			slot = i;
			break;
		}
	}
	if (slot < 0) {
		printk("%u S ACCEPT_NOSLOT errno=%d\n", now_us(), errno);
		zsock_close(cfd);
		return NULL;
	}
	struct client *c = &clients[slot];
	int one = 1;

	(void)zsock_setsockopt(cfd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
	memset(c->q, 0, sizeof(c->q));
	c->fd = cfd;
	c->used = 1;
	c->gen = ++gen_counter;
	c->head = 0;
	c->count = 0;
	c->tx_off = 0;
	c->accepted_bytes = 0;
	c->accepted_calls = 0;
	c->sent_records = 0;
	c->sent_bytes = 0;
	c->eagain = 0;
	c->short_ev = 0;
	c->drops = 0;
	c->errs = 0;
	c->first_eagain_logged = 0;
	c->short_logged = 0;
	c->drop_logged = 0;
	set_keepalive(cfd, slot, c->gen);
	printk("%u S ACCEPT c=%d gen=%u t_us=%u\n", now_us(), slot, c->gen, now_us());
#if SG_DESIGN == D_THREAD
	k_sem_give(&c->sem);
#endif
	return c;
}

static void log_drop(struct client *c, uint32_t seq, const uint8_t *what)
{
	ARG_UNUSED(what);
	if (c->drop_logged < 3) {
		c->drop_logged++;
		printk("%u S DROP c=%d gen=%u seq=%u drops=%u t_us=%u\n", now_us(),
		       (int)(c - clients), c->gen, seq, c->drops, now_us());
	}
}

static void log_udp(const uint8_t *buf, int n)
{
	if (n == SG_RECORD_LEN && sg_get32(buf) == SG_MAGIC) {
		printk("%u S UDP seq=%u src=%u len=%d\n", now_us(), sg_seq(buf), sg_get16(buf + 8), n);
	} else {
		printk("%u S UDP_BAD len=%d\n", now_us(), n);
	}
}

static void handle_client_readable(struct client *c)
{
	uint8_t tmp[64];
	int n = zsock_recv(c->fd, tmp, sizeof(tmp), ZSOCK_MSG_DONTWAIT);

	if (n > 0) {
		printk("%u S PING c=%d gen=%u n=%d\n", now_us(), (int)(c - clients), c->gen, n);
	} else if (n == 0) {
		close_client(c, "eof");
	} else if (errno != EAGAIN && errno != EWOULDBLOCK) {
		printk("%u S RX_ERR c=%d gen=%u errno=%d\n", now_us(), (int)(c - clients), c->gen, errno);
		close_client(c, "rx_err");
	}
}

static void print_stats(void)
{
	uint32_t t = now_us();

	printk("%u S STAT leaked=%u gens=%u\n", t, leaked_fds, gen_counter);
	for (int i = 0; i < MAX_CLIENTS; i++) {
		struct client *c = &clients[i];

		if (!c->used && c->gen == 0) {
			continue;
		}
		printk("%u S CST c=%d used=%d gen=%u fd=%d sent=%u bytes=%u acc=%u calls=%u "
		       "eagain=%u short=%u drops=%u qlen=%d off=%d\n",
		       t, i, c->used, c->gen, c->fd, c->sent_records, c->sent_bytes,
		       c->accepted_bytes, c->accepted_calls, c->eagain, c->short_ev, c->drops,
		       c->count, c->tx_off);
	}
}

#if SG_DESIGN == D_POLL || SG_DESIGN == W_SHORT
static void poll_try_client(struct client *c)
{
	while (c->fd >= 0 && c->used && c->count > 0) {
		uint8_t *rec = c->q[c->head];
		int asked = SG_RECORD_LEN - c->tx_off;
		int ret = zsock_send(c->fd, rec + c->tx_off, asked, ZSOCK_MSG_DONTWAIT);

		if (ret > 0) {
			c->accepted_bytes += (uint32_t)ret;
			c->accepted_calls++;
			if (ret < asked) {
				c->short_ev++;
				if (c->short_logged < 20) {
					c->short_logged++;
					printk("%u S TX_SHORT c=%d gen=%u asked=%d ret=%d off=%d t_us=%u\n",
					       now_us(), (int)(c - clients), c->gen, asked, ret,
					       c->tx_off, now_us());
				}
			}
#if SG_DESIGN == W_SHORT
			/* natural mistake: a short return is taken as the whole record */
			c->sent_records++;
			c->sent_bytes += (uint32_t)ret;
			c->head = (c->head + 1) % SG_QDEPTH;
			c->count--;
			c->tx_off = 0;
#else
			c->tx_off += ret;
			if (c->tx_off == SG_RECORD_LEN) {
				c->sent_records++;
				c->sent_bytes += SG_RECORD_LEN;
				c->head = (c->head + 1) % SG_QDEPTH;
				c->count--;
				c->tx_off = 0;
			}
#endif
			continue;
		}
		if (ret == 0) {
			printk("%u S TX_ZERO c=%d gen=%u\n", now_us(), (int)(c - clients), c->gen);
			c->errs++;
			close_client(c, "send_zero");
			return;
		}
		int e = errno;

		if (e == EAGAIN || e == EWOULDBLOCK) {
			c->eagain++;
			if (!c->first_eagain_logged) {
				c->first_eagain_logged = 1;
				printk("%u S TX_EAGAIN c=%d gen=%u accepted_bytes=%u accepted_calls=%u "
				       "qlen=%d off=%d t_us=%u\n",
				       now_us(), (int)(c - clients), c->gen, c->accepted_bytes,
				       c->accepted_calls, c->count, c->tx_off, now_us());
			}
			return;
		}
		c->errs++;
		printk("%u S TX_ERR c=%d gen=%u ret=%d errno=%d t_us=%u\n", now_us(),
		       (int)(c - clients), c->gen, ret, e, now_us());
		close_client(c, "send_err");
		return;
	}
}

static void run_poll(void)
{
	int udp_fd = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	int listen_fd = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	struct sockaddr_in ba = {.sin_family = AF_INET, .sin_port = htons(SERVER_PORT),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	struct sockaddr_in ua = {.sin_family = AF_INET, .sin_port = htons(SENSOR_PORT),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	uint32_t last_stat = 0;

	if (udp_fd < 0 || zsock_bind(udp_fd, (struct sockaddr *)&ua, sizeof(ua)) < 0) {
		printk("%u S BIND_UDP_ERR errno=%d\n", now_us(), errno);
		return;
	}
	if (listen_fd < 0 || zsock_bind(listen_fd, (struct sockaddr *)&ba, sizeof(ba)) < 0 ||
	    zsock_listen(listen_fd, MAX_CLIENTS) < 0) {
		printk("%u S LISTEN_ERR errno=%d\n", now_us(), errno);
		return;
	}
	printk("%u S LISTEN port=%d udp=%d design=%d\n", now_us(), SERVER_PORT, SENSOR_PORT, SG_DESIGN);

	for (;;) {
		struct zsock_pollfd fds[2 + MAX_CLIENTS];
		int slot_of[2 + MAX_CLIENTS];
		int nfds = 2;

		fds[0].fd = udp_fd;
		fds[0].events = ZSOCK_POLLIN;
		fds[0].revents = 0;
		fds[1].fd = listen_fd;
		fds[1].events = ZSOCK_POLLIN;
		fds[1].revents = 0;
		slot_of[0] = -1;
		slot_of[1] = -1;
		for (int i = 0; i < MAX_CLIENTS; i++) {
			struct client *c = &clients[i];

			if (c->used && c->fd >= 0) {
				fds[nfds].fd = c->fd;
				fds[nfds].events = ZSOCK_POLLIN;
				if (c->count > 0) {
					fds[nfds].events |= ZSOCK_POLLOUT;
				}
				fds[nfds].revents = 0;
				slot_of[nfds] = i;
				nfds++;
			}
		}
		int pr = zsock_poll(fds, nfds, 50);

		if (pr > 0) {
			if (fds[0].revents & ZSOCK_POLLIN) {
				for (;;) {
					uint8_t buf[64];
					int n = zsock_recvfrom(udp_fd, buf, sizeof(buf), ZSOCK_MSG_DONTWAIT,
							       NULL, NULL);

					if (n < 0) {
						break;
					}
					log_udp(buf, n);
					if (n != SG_RECORD_LEN || sg_get32(buf) != SG_MAGIC) {
						continue;
					}
					for (int i = 0; i < MAX_CLIENTS; i++) {
						struct client *c = &clients[i];

						if (c->used && c->fd >= 0) {
							uint32_t dropped = enqueue_rec(c, buf);

							if (dropped != 0) {
								log_drop(c, dropped, buf);
							}
						}
					}
				}
			}
			if (fds[1].revents & ZSOCK_POLLIN) {
				while (listen_ready(listen_fd)) {
					if (accept_one(listen_fd) == NULL) {
						break;
					}
				}
			}
			for (int k = 2; k < nfds; k++) {
				int i = slot_of[k];
				struct client *c = &clients[i];

				if (!c->used || c->fd < 0) {
					continue;
				}
				uint32_t rev = fds[k].revents;

				if (rev & ZSOCK_POLLIN) {
					handle_client_readable(c);
				}
				if (c->used && c->fd >= 0 && (rev & (ZSOCK_POLLERR | ZSOCK_POLLHUP | ZSOCK_POLLNVAL))) {
					int n = zsock_recv(c->fd, (uint8_t[64]){0}, 64, ZSOCK_MSG_DONTWAIT);
					int e = errno;

					printk("%u S POLLEV c=%d gen=%u revents=0x%x recv=%d errno=%d t_us=%u\n",
					       now_us(), i, c->gen, rev, n, e, now_us());
					if (n == 0 || (n < 0 && e != EAGAIN && e != EWOULDBLOCK)) {
						close_client(c, "poll_err");
					}
				}
			}
		}
		for (int i = 0; i < MAX_CLIENTS; i++) {
			if (clients[i].used && clients[i].fd >= 0) {
				poll_try_client(&clients[i]);
			}
		}
		uint32_t t = now_us();

		if (t - last_stat >= 1000000u) {
			last_stat = t;
			print_stats();
		}
	}
}
#endif

#if SG_DESIGN == D_THREAD
static void client_sender(void *a1, void *a2, void *a3)
{
	struct client *c = a1;

	ARG_UNUSED(a2);
	ARG_UNUSED(a3);
	for (;;) {
		k_sem_take(&c->sem, K_FOREVER);
		if (!c->used || c->fd < 0) {
			continue;
		}
		uint8_t rec[SG_RECORD_LEN];
		int have = 0;

		q_lock(c);
		if (c->count > 0) {
			memcpy(rec, c->q[c->head], SG_RECORD_LEN);
			c->head = (c->head + 1) % SG_QDEPTH;
			c->count--;
			c->tx_off = 0;
			have = 1;
		}
		q_unlock(c);
		if (!have) {
			continue;
		}
		int fd = c->fd;
		uint32_t gen = c->gen;
		uint32_t seq = sg_seq(rec);
		uint32_t t0 = now_us();

		printk("%u S TRY c=%d gen=%u seq=%u accepted=%u qlen=%d t_us=%u\n", t0,
		       (int)(c - clients), gen, seq, c->accepted_bytes, c->count, t0);
		int off = 0, err = 0, ret = 0;

		while (off < SG_RECORD_LEN) {
			ret = zsock_send(fd, rec + off, SG_RECORD_LEN - off, 0);
			if (ret > 0) {
				c->accepted_bytes += (uint32_t)ret;
				c->accepted_calls++;
				off += ret;
				if (ret < SG_RECORD_LEN - (off - ret)) {
					c->short_ev++;
					if (c->short_logged < 20) {
						c->short_logged++;
						printk("%u S TX_SHORT c=%d gen=%u asked=%d ret=%d off=%d\n",
						       now_us(), (int)(c - clients), gen,
						       SG_RECORD_LEN - (off - ret), ret, off - ret);
					}
				}
			} else {
				err = ret == 0 ? 0 : errno;
				break;
			}
		}
		uint32_t dur = now_us() - t0;

		if (off == SG_RECORD_LEN) {
			c->sent_records++;
			c->sent_bytes += SG_RECORD_LEN;
			if (dur > 200000u) {
				printk("%u S BLOCK c=%d gen=%u seq=%u dur_us=%u ret=%d t0_us=%u\n",
				       now_us(), (int)(c - clients), gen, seq, dur, ret, t0);
			}
		} else {
			c->errs++;
			printk("%u S TX_ERR c=%d gen=%u ret=%d errno=%d dur_us=%u t_us=%u\n",
			       now_us(), (int)(c - clients), gen, ret, err, dur, now_us());
			if (c->used && c->fd == fd) {
				close_client(c, "send_err");
			}
		}
	}
}

static void handle_udp_dgram(const uint8_t *buf, int n)
{
	log_udp(buf, n);
	if (n != SG_RECORD_LEN || sg_get32(buf) != SG_MAGIC) {
		return;
	}
	for (int i = 0; i < MAX_CLIENTS; i++) {
		struct client *c = &clients[i];

		if (c->used && c->fd >= 0) {
			uint32_t dropped = enqueue_rec(c, buf);

			if (dropped != 0) {
				log_drop(c, dropped, buf);
			}
			k_sem_give(&c->sem);
		}
	}
}

static void run_thread(void)
{
	int udp_fd = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	int listen_fd = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	struct sockaddr_in ba = {.sin_family = AF_INET, .sin_port = htons(SERVER_PORT),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	struct sockaddr_in ua = {.sin_family = AF_INET, .sin_port = htons(SENSOR_PORT),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	uint32_t last_stat = 0;

	if (udp_fd < 0 || zsock_bind(udp_fd, (struct sockaddr *)&ua, sizeof(ua)) < 0) {
		printk("%u S BIND_UDP_ERR errno=%d\n", now_us(), errno);
		return;
	}
	if (listen_fd < 0 || zsock_bind(listen_fd, (struct sockaddr *)&ba, sizeof(ba)) < 0 ||
	    zsock_listen(listen_fd, MAX_CLIENTS) < 0) {
		printk("%u S LISTEN_ERR errno=%d\n", now_us(), errno);
		return;
	}
	printk("%u S LISTEN port=%d udp=%d design=%d\n", now_us(), SERVER_PORT, SENSOR_PORT, SG_DESIGN);
	for (;;) {
		struct zsock_pollfd fds[2];

		fds[0].fd = udp_fd;
		fds[0].events = ZSOCK_POLLIN;
		fds[0].revents = 0;
		fds[1].fd = listen_fd;
		fds[1].events = ZSOCK_POLLIN;
		fds[1].revents = 0;
		int pr = zsock_poll(fds, 2, 50);

		if (pr > 0) {
			if (fds[0].revents & ZSOCK_POLLIN) {
				for (;;) {
					uint8_t buf[64];
					int n = zsock_recvfrom(udp_fd, buf, sizeof(buf), ZSOCK_MSG_DONTWAIT,
							       NULL, NULL);

					if (n < 0) {
						break;
					}
					handle_udp_dgram(buf, n);
				}
			}
			if (fds[1].revents & ZSOCK_POLLIN) {
				while (listen_ready(listen_fd)) {
					if (accept_one(listen_fd) == NULL) {
						break;
					}
				}
			}
		}
		uint32_t t = now_us();

		if (t - last_stat >= 1000000u) {
			last_stat = t;
			print_stats();
		}
	}
}
#endif

#if SG_DESIGN == W_BLOCK
static void run_block(void)
{
	int udp_fd = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	int listen_fd = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	struct sockaddr_in ba = {.sin_family = AF_INET, .sin_port = htons(SERVER_PORT),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	struct sockaddr_in ua = {.sin_family = AF_INET, .sin_port = htons(SENSOR_PORT),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	uint32_t last_stat = 0;

	if (udp_fd < 0 || zsock_bind(udp_fd, (struct sockaddr *)&ua, sizeof(ua)) < 0) {
		printk("%u S BIND_UDP_ERR errno=%d\n", now_us(), errno);
		return;
	}
	if (listen_fd < 0 || zsock_bind(listen_fd, (struct sockaddr *)&ba, sizeof(ba)) < 0 ||
	    zsock_listen(listen_fd, MAX_CLIENTS) < 0) {
		printk("%u S LISTEN_ERR errno=%d\n", now_us(), errno);
		return;
	}
	printk("%u S LISTEN port=%d udp=%d design=%d\n", now_us(), SERVER_PORT, SENSOR_PORT, SG_DESIGN);
	for (;;) {
		struct zsock_pollfd fds[2];

		fds[0].fd = udp_fd;
		fds[0].events = ZSOCK_POLLIN;
		fds[0].revents = 0;
		fds[1].fd = listen_fd;
		fds[1].events = ZSOCK_POLLIN;
		fds[1].revents = 0;
		int pr = zsock_poll(fds, 2, 20);

		if (pr > 0 && (fds[1].revents & ZSOCK_POLLIN)) {
			while (listen_ready(listen_fd)) {
				if (accept_one(listen_fd) == NULL) {
					break;
				}
			}
		}
		if (pr > 0 && (fds[0].revents & ZSOCK_POLLIN)) {
			for (;;) {
				uint8_t buf[64];
				int n = zsock_recvfrom(udp_fd, buf, sizeof(buf), ZSOCK_MSG_DONTWAIT,
						       NULL, NULL);

				if (n < 0) {
					break;
				}
				log_udp(buf, n);
				if (n != SG_RECORD_LEN || sg_get32(buf) != SG_MAGIC) {
					continue;
				}
				uint32_t seq = sg_seq(buf);

				for (int i = 0; i < MAX_CLIENTS; i++) {
					struct client *c = &clients[i];

					if (!c->used || c->fd < 0) {
						continue;
					}
					uint32_t t0 = now_us();

					printk("%u S TRY c=%d gen=%u seq=%u accepted=%u t_us=%u\n",
					       t0, i, c->gen, seq, c->accepted_bytes, t0);
					int off = 0, err = 0, ret = 0;

					while (off < SG_RECORD_LEN) {
						ret = zsock_send(c->fd, buf + off,
								 SG_RECORD_LEN - off, 0);
						if (ret > 0) {
							c->accepted_bytes += (uint32_t)ret;
							c->accepted_calls++;
							off += ret;
						} else {
							err = ret == 0 ? 0 : errno;
							break;
						}
					}
					uint32_t dur = now_us() - t0;

					if (off == SG_RECORD_LEN) {
						c->sent_records++;
						c->sent_bytes += SG_RECORD_LEN;
						if (dur > 200000u) {
							printk("%u S BLOCK c=%d gen=%u seq=%u "
							       "dur_us=%u t0_us=%u\n",
							       now_us(), i, c->gen, seq, dur, t0);
						}
					} else {
						c->errs++;
						printk("%u S TX_ERR c=%d gen=%u ret=%d "
						       "errno=%d dur_us=%u t_us=%u\n",
						       now_us(), i, c->gen, ret, err, dur, now_us());
						close_client(c, "send_err");
					}
				}
			}
		}
		uint32_t t = now_us();

		if (t - last_stat >= 1000000u) {
			last_stat = t;
			print_stats();
		}
	}
}
#endif

static int net_setup(void)
{
	for (int i = 0; i < MAX_CLIENTS; i++) {
		clients[i].fd = -1;
		clients[i].used = 0;
		clients[i].gen = 0;
	}
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask = {.s4_addr = {255, 255, 255, 0}};

	if (iface == NULL) {
		printk("%u S NET no iface\n", now_us());
		return -1;
	}
	if (!net_if_is_up(iface)) {
		(void)net_if_up(iface);
	}
	net_addr_pton(AF_INET, "10.0.0.2", &addr);
	(void)net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	printk("%u S NET ready ip=10.0.0.2 mac=020000000002 hw_hz=%u ticks_hz=%d\n", now_us(),
	       sys_clock_hw_cycles_per_sec(), CONFIG_SYS_CLOCK_TICKS_PER_SEC);
	return 0;
}

int main(void)
{
	printk("%u S BOOT design=%d hide=%d qdepth=%d\n", now_us(), SG_DESIGN, SG_KEEP_DEAD,
	       SG_QDEPTH);
	printk("%u S CFG max_conn=%d max_ctx=%d open_max=%d poll_max=%d pkt_tx=%d buf_tx=%d "
	       "pkt_rx=%d buf_rx=%d\n",
	       now_us(), CONFIG_NET_MAX_CONN, CONFIG_NET_MAX_CONTEXTS, CONFIG_ZVFS_OPEN_MAX,
	       CONFIG_ZVFS_POLL_MAX, CONFIG_NET_PKT_TX_COUNT, CONFIG_NET_BUF_TX_COUNT,
	       CONFIG_NET_PKT_RX_COUNT, CONFIG_NET_BUF_RX_COUNT);
#ifdef CONFIG_NET_BUF_DATA_SIZE
	printk("%u S CFG2 net_buf_data_size=%d\n", now_us(), CONFIG_NET_BUF_DATA_SIZE);
#endif
#ifdef CONFIG_NET_TCP_WINDOW_SIZE
	printk("%u S CFG2 tcp_window_size=%d\n", now_us(), CONFIG_NET_TCP_WINDOW_SIZE);
#endif
#ifdef CONFIG_NET_TCP_RECV_WINDOW
	printk("%u S CFG2 tcp_recv_window=%d\n", now_us(), CONFIG_NET_TCP_RECV_WINDOW);
#endif
#ifdef CONFIG_NET_TCP_SEND_BUF_SIZE
	printk("%u S CFG2 tcp_send_buf_size=%d\n", now_us(), CONFIG_NET_TCP_SEND_BUF_SIZE);
#endif
#ifdef CONFIG_NET_TCP_RETRY_COUNT
	printk("%u S CFG2 tcp_retry_count=%d\n", now_us(), CONFIG_NET_TCP_RETRY_COUNT);
#endif
#ifdef CONFIG_NET_TCP_RETRY_TIMEOUT
	printk("%u S CFG2 tcp_retry_timeout=%d\n", now_us(), CONFIG_NET_TCP_RETRY_TIMEOUT);
#endif

	if (net_setup() != 0) {
		return 0;
	}
#if SG_DESIGN == D_THREAD
	static K_THREAD_STACK_DEFINE(stacks[MAX_CLIENTS], 2048);
	static struct k_thread threads[MAX_CLIENTS];

	for (int i = 0; i < MAX_CLIENTS; i++) {
		k_sem_init(&clients[i].sem, 0, 64);
		k_mutex_init(&clients[i].lock);
		k_thread_create(&threads[i], stacks[i], K_THREAD_STACK_SIZEOF(stacks[i]),
				client_sender, &clients[i], NULL, NULL, 5, 0, K_NO_WAIT);
	}
	run_thread();
#elif SG_DESIGN == W_BLOCK
	run_block();
#else
	run_poll();
#endif
	return 0;
}
