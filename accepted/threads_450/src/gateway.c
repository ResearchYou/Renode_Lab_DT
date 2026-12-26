/* One thread per client, a mutex on the bus, a reply awaited for 450 ms. */
#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>

#include <string.h>

#include "gateway.h"
#include "gw_bus.h"
#include "mbap.h"
#include "rtu.h"

#define CLIENTS 2
#define ADU_MAX 260
#define TIMEOUT_MS 450
#define SILENCE_US 2500 /* rest of the bus before a request */
#define STACK 4096

static K_MUTEX_DEFINE(bus);
static K_THREAD_STACK_ARRAY_DEFINE(stacks, CLIENTS, STACK);
static struct k_thread threads[CLIENTS];
static volatile bool busy[CLIENTS];

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

/* Sends one request and copies the reply's PDU; its length, or negative: no usable reply. The
 * caller holds the bus.
 */
static int transact(uint8_t unit, const uint8_t *pdu, size_t n, uint8_t *reply)
{
	static struct rtu_rx rx;
	static uint8_t frame[ADU_MAX];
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

static void client(void *p1, void *p2, void *p3)
{
	int slot = POINTER_TO_INT(p1), fd = POINTER_TO_INT(p2);
	uint8_t buf[2 * ADU_MAX], pdu[ADU_MAX], out[ADU_MAX + 7];
	size_t len = 0;
	struct mbap h;

	ARG_UNUSED(p3);
	for (;;) {
		int total = mbap_parse(buf, len, &h);

		if (total < 0) {
			break;
		}
		if (total == 0) {
			ssize_t n = zsock_recv(fd, buf + len, sizeof(buf) - len, 0);

			if (n <= 0) {
				break;
			}
			len += n;
			continue;
		}
		if (h.proto == 0) {
			int got;

			k_mutex_lock(&bus, K_FOREVER);
			got = transact(h.unit, buf + 7, total - 7, pdu);
			k_mutex_unlock(&bus);
			if (got <= 0) {
				pdu[0] = buf[7] | 0x80;
				pdu[1] = 0x0B; /* gateway target device failed to respond */
				got = 2;
			}
			if (!send_all(fd, out, mbap_build(out, &h, pdu, got))) {
				break;
			}
		}
		len -= total;
		memmove(buf, buf + total, len);
	}
	zsock_close(fd);
	busy[slot] = false;
}

void gateway_run(void)
{
	struct sockaddr_in any = {.sin_family = AF_INET, .sin_port = htons(502),
				  .sin_addr.s_addr = htonl(INADDR_ANY)};
	int server = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	bool started[CLIENTS] = {false};

	if (server < 0 || zsock_bind(server, (struct sockaddr *)&any, sizeof(any)) < 0 ||
	    zsock_listen(server, CLIENTS) < 0) {
		return;
	}
	for (;;) {
		int fd = zsock_accept(server, NULL, NULL);
		int slot = -1;

		if (fd < 0) {
			k_msleep(10);
			continue;
		}
		for (int i = 0; i < CLIENTS && slot < 0; i++) {
			if (!busy[i]) {
				slot = i;
			}
		}
		if (slot < 0) {
			zsock_close(fd);
			continue;
		}
		if (started[slot]) {
			k_thread_join(&threads[slot], K_FOREVER);
		}
		started[slot] = busy[slot] = true;
		k_thread_create(&threads[slot], stacks[slot], K_THREAD_STACK_SIZEOF(stacks[slot]), client,
				INT_TO_POINTER(slot), INT_TO_POINTER(fd), NULL, K_PRIO_PREEMPT(5), 0,
				K_NO_WAIT);
	}
}
