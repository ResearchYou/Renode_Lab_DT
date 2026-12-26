/* Cases of the shim, one per behaviour; tests/test_twin_shim.py builds this with the shim and reads
 * what it prints.  Machine 0 stands for the gateway, machines 1 and 2 for its clients.
 */
#include <stdlib.h>

#include <zephyr/drivers/uart.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/socket.h>

#include "gw_bus.h"
#include "twin_core.h"

#define SAY(fmt, ...) printf("%llu " fmt "\n", (unsigned long long)twin_now, ##__VA_ARGS__)

static int tcp(void)
{
	return zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
}

static void address(const char *ip)
{
	struct in_addr a;

	net_addr_pton(AF_INET, ip, &a);
	net_if_ipv4_addr_add(net_if_get_default(), &a, NET_ADDR_MANUAL, 0);
}

static struct sockaddr_in server(void)
{
	struct sockaddr_in in = {.sin_family = AF_INET, .sin_port = htons(502)};

	net_addr_pton(AF_INET, "10.0.0.2", &in.sin_addr);
	return in;
}

static int listening(void)
{
	struct sockaddr_in in = {.sin_family = AF_INET, .sin_port = htons(502)};
	int s;

	address("10.0.0.2");
	s = tcp();
	if (zsock_bind(s, (struct sockaddr *)&in, sizeof(in)) != 0 || zsock_listen(s, 2) != 0) {
		SAY("listen failed %d", errno);
	}
	return s;
}

static int connected(const char *ip)
{
	struct sockaddr_in in = server();
	int s;

	address(ip);
	k_msleep(1);
	s = tcp();
	if (zsock_connect(s, (struct sockaddr *)&in, sizeof(in)) != 0) {
		SAY("connect failed errno=%d refused=%d", errno, errno == ECONNREFUSED);
		return -1;
	}
	return s;
}

/* -- a poll that times out at the tick -- */
static int poll_server(void)
{
	struct zsock_pollfd p = {.fd = listening(), .events = ZSOCK_POLLIN};

	k_sleep(K_TIMEOUT_ABS_US(10000));
	SAY("poll start");
	int n = zsock_poll(&p, 1, 7);

	SAY("poll end n=%d", n);
	return 0;
}

/* -- a recv that returns a part, then recv 0 and a send to the closed peer -- */
static int stream_server(void)
{
	int s = listening(), c = zsock_accept(s, NULL, NULL);
	char buf[64];
	ssize_t n;

	k_msleep(5);
	n = zsock_recv(c, buf, 4, 0);
	SAY("part n=%zd %.*s", n, (int)MAX(n, 0), buf);
	n = zsock_recv(c, buf, sizeof(buf), 0);
	SAY("rest n=%zd %.*s", n, (int)MAX(n, 0), buf);
	n = zsock_recv(c, buf, sizeof(buf), ZSOCK_MSG_DONTWAIT);
	SAY("empty n=%zd again=%d", n, errno == EAGAIN);
	n = zsock_recv(c, buf, sizeof(buf), 0);
	SAY("closed n=%zd", n);
	n = zsock_send(c, "x", 1, 0);
	SAY("send n=%zd notconn=%d", n, errno == ENOTCONN);
	zsock_close(c);
	return 0;
}

static int stream_client(void)
{
	int s = connected("10.0.0.11");

	zsock_send(s, "abcdefgh", 8, 0);
	zsock_send(s, "ij", 2, 0);
	k_msleep(20);
	zsock_close(s);
	return 0;
}

/* -- two accepts, and no listener -- */
static int two_server(void)
{
	int s = listening();
	int a = zsock_accept(s, NULL, NULL), b = zsock_accept(s, NULL, NULL);
	struct zsock_pollfd p[2] = {{.fd = a, .events = ZSOCK_POLLIN}, {.fd = b, .events = ZSOCK_POLLIN}};

	SAY("accepted %d %d", a, b);
	for (int got = 0; got < 2;) {
		zsock_poll(p, 2, -1);
		for (int i = 0; i < 2; i++) {
			char c;

			if ((p[i].revents & ZSOCK_POLLIN) && zsock_recv(p[i].fd, &c, 1, 0) == 1) {
				SAY("from fd=%d %c", p[i].fd, c);
				got++;
			}
		}
	}
	return 0;
}

static int client_a(void)
{
	int s = connected("10.0.0.11");

	zsock_send(s, "a", 1, 0);
	return 0;
}

static int client_b(void)
{
	int s = connected("10.0.0.12");

	zsock_send(s, "b", 1, 0);
	return 0;
}

static int lonely_client(void)
{
	address("10.0.0.2");
	return 0;
}

