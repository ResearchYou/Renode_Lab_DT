/* TCP as a byte stream that arrives in the segments it was sent in.  No loss, no retransmission, no
 * window: what the twin keeps of the stack is what a gateway can see of it (bytes, the end of a
 * stream, a send that fails after the peer left, Nagle's rule, the limits on contexts and poll).
 */
#include <stdlib.h>

#include <zephyr/net/ethernet_mgmt.h>
#include <zephyr/net/socket.h>

#include "twin_core.h"

#define FDS 32
#define PENDING 16
#define MSS 1460

enum { S_NEW, S_LISTEN, S_CONNECTING, S_OPEN };
enum { SYN, SYNACK, RST, DATA, ACK, FIN };

struct sock {
	int node, state;
	uint16_t port, peer_port;
	bool closed, eof, reset, refused, nodelay;
	uint64_t rcvtimeo_us;
	struct sock *peer;
	uint8_t *rx, *held; /* held: waits for an ACK (Nagle) */
	size_t nrx, nheld, inflight;
	struct sock *pending[PENDING];
	int npending;
};

struct packet {
	int kind;
	struct sock *to, *from;
	uint32_t ip;
	uint16_t port;
	size_t n;
	uint8_t data[];
};

static struct {
	struct sock *fd[FDS];
	int contexts;
	uint32_t ip;
	struct net_if iface;
	bool iface_set;
} hosts[TWIN_NODES];
static uint16_t next_port = 40000;
static FILE *frames;

void twin_capture(FILE *file)
{
	frames = file;
}

static struct net_if *iface_of(int node)
{
	if (!hosts[node].iface_set) {
		struct net_linkaddr *l = &hosts[node].iface.z_link;

		*l = (struct net_linkaddr){{2, 0, 0, 0, 0, (uint8_t)(node == 0 ? 2 : 0x10 + node)}, 6};
		hosts[node].iface_set = true;
	}
	return &hosts[node].iface;
}

/* A line of frames.txt as the switch hook writes it: enough of the headers to read flags, addresses
 * and payload (no checksums).
 */
static void frame(int from, int to, int flags, const uint8_t *data, size_t n)
{
	uint8_t h[54] = {0};
	uint16_t total = (uint16_t)(40 + n);
	uint64_t t = (twin_now / CAL_QUANTUM_US + (from != 0)) * CAL_QUANTUM_US;

	if (frames == NULL) {
		return;
	}
	memcpy(h, iface_of(to)->z_link.addr, 6);
	memcpy(h + 6, iface_of(from)->z_link.addr, 6);
	h[12] = 0x08;
	h[14] = 0x45;
	h[16] = total >> 8;
	h[17] = total & 0xFF;
	h[23] = IPPROTO_TCP;
	memcpy(h + 26, &hosts[from].ip, 4);
	memcpy(h + 30, &hosts[to].ip, 4);
	h[46] = 0x50;
	h[47] = (uint8_t)flags;
	fprintf(frames, "%llu len=%zu ", (unsigned long long)t, sizeof(h) + n);
	for (size_t i = 0; i < sizeof(h); i++) {
		fprintf(frames, "%02x", h[i]);
	}
	for (size_t i = 0; i < n; i++) {
		fprintf(frames, "%02x", data[i]);
	}
	fputc('\n', frames);
}

static void deliver(void *arg);

static void transmit(int from, int to, int kind, struct sock *dst, struct sock *src,
		     const uint8_t *data, size_t n, uint32_t ip, uint16_t port)
{
	static const int flags[] = {0x02, 0x12, 0x14, 0x18, 0x10, 0x11};
	struct packet *p = malloc(sizeof(*p) + (kind == DATA ? n : 0));
	uint64_t at;

	if (p == NULL) {
		twin_die("out of memory");
	}
	*p = (struct packet){.kind = kind, .to = dst, .from = src, .ip = ip, .port = port, .n = n};
	if (kind == DATA) {
		memcpy(p->data, data, n);
	}
	frame(from, to, flags[kind], data, kind == DATA ? n : 0);
	/* see twin_cal.h: the gateway is the first machine of a quantum */
	at = from < to ? twin_now + CAL_ETH_FROM_GW_US
		       : (twin_now / CAL_QUANTUM_US + CAL_ETH_TO_GW_QUANTA) * CAL_QUANTUM_US;
	twin_event(at, deliver, p);
}

static void send_data(struct sock *s, const uint8_t *data, size_t n)
{
	while (n > 0) {
		size_t k = MIN(n, MSS);

		s->inflight += k;
		transmit(s->node, s->peer->node, DATA, s->peer, s, data, k, 0, 0);
		data += k;
		n -= k;
	}
}

