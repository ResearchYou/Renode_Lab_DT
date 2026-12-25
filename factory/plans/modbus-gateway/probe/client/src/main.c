/* Probe client APP_ID (1 or 2): 50 requests back to back, then 150 paced ones. The seed word the runner
 * writes into flash draws the start offset, the unit addressed and the jitter.
 */
#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>
#include <errno.h>
#include <string.h>

#define FRAME 12
#define TOTAL 200
#define BURST 50

static uint32_t rnd_state;

static uint32_t rnd(void)
{
	rnd_state ^= rnd_state << 13;
	rnd_state ^= rnd_state >> 17;
	rnd_state ^= rnd_state << 5;
	return rnd_state;
}

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

int main(void)
{
	uint32_t seed = *(volatile uint32_t *)0x080FC000;
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask;
	struct sockaddr_in sa = {.sin_family = AF_INET, .sin_port = htons(502)};
	uint32_t ok = 0, bad = 0, lost = 0;
	static uint32_t rtt[TOTAL];
	uint32_t nrtt = 0;
	int s = -1;

	rnd_state = seed * 2654435761u + APP_ID * 40503u + 1u;
	net_addr_pton(AF_INET, APP_ID == 1 ? "10.0.0.11" : "10.0.0.12", &addr);
	net_addr_pton(AF_INET, "255.255.255.0", &mask);
	net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	net_addr_pton(AF_INET, "10.0.0.2", &sa.sin_addr);
	printk("C%d BOOT seed=%u\n", APP_ID, seed);
	k_sleep(K_MSEC(500 + rnd() % 20));

	for (int i = 0; i < 20 && s < 0; i++) {
		s = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
		if (s >= 0 && zsock_connect(s, (struct sockaddr *)&sa, sizeof(sa)) != 0) {
			printk("C%d connect attempt=%d errno=%d t_us=%u\n", APP_ID, i, errno, now_us());
			zsock_close(s);
			s = -1;
			k_sleep(K_MSEC(100));
		}
	}
	if (s < 0) {
		printk("C%d DONE ok=0 bad=0 lost=%d no connection\n", APP_ID, TOTAL);
		return 0;
	}
	printk("C%d connected t_us=%u\n", APP_ID, now_us());

	for (uint32_t i = 0; i < TOTAL; i++) {
		uint8_t req[FRAME], rep[FRAME];

		if (i >= BURST) {
			k_sleep(K_MSEC((APP_ID == 1 ? 340 : 360) - 20 + rnd() % 41));
		}
		req[0] = 1 + (rnd() & 1);
		req[1] = APP_ID;
		req[2] = 0;
		req[3] = 0;
		req[4] = i >> 8;
		req[5] = i;
		req[6] = rnd();
		req[7] = rnd();
		req[8] = rnd();
		req[9] = rnd();
		req[10] = 0x5A;
		req[11] = 0xA5;

		uint32_t t0 = now_us();
		int got = 0;

		if (zsock_send(s, req, FRAME, 0) != FRAME) {
			lost++;
			printk("C%d send errno=%d seq=%u\n", APP_ID, errno, i);
			continue;
		}
		while (got < FRAME) {
			struct zsock_pollfd p = {.fd = s, .events = ZSOCK_POLLIN};

			if (zsock_poll(&p, 1, 2000) <= 0) {
				break;
			}
			int n = zsock_recv(s, rep + got, FRAME - got, 0);

			if (n <= 0) {
				break;
			}
			got += n;
		}
		if (got != FRAME) {
			lost++;
			printk("C%d lost seq=%u got=%d t_us=%u\n", APP_ID, i, got, now_us());
			continue;
		}
		int good = rep[0] == req[0] && rep[1] == APP_ID && rep[4] == req[4] && rep[5] == req[5] &&
			   rep[10] == 0xC3 && rep[11] == 0x3C;

		for (int k = 6; k <= 9; k++) {
			good = good && rep[k] == (uint8_t)(~req[k] ^ (req[0] * 0x11));
		}
		if (good) {
			ok++;
			rtt[nrtt++] = now_us() - t0;
		} else {
			bad++;
			printk("C%d bad seq=%u addr=%u/%u cid=%u t_us=%u\n", APP_ID, i, rep[0], req[0], rep[1], now_us());
		}
		if ((i + 1) % 50 == 0) {
			printk("C%d progress n=%u ok=%u bad=%u lost=%u t_us=%u\n", APP_ID, i + 1, ok, bad, lost, now_us());
		}
	}
	for (uint32_t a = 1; a < nrtt; a++) {
		uint32_t v = rtt[a], b = a;

		while (b > 0 && rtt[b - 1] > v) {
			rtt[b] = rtt[b - 1];
			b--;
		}
		rtt[b] = v;
	}
	printk("C%d DONE ok=%u bad=%u lost=%u rtt_us_min=%u median=%u p95=%u max=%u t_us=%u\n", APP_ID, ok, bad, lost,
	       nrtt ? rtt[0] : 0, nrtt ? rtt[nrtt / 2] : 0, nrtt ? rtt[nrtt * 95 / 100] : 0, nrtt ? rtt[nrtt - 1] : 0,
	       now_us());
	k_sleep(K_FOREVER);
	return 0;
}
