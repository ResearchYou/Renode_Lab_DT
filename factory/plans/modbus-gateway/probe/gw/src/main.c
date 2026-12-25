/* Probe gateway: TCP port 502, up to two clients, one thread. A 12 byte request goes to the UART as it
 * is, the 12 byte answer goes back to the client that asked. No Modbus logic.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>
#include <errno.h>
#include <string.h>

#define FRAME 12
#define CLIENTS 2

static const struct device *const bus = DEVICE_DT_GET(DT_NODELABEL(usart6));
K_MSGQ_DEFINE(rxq, 1, 256, 1);

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void bus_isr(const struct device *dev, void *user)
{
	ARG_UNUSED(user);
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		uint8_t c;

		if (uart_fifo_read(dev, &c, 1) != 1) {
			break;
		}
		(void)k_msgq_put(&rxq, &c, K_NO_WAIT);
	}
}

static int transact(const uint8_t *req, uint8_t *rep)
{
	int n = 0;

	k_msgq_purge(&rxq);
	for (int i = 0; i < FRAME; i++) {
		uart_poll_out(bus, req[i]);
	}
	int64_t end = k_uptime_get() + 100;

	while (n < FRAME) {
		int64_t left = end - k_uptime_get();

		if (left <= 0 || k_msgq_get(&rxq, &rep[n], K_MSEC(left)) != 0) {
			return -1;
		}
		n++;
	}
	return 0;
}

int main(void)
{
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask;
	struct sockaddr_in ba = {.sin_family = AF_INET, .sin_port = htons(502),
				 .sin_addr.s_addr = htonl(INADDR_ANY)};
	struct zsock_pollfd fds[1 + CLIENTS];
	static uint8_t buf[CLIENTS][FRAME];
	int got[CLIENTS] = {0};
	uint32_t served = 0, timeouts = 0;

	uart_irq_callback_user_data_set(bus, bus_isr, NULL);
	uart_irq_rx_enable(bus);
	net_addr_pton(AF_INET, "10.0.0.2", &addr);
	net_addr_pton(AF_INET, "255.255.255.0", &mask);
	net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);

	int srv = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);

	if (srv < 0 || zsock_bind(srv, (struct sockaddr *)&ba, sizeof(ba)) < 0 ||
	    zsock_listen(srv, CLIENTS) < 0) {
		printk("GW server setup failed errno=%d\n", errno);
		return 0;
	}
	printk("GW listening t_us=%u\n", now_us());
	fds[0].fd = srv;
	fds[0].events = ZSOCK_POLLIN;
	for (int i = 1; i <= CLIENTS; i++) {
		fds[i].fd = -1;
		fds[i].events = ZSOCK_POLLIN;
	}
	for (;;) {
		int pr = zsock_poll(fds, 1 + CLIENTS, 1000);

		if (pr < 0) {
			printk("GW poll errno=%d t_us=%u\n", errno, now_us());
			k_sleep(K_MSEC(100));
			continue;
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
			printk("GW accept fd=%d errno=%d slot=%d t_us=%u\n", c, c < 0 ? errno : 0, slot, now_us());
			if (c >= 0 && slot >= 0) {
				fds[1 + slot].fd = c;
				got[slot] = 0;
			} else if (c >= 0) {
				zsock_close(c);
			}
		}
		for (int i = 0; i < CLIENTS; i++) {
			if (fds[1 + i].fd < 0 || !(fds[1 + i].revents & (ZSOCK_POLLIN | ZSOCK_POLLHUP | ZSOCK_POLLERR))) {
				continue;
			}
			int n = zsock_recv(fds[1 + i].fd, buf[i] + got[i], FRAME - got[i], 0);

			if (n <= 0) {
				printk("GW closed slot=%d n=%d errno=%d served=%u\n", i, n, errno, served);
				zsock_close(fds[1 + i].fd);
				fds[1 + i].fd = -1;
				continue;
			}
			got[i] += n;
			if (got[i] < FRAME) {
				continue;
			}
			got[i] = 0;

			uint8_t rep[FRAME];
			uint32_t t0 = now_us();

			if (transact(buf[i], rep) != 0) {
				timeouts++;
				printk("GW bus timeout slot=%d n=%u t_us=%u\n", i, timeouts, t0);
				continue;
			}
			uint32_t t1 = now_us();

			if (zsock_send(fds[1 + i].fd, rep, FRAME, 0) != FRAME) {
				printk("GW send errno=%d\n", errno);
			}
			served++;
			printk("GW served=%u slot=%d addr=%u cid=%u seq=%u t0=%u bus_us=%u\n", served, i,
			       buf[i][0], buf[i][1], buf[i][5], t0, t1 - t0);
		}
	}
	return 0;
}