static void append(uint8_t **buf, size_t *len, const void *data, size_t n)
{
	*buf = realloc(*buf, *len + n);
	if (*buf == NULL) {
		twin_die("out of memory");
	}
	memcpy(*buf + *len, data, n);
	*len += n;
}

static struct sock *new_sock(int node)
{
	struct sock *s = calloc(1, sizeof(*s));

	if (s == NULL) {
		twin_die("out of memory");
	}
	s->node = node;
	hosts[node].contexts++;
	return s;
}

static void shut(struct sock *s)
{
	s->closed = true;
	hosts[s->node].contexts--;
	if (s->state == S_OPEN && s->peer != NULL && !s->eof && !s->reset) {
		if (s->nheld > 0) {
			send_data(s, s->held, s->nheld);
			s->nheld = 0;
		}
		transmit(s->node, s->peer->node, FIN, s->peer, s, NULL, 0, 0, 0);
	}
	for (int i = 0; i < s->npending; i++) {
		shut(s->pending[i]);
	}
	s->npending = 0;
}

static void syn(struct packet *p)
{
	struct sock *client = p->from, *listener = NULL, *child;
	int node = -1;

	for (int i = 0; i < twin_nodes(); i++) {
		if (hosts[i].ip == p->ip) {
			node = i;
		}
	}
	if (node < 0 || client->closed) {
		return; /* nobody has the address: the connect times out */
	}
	for (int i = 0; i < FDS; i++) {
		struct sock *s = hosts[node].fd[i];

		if (s != NULL && s->state == S_LISTEN && s->port == p->port) {
			listener = s;
		}
	}
	if (listener == NULL || hosts[node].contexts >= twin_node(node)->contexts ||
	    listener->npending == PENDING) {
		transmit(node, client->node, RST, client, NULL, NULL, 0, 0, 0);
		return;
	}
	child = new_sock(node);
	child->state = S_OPEN;
	child->peer = client;
	child->port = p->port;
	child->peer_port = client->port;
	client->peer = child;
	listener->pending[listener->npending++] = child;
	transmit(node, client->node, SYNACK, client, child, NULL, 0, 0, 0);
	twin_wake(&hosts[node]);
}

static void deliver(void *arg)
{
	struct packet *p = arg;
	struct sock *s = p->to;

	switch (p->kind) {
	case SYN:
		syn(p);
		break;
	case SYNACK:
		s->state = S_OPEN;
		transmit(s->node, p->from->node, ACK, p->from, s, NULL, 0, 0, 0);
		break;
	case RST:
		if (s->state == S_CONNECTING) {
			s->refused = true;
		} else {
			s->reset = true;
		}
		break;
	case DATA:
		if (s->closed) {
			transmit(s->node, p->from->node, RST, p->from, NULL, NULL, 0, 0, 0);
		} else {
			append(&s->rx, &s->nrx, p->data, p->n);
			transmit(s->node, p->from->node, ACK, p->from, s, NULL, p->n, 0, 0);
		}
		break;
	case ACK:
		s->inflight -= MIN(s->inflight, p->n);
		if (s->inflight == 0 && s->nheld > 0 && !s->closed) {
			send_data(s, s->held, s->nheld);
			s->nheld = 0;
		}
		break;
	case FIN:
		/* the stack closes its half at once: no more sends on this socket */
		if (!s->closed && !s->eof) {
			transmit(s->node, p->from->node, FIN, p->from, s, NULL, 0, 0, 0);
		}
		s->eof = true;
		break;
	}
	if (s != NULL) {
		twin_wake(&hosts[s->node]);
	}
	free(p);
}

/* -- the calls ------------------------------------------------------------------------------ */
static int fail(int err)
{
	errno = err;
	return -1;
}

static struct sock *get(int fd)
{
	int node = twin_cur_node();

	return fd >= 0 && fd < FDS ? hosts[node].fd[fd] : NULL;
}

static int place(struct sock *s)
{
	for (int i = 0; i < FDS; i++) {
		if (hosts[s->node].fd[i] == NULL) {
			hosts[s->node].fd[i] = s;
			return i;
		}
	}
	twin_die("more than %d descriptors", FDS);
}

int zsock_socket(int family, int type, int proto)
{
	int node = twin_cur_node();

	if (family != AF_INET || type != SOCK_STREAM || (proto != IPPROTO_TCP && proto != 0)) {
		return fail(EPROTONOSUPPORT);
	}
	if (hosts[node].contexts >= twin_node(node)->contexts) {
		return fail(ENOENT); /* no free network context */
	}
	return place(new_sock(node));
}