static int refused_client(void)
{
	(void)connected("10.0.0.11");
	return 0;
}

/* -- limits -- */
static int limits_server(void)
{
	struct zsock_pollfd p[6];
	int fds[9], n = 0;

	while (n < 9 && (fds[n] = tcp()) >= 0) {
		n++;
	}
	SAY("sockets %d", n);
	for (int i = 0; i < 6; i++) {
		p[i] = (struct zsock_pollfd){.fd = fds[i], .events = ZSOCK_POLLIN};
	}
	int rc = zsock_poll(p, 6, 0);

	SAY("poll6 %d nomem=%d", rc, errno == ENOMEM);
	p[5].fd = -1;
	SAY("poll5 %d", zsock_poll(p, 6, 0));
	return 0;
}

/* -- a sleeping thread and a mutex held across a blocking call -- */
static K_MUTEX_DEFINE(bus);
static struct k_thread other;
static K_THREAD_STACK_DEFINE(other_stack, 1024);

static void second(void *a, void *b, void *c)
{
	SAY("second wants");
	k_mutex_lock(&bus, K_FOREVER);
	SAY("second has");
	k_mutex_unlock(&bus);
}

static int mutex_server(void)
{
	k_sleep(K_TIMEOUT_ABS_US(10000));
	k_mutex_lock(&bus, K_FOREVER);
	k_thread_create(&other, other_stack, K_THREAD_STACK_SIZEOF(other_stack), second, NULL, NULL,
			NULL, 0, 0, K_NO_WAIT);
	SAY("first sleeps");
	k_usleep(1200);
	SAY("first woke");
	k_mutex_unlock(&bus);
	k_thread_join(&other, K_FOREVER);
	SAY("joined");
	return 0;
}

/* -- semaphore, message queue, priority, K_THREAD_DEFINE -- */
K_SEM_DEFINE(go, 0, 1);
K_MSGQ_DEFINE(queue, 4, 2, 4);

static void urgent(void *a, void *b, void *c)
{
	int v;

	k_sem_take(&go, K_FOREVER);
	SAY("urgent runs at once");
	while (k_msgq_get(&queue, &v, K_MSEC(3)) == 0) {
		SAY("got %d", v);
	}
	SAY("queue dry");
}
K_THREAD_DEFINE(urgent_id, 1024, urgent, NULL, NULL, NULL, -1, 0, 0);

static int sem_server(void)
{
	k_sleep(K_TIMEOUT_ABS_US(20000));
	k_sem_give(&go);
	SAY("main goes on");
	for (int v = 1; v <= 3; v++) {
		k_msgq_put(&queue, &v, K_NO_WAIT);
	}
	return 0;
}

/* -- rs485_get timing out, and a byte from another machine of the bus -- */
static int bus_server(void)
{
	uint8_t c = 0;
	uint32_t t = 0;

	k_sleep(K_TIMEOUT_ABS_US(20000));
	SAY("wait");
	SAY("got=%d", rs485_get(&c, &t, K_MSEC(2)));
	bool got = rs485_get(&c, &t, K_FOREVER);

	SAY("got=%d c=%02x t=%u", got, c, t);
	rs485_send(&c, 1);
	return 0;
}

static int bus_device(void)
{
	k_sleep(K_TIMEOUT_ABS_US(30000));
	uart_poll_out(&z_dev_usart3, 0x5a);
	return 0;
}

/* -- a loop that never waits -- */
static int spin_server(void)
{
	while (k_uptime_get() < 1000) {
	}
	return 0;
}

int main(int argc, char **argv)
{
	static const struct {
		const char *name;
		int (*entry[3])(void);
	} cases[] = {
		{"poll", {poll_server}},
		{"stream", {stream_server, stream_client}},
		{"two", {two_server, client_a, client_b}},
		{"refused", {lonely_client, refused_client}},
		{"limits", {limits_server}},
		{"mutex", {mutex_server}},
		{"sem", {sem_server}},
		{"bus", {bus_server, bus_device}},
		{"spin", {spin_server}},
	};
	static const char *const names[3] = {"gw", "scada", "panel"};

	setvbuf(stdout, NULL, _IOLBF, 0);
	for (size_t k = 0; k < ARRAY_SIZE(cases); k++) {
		if (argc == 2 && strcmp(argv[1], cases[k].name) == 0) {
			for (int i = 0; i < 3 && cases[k].entry[i] != NULL; i++) {
				twin_node_add(&(struct twin_node_cfg){.name = names[i],
					.entry = cases[k].entry[i], .contexts = 8, .poll_max = 5,
					.connect_ms = 500, .on_bus = true, .bus_rank = i});
			}
			twin_run(1000000);
			return 0;
		}
	}
	return 2;
}
