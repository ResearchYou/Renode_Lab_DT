/* A smoke gateway to drive the trusted nodes. NOT a solution: no time-out answers, no checks of a
 * reply, no queue, one transaction at a time in the order it reads the sockets. It forwards the PDU of
 * each request to the bus with the unit id and a CRC and returns what comes back. A request with no
 * reply within FIRST_MS is forgotten without an answer. It also prints the pauses it saw inside replies.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>

#include <errno.h>
#include <string.h>

#include "cg_data.h"

#define CLIENTS 2
#define ADU_MAX 260
#define FIRST_MS 400     /* give up waiting for the first byte of a reply */
#define QUIET_US 3000    /* a reply ended */
#define SILENCE_US 2500  /* bus rest before a request */

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart6));
struct rx_byte {
	uint32_t t_us;
	uint8_t c;
};
K_MSGQ_DEFINE(rxq, sizeof(struct rx_byte), 512, 4);

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void bus_isr(const struct device *dev, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		struct rx_byte b;

		if (uart_fifo_read(dev, &b.c, 1) != 1) {
			break;
		}
		b.t_us = now_us();
		(void)k_msgq_put(&rxq, &b, K_NO_WAIT);
	}
}

static int transact(uint8_t unit, const uint8_t *pdu, int n, uint8_t *reply, int max)
{
	uint8_t head[1 + ADU_MAX];
	uint16_t crc;
	struct rx_byte b;
	uint32_t last = 0, maxgap = 0;
	int got = 0, gaps = 0;
	uint32_t gap[4];

	head[0] = unit;
	memcpy(head + 1, pdu, n);
	crc = cg_crc16(head, n + 1);
	head[n + 1] = crc & 0xFF;
	head[n + 2] = crc >> 8;
	k_usleep(SILENCE_US);
	k_msgq_purge(&rxq);
	for (int i = 0; i < n + 3; i++) {
		uart_poll_out(bus, head[i]);
	}
	while (got < max && k_msgq_get(&rxq, &b, got == 0 ? K_MSEC(FIRST_MS) : K_USEC(QUIET_US)) == 0) {
		if (got > 0) {
			uint32_t d = b.t_us - last;

			maxgap = MAX(maxgap, d);
			if (d > 100 && gaps < ARRAY_SIZE(gap)) {
				gap[gaps++] = d;
			}
		}
		last = b.t_us;
		reply[got++] = b.c;
	}
	if (got > 0) {
		printk("%u SMOKE rx unit=%u n=%d maxgap=%u gaps=", now_us(), reply[0], got, maxgap);
		for (int i = 0; i < gaps; i++) {
			printk("%s%u", i ? "," : "", gap[i]);
		}
		printk("\n");
	}
	return got;
}

static struct {
	uint8_t buf[2 * ADU_MAX];
	int len;
} cli[CLIENTS];

/* Forwards every whole ADU in the buffer of one client. */
static void serve(int slot, int sock)
{
	uint8_t *buf = cli[slot].buf;

	while (cli[slot].len >= 6) {
		int length = (buf[4] << 8) | buf[5];
		int total = 6 + length;
		uint8_t reply[ADU_MAX], out[6 + ADU_MAX];
		int n;

		if (length < 2 || length > 254) {
			printk("%u SMOKE bad length=%d slot=%d, buffer dropped\n", now_us(), length, slot);
			cli[slot].len = 0; /* not a check: the buffer must not overflow */
			return;
		}
		if (cli[slot].len < total) {
			return;
		}
		n = transact(buf[6], buf + 7, total - 7, reply, sizeof(reply));
		printk("%u SMOKE req slot=%d tid=%u unit=%u pdu_len=%d reply_len=%d\n", now_us(), slot,
		       (buf[0] << 8) | buf[1], buf[6], total - 7, n);
		if (n >= 4) {
			memcpy(out, buf, 4);
			out[4] = (n - 2) >> 8;
			out[5] = (n - 2) & 0xFF;
			memcpy(out + 6, reply, n - 2);
			if (zsock_send(sock, out, 6 + n - 2, 0) < 0) {
				printk("%u SMOKE send errno=%d slot=%d\n", now_us(), errno, slot);
			}
		}
		cli[slot].len -= total;
		memmove(buf, buf + total, cli[slot].len);
	}
}

int main(void)
{
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask;
	struct sockaddr_in ba = {.sin_family = AF_INET, .sin_port = htons(502),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	struct zsock_pollfd fds[1 + CLIENTS];

	uart_irq_callback_user_data_set(bus, bus_isr, NULL);
	uart_irq_rx_enable(bus);
	net_addr_pton(AF_INET, "10.0.0.2", &addr);
	net_addr_pton(AF_INET, "255.255.255.0", &mask);
	net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);

	int srv = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);

	if (srv < 0 || zsock_bind(srv, (struct sockaddr *)&ba, sizeof(ba)) < 0 ||
	    zsock_listen(srv, CLIENTS) < 0) {
		printk("%u SMOKE server setup failed errno=%d\n", now_us(), errno);
		return 0;
	}
	printk("%u SMOKE listening\n", now_us());
	fds[0].fd = srv;
	fds[0].events = ZSOCK_POLLIN;
	for (int i = 1; i <= CLIENTS; i++) {
		fds[i].fd = -1;
		fds[i].events = ZSOCK_POLLIN;
	}
	for (;;) {
		int pr = zsock_poll(fds, 1 + CLIENTS, 1000);

		if (pr < 0) {
			printk("%u SMOKE poll errno=%d\n", now_us(), errno);
			k_msleep(100);
			continue;
		}
		for (int i = 0; i < CLIENTS; i++) {
			if (fds[1 + i].fd < 0 || !(fds[1 + i].revents & (ZSOCK_POLLIN | ZSOCK_POLLHUP | ZSOCK_POLLERR))) {
				continue;
			}
			int n = zsock_recv(fds[1 + i].fd, cli[i].buf + cli[i].len,
					   sizeof(cli[i].buf) - cli[i].len, 0);

			if (n <= 0) {
				printk("%u SMOKE closed slot=%d n=%d errno=%d\n", now_us(), i, n, n < 0 ? errno : 0);
				zsock_close(fds[1 + i].fd);
				fds[1 + i].fd = -1;
				continue;
			}
			cli[i].len += n;
			serve(i, fds[1 + i].fd);
		}
		if (fds[0].revents & ZSOCK_POLLIN) {
			int c = zsock_accept(srv, NULL, NULL);
			int slot = -1;

			for (int i = 0; i < CLIENTS; i++) {
				if (fds[1 + i].fd < 0) {
					slot = i;
					break;
				}
			}
			printk("%u SMOKE accept fd=%d errno=%d slot=%d\n", now_us(), c, c < 0 ? errno : 0, slot);
			if (c >= 0 && slot >= 0) {
				fds[1 + slot].fd = c;
				fds[1 + slot].revents = 0;
				cli[slot].len = 0;
			} else if (c >= 0) {
				zsock_close(c);
			}
		}
	}
	return 0;
}