int zsock_bind(int fd, const struct sockaddr *addr, socklen_t len)
{
	const struct sockaddr_in *in = (const void *)addr;
	struct sock *s = get(fd);

	if (s == NULL) {
		return fail(EBADF);
	}
	if (len < sizeof(*in) || in->sin_family != AF_INET) {
		return fail(EINVAL);
	}
	for (int i = 0; i < FDS; i++) {
		struct sock *o = hosts[s->node].fd[i];

		if (o != NULL && o != s && o->state != S_OPEN && o->port == ntohs(in->sin_port)) {
			return fail(EADDRINUSE);
		}
	}
	s->port = ntohs(in->sin_port);
	return 0;
}

int zsock_listen(int fd, int backlog)
{
	struct sock *s = get(fd);

	(void)backlog;
	if (s == NULL) {
		return fail(EBADF);
	}
	s->state = S_LISTEN;
	return 0;
}

int zsock_accept(int fd, struct sockaddr *addr, socklen_t *len)
{
	struct sock *s = get(fd), *child;

	for (;;) {
		if (s == NULL || get(fd) != s) {
			return fail(EBADF);
		}
		if (s->state != S_LISTEN) {
			return fail(EINVAL);
		}
		if (s->npending > 0) {
			break;
		}
		(void)twin_block(&hosts[s->node], TWIN_FOREVER);
	}
	child = s->pending[0];
	memmove(s->pending, s->pending + 1, (size_t)(--s->npending) * sizeof(s->pending[0]));
	if (addr != NULL && len != NULL) {
		struct sockaddr_in in = {.sin_family = AF_INET, .sin_port = htons(child->peer_port)};

		in.sin_addr.s_addr = hosts[child->peer->node].ip;
		memcpy(addr, &in, MIN(*len, sizeof(in)));
		*len = sizeof(in);
	}
	return place(child);
}

int zsock_connect(int fd, const struct sockaddr *addr, socklen_t len)
{
	const struct sockaddr_in *in = (const void *)addr;
	struct sock *s = get(fd);
	uint64_t deadline;

	if (s == NULL) {
		return fail(EBADF);
	}
	if (len < sizeof(*in) || in->sin_family != AF_INET || s->state != S_NEW) {
		return fail(EINVAL);
	}
	s->state = S_CONNECTING;
	s->port = next_port++;
	transmit(s->node, 0, SYN, NULL, s, NULL, 0, in->sin_addr.s_addr, ntohs(in->sin_port));
	deadline = twin_deadline(K_MSEC(twin_node(s->node)->connect_ms));
	while (s->state == S_CONNECTING && !s->refused) {
		if (!twin_block(&hosts[s->node], deadline)) {
			break;
		}
	}
	if (s->state == S_OPEN) {
		return 0;
	}
	return fail(s->refused ? ECONNREFUSED : ETIMEDOUT);
}

ssize_t zsock_recv(int fd, void *buf, size_t len, int flags)
{
	struct sock *s = get(fd);
	uint64_t deadline = TWIN_FOREVER;

	if (s == NULL) {
		return fail(EBADF);
	}
	if (s->rcvtimeo_us > 0) {
		deadline = twin_deadline(K_USEC(s->rcvtimeo_us));
	}
	for (;;) {
		if (get(fd) != s) {
			return fail(EBADF);
		}
		if (s->state != S_OPEN) {
			return fail(ENOTCONN);
		}
		if (s->nrx > 0) {
			size_t n = MIN(len, s->nrx);

			memcpy(buf, s->rx, n);
			s->nrx -= n;
			memmove(s->rx, s->rx + n, s->nrx);
			return (ssize_t)n;
		}
		if (s->reset) {
			return fail(ECONNRESET);
		}
		if (s->eof) {
			return 0;
		}
		if (flags & ZSOCK_MSG_DONTWAIT) {
			twin_spin();
			return fail(EAGAIN);
		}
		if (!twin_block(&hosts[s->node], deadline) && s->nrx == 0 && !s->eof) {
			return fail(EAGAIN);
		}
	}
}

ssize_t zsock_send(int fd, const void *buf, size_t len, int flags)
{
	struct sock *s = get(fd);

	(void)flags;
	if (s == NULL) {
		return fail(EBADF);
	}
	if (s->reset) {
		return fail(ECONNRESET);
	}
	if (s->state != S_OPEN || s->eof) {
		return fail(ENOTCONN);
	}
	if (!s->nodelay && s->inflight > 0 && s->nheld + len < MSS) {
		append(&s->held, &s->nheld, buf, len);
	} else {
		if (s->nheld > 0) {
			send_data(s, s->held, s->nheld);
			s->nheld = 0;
		}
		send_data(s, buf, len);
	}
	return (ssize_t)len;
}

int zsock_close(int fd)
{
	struct sock *s = get(fd);

	if (s == NULL) {
		return fail(EBADF);
	}
	hosts[s->node].fd[fd] = NULL;
	shut(s);
	twin_wake(&hosts[s->node]);
	return 0;
}

static short events_of(const struct sock *s, short wanted)
{
	short r = 0;

	if (s == NULL) {
		return ZSOCK_POLLNVAL;
	}
	if ((s->state == S_LISTEN && s->npending > 0) || s->nrx > 0 || s->eof || s->reset) {
		r |= ZSOCK_POLLIN;
	}
	if (s->state == S_OPEN && !s->eof && !s->reset) {
		r |= ZSOCK_POLLOUT;
	}
	if (s->eof) {
		r |= ZSOCK_POLLHUP;
	}
	if (s->reset) {
		r |= ZSOCK_POLLERR;
	}
	return r & (wanted | ZSOCK_POLLHUP | ZSOCK_POLLERR);
}

int zsock_poll(struct zsock_pollfd *fds, int nfds, int timeout_ms)
{
	int node = twin_cur_node(), valid = 0;
	uint64_t deadline = timeout_ms < 0    ? TWIN_FOREVER
			    : timeout_ms == 0 ? twin_now
					      : twin_deadline(K_MSEC(timeout_ms));

	for (int i = 0; i < nfds; i++) {
		valid += fds[i].fd >= 0;
	}
	if (valid > twin_node(node)->poll_max) {
		return fail(ENOMEM); /* CONFIG_ZVFS_POLL_MAX */
	}
	for (;;) {
		int n = 0;

		for (int i = 0; i < nfds; i++) {
			fds[i].revents = fds[i].fd < 0 ? 0 : events_of(get(fds[i].fd), fds[i].events);
			n += fds[i].revents != 0;
		}
		if (n > 0 || !twin_block(&hosts[node], deadline)) {
			return n;
		}
	}
}

int zsock_setsockopt(int fd, int level, int name, const void *value, socklen_t len)
{
	struct sock *s = get(fd);

	if (s == NULL) {
		return fail(EBADF);
	}
	if (level == IPPROTO_TCP && name == TCP_NODELAY && len >= sizeof(int)) {
		s->nodelay = *(const int *)value != 0;
		return 0;
	}
	if (level == SOL_SOCKET && (name == SO_REUSEADDR || name == SO_SNDTIMEO)) {
		return 0;
	}
	if (level == SOL_SOCKET && name == SO_RCVTIMEO && len >= sizeof(struct zsock_timeval)) {
		const struct zsock_timeval *tv = value;

		s->rcvtimeo_us = (uint64_t)tv->tv_sec * 1000000 + (uint64_t)tv->tv_usec;
		return 0;
	}
	return fail(ENOPROTOOPT);
}

/* -- the interface --------------------------------------------------------------------------- */
int net_addr_pton(sa_family_t family, const char *src, void *dst)
{
	uint8_t *out = dst;
	unsigned int b[4];

	if (family != AF_INET || sscanf(src, "%u.%u.%u.%u", &b[0], &b[1], &b[2], &b[3]) != 4) {
		return -EINVAL;
	}
	for (int i = 0; i < 4; i++) {
		out[i] = (uint8_t)b[i];
	}
	return 0;
}

struct net_if *net_if_get_default(void)
{
	return iface_of(twin_cur_node());
}

int net_if_up(struct net_if *iface)
{
	(void)iface;
	return 0;
}

int net_if_down(struct net_if *iface)
{
	(void)iface;
	return 0;
}

struct net_linkaddr *net_if_get_link_addr(struct net_if *iface)
{
	return &iface->z_link;
}

void *net_if_ipv4_addr_add(struct net_if *iface, struct in_addr *addr, enum net_addr_type type,
			   uint32_t lifetime)
{
	(void)type;
	(void)lifetime;
	hosts[twin_cur_node()].ip = addr->s_addr;
	return iface;
}

int net_if_ipv4_set_netmask_by_addr(struct net_if *iface, const struct in_addr *addr,
				    const struct in_addr *mask)
{
	(void)iface;
	(void)addr;
	(void)mask;
	return 1;
}

int z_net_mgmt(uint32_t request, struct net_if *iface, void *data, size_t len)
{
	const struct ethernet_req_params *p = data;

	if (request != NET_REQUEST_ETHERNET_SET_MAC_ADDRESS || len < sizeof(*p)) {
		return -ENOTSUP;
	}
	memcpy(iface->z_link.addr, p->mac_address.addr, 6);
	return 0;
}
