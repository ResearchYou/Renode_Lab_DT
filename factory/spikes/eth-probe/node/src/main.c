/* Two Zephyr nodes talking TCP over Renode's SynopsysEthernetMAC + switch.
 * Roles: 0 server (10.0.0.2:502), 1 client, 2 noise (UDP broadcast every 5 ms).
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/net_ip.h>
#include <zephyr/net/net_core.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>

#ifndef APP_ROLE
#define APP_ROLE 1
#endif

#define SERVER_PORT 502
#define REQ_LEN 12
#define REQ_COUNT 1000

#if APP_ROLE == 0
#define MY_IP "10.0.0.2"
static const char *role_name = "SERVER";
#elif APP_ROLE == 1
#define MY_IP "10.0.0.1"
static const char *role_name = "CLIENT";
#else
#define MY_IP "10.0.0.3"
static const char *role_name = "NOISE";
#endif

static inline uint64_t now_us(void)
{
	return (uint64_t)k_uptime_ticks() * 1000000ULL / CONFIG_SYS_CLOCK_TICKS_PER_SEC;
}

static inline uint32_t cyc(void)
{
	return k_cycle_get_32();
}

static inline uint32_t cyc_delta_us(uint32_t start)
{
	uint32_t d = k_cycle_get_32() - start;
	uint32_t hz = sys_clock_hw_cycles_per_sec();

	return (uint32_t)((uint64_t)d * 1000000ULL / hz);
}

/* Link state after boot: the value at "NET ready" can be read before the PHY has reported. */
static void link_report(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(link_work, link_report);

static void link_report(struct k_work *work)
{
	struct net_if *iface = net_if_get_default();

	ARG_UNUSED(work);
	printk("%s LINK t_us=%llu up=%d carrier=%d\n", role_name, now_us(),
	       net_if_is_up(iface) ? 1 : 0, net_if_is_carrier_ok(iface) ? 1 : 0);
}

static int net_setup(void)
{
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask;
	int rc;

	if (iface == NULL) {
		printk("%s NET no iface\n", role_name);
		return -1;
	}
	printk("%s BOOT t_us=%llu hw_hz=%u ticks_hz=%u\n", role_name, now_us(),
	       sys_clock_hw_cycles_per_sec(), CONFIG_SYS_CLOCK_TICKS_PER_SEC);
	printk("%s NET pre up=%d\n", role_name, net_if_is_up(iface) ? 1 : 0);
	if (!net_if_is_up(iface)) {
		rc = net_if_up(iface);
		printk("%s NET up rc=%d\n", role_name, rc);
	}
	net_addr_pton(AF_INET, MY_IP, &addr);
	net_addr_pton(AF_INET, "255.255.255.0", &mask);
	rc = net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0) == NULL ? -1 : 0;
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	printk("%s NET ready t_us=%llu ip=%s up=%d addr_rc=%d\n", role_name, now_us(),
	       MY_IP, net_if_is_up(iface) ? 1 : 0, rc);
	k_work_schedule(&link_work, K_MSEC(200));
	return 0;
}

#if APP_ROLE == 0
static void run_server(void)
{
	int srv = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
	struct sockaddr_in ba = {
		.sin_family = AF_INET,
		.sin_port = htons(SERVER_PORT),
		.sin_addr.s_addr = htonl(INADDR_ANY),
	};
	uint32_t total = 0;

	if (srv < 0) {
		printk("SERVER socket err=%d\n", errno);
		return;
	}
	if (zsock_bind(srv, (struct sockaddr *)&ba, sizeof(ba)) < 0) {
		printk("SERVER bind err=%d\n", errno);
		return;
	}
	if (zsock_listen(srv, 1) < 0) {
		printk("SERVER listen err=%d\n", errno);
		return;
	}
	printk("SERVER listening port=%d t_us=%llu\n", SERVER_PORT, now_us());
	for (;;) {
		struct sockaddr_in ca;
		socklen_t cl = sizeof(ca);
		int c = zsock_accept(srv, (struct sockaddr *)&ca, &cl);

		if (c < 0) {
			printk("SERVER accept err=%d t_us=%llu\n", errno, now_us());
			k_sleep(K_MSEC(10));
			continue;
		}
		printk("SERVER accepted t_us=%llu\n", now_us());
		for (;;) {
			uint8_t buf[64];
			int n = zsock_recv(c, buf, sizeof(buf), 0);

			if (n <= 0) {
				printk("SERVER closed n=%d errno=%d t_us=%llu total=%u\n",
				       n, errno, now_us(), total);
				break;
			}
			int off = 0;

			while (off < n) {
				int w = zsock_send(c, buf + off, n - off, 0);

				if (w <= 0) {
					printk("SERVER send err=%d t_us=%llu\n", errno, now_us());
					break;
				}
				off += w;
			}
			total++;
			if (total % 100 == 0) {
				printk("SERVER progress n=%u t_us=%llu\n", total, now_us());
			}
		}
		zsock_close(c);
	}
}
#elif APP_ROLE == 1
static void run_client(void)
{
	int s = -1;
	struct sockaddr_in sa = {
		.sin_family = AF_INET,
		.sin_port = htons(SERVER_PORT),
	};
	uint32_t ok = 0, bad = 0, lost = 0, late100 = 0;
	static uint32_t rtts[REQ_COUNT]; /* 4000 B: does not fit on the main stack */
	uint32_t nrtt = 0;

	net_addr_pton(AF_INET, "10.0.0.2", &sa.sin_addr);

	/* Give the server time to bind/listen, then connect with retries. */
	k_sleep(K_MSEC(500));
	for (int attempt = 0; attempt < 50; attempt++) {
		s = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
		if (s < 0) {
			printk("CLIENT socket err=%d\n", errno);
			k_sleep(K_MSEC(50));
			continue;
		}
		if (zsock_connect(s, (struct sockaddr *)&sa, sizeof(sa)) == 0) {
			break;
		}
		printk("CLIENT connect attempt=%d err=%d t_us=%llu\n", attempt, errno, now_us());
		zsock_close(s);
		s = -1;
		k_sleep(K_MSEC(100));
	}
	if (s < 0) {
		printk("CLIENT DONE ok=0 bad=0 lost=%u rtt_us_min=0 rtt_us_median=0 rtt_us_max=0\n",
		       (uint32_t)REQ_COUNT);
		return;
	}
	printk("CLIENT connected t_us=%llu\n", now_us());

	uint32_t next_ticks = k_uptime_ticks() + CONFIG_SYS_CLOCK_TICKS_PER_SEC / 2;

	for (uint32_t i = 0; i < REQ_COUNT; i++) {
		uint8_t req[REQ_LEN], rep[REQ_LEN];
		uint32_t seq = i;
		uint32_t wait;

		/* 20 ms cadence: 40 ticks at 2000 Hz. */
		uint32_t nowt = k_uptime_ticks();

		if ((int32_t)(next_ticks - nowt) > 0) {
			wait = next_ticks - nowt;
			k_sleep(K_TICKS(wait));
		}
		req[0] = 0xE7;
		req[1] = 0x01;
		req[2] = (uint8_t)(seq >> 24);
		req[3] = (uint8_t)(seq >> 16);
		req[4] = (uint8_t)(seq >> 8);
		req[5] = (uint8_t)(seq);
		req[6] = (uint8_t)((seq >> 24) ^ 0xFF);
		req[7] = (uint8_t)((seq >> 16) ^ 0xFF);
		req[8] = (uint8_t)((seq >> 8) ^ 0xFF);
		req[9] = (uint8_t)((seq) ^ 0xFF);
		req[10] = 0x5A;
		req[11] = 0xA5;

		uint64_t sched_us = (uint64_t)next_ticks * 1000000ULL / CONFIG_SYS_CLOCK_TICKS_PER_SEC;
		uint64_t send_us = now_us();
		uint32_t send_cyc = cyc();
		int off = 0, serr = 0;

		while (off < REQ_LEN) {
			int w = zsock_send(s, req + off, REQ_LEN - off, 0);

			if (w <= 0) {
				serr = errno;
				break;
			}
			off += w;
		}
		int got = 0, rerr = 0, timedout = 0;

		if (serr != 0) {
			lost++;
			printk("CLIENT send_fail seq=%u err=%d t_us=%llu\n", i, serr, now_us());
			goto progress;
		}
		while (got < REQ_LEN) {
			struct zsock_pollfd pfd = {.fd = s, .events = ZSOCK_POLLIN};
			int pr = zsock_poll(&pfd, 1, 5000);

			if (pr == 0) {
				timedout = 1;
				break;
			}
			if (pr < 0) {
				rerr = errno;
				break;
			}
			int n = zsock_recv(s, rep + got, REQ_LEN - got, 0);

			if (n <= 0) {
				rerr = errno;
				break;
			}
			got += n;
		}
		uint64_t echo_us = now_us();
		uint32_t rtt = cyc_delta_us(send_cyc);

		if (timedout || rerr != 0 || got != REQ_LEN || memcmp(req, rep, REQ_LEN) != 0) {
			bad++;
			printk("CLIENT bad seq=%u got=%d timeout=%d err=%d t_us=%llu\n",
			       i, got, timedout, rerr, echo_us);
		} else {
			ok++;
			rtts[nrtt++] = rtt;
			if (i < 3) {
				printk("CLIENT echo seq=%u rtt_us=%u t_us=%llu\n", i, rtt, echo_us);
			}
			/* Late against the fixed 20 ms schedule, so requests queued behind a
			 * stalled one count too.
			 */
			if (echo_us > sched_us + 100000) {
				late100++;
				printk("CLIENT late seq=%u sched_t_us=%llu send_t_us=%llu echo_t_us=%llu rtt_us=%u\n",
				       i, sched_us, send_us, echo_us, rtt);
			}
		}
progress:
		if ((i + 1) % 100 == 0) {
			printk("CLIENT progress n=%u t_us=%llu ok=%u bad=%u lost=%u\n",
			       i + 1, now_us(), ok, bad, lost);
		}
		next_ticks += CONFIG_SYS_CLOCK_TICKS_PER_SEC / 50;
	}
	uint32_t rmin = 0, rmed = 0, rmax = 0, rp95 = 0;

	if (nrtt > 0) {
		for (uint32_t a = 1; a < nrtt; a++) {
			uint32_t v = rtts[a];
			uint32_t b = a;

			while (b > 0 && rtts[b - 1] > v) {
				rtts[b] = rtts[b - 1];
				b--;
			}
			rtts[b] = v;
		}
		rmin = rtts[0];
		rmed = rtts[(nrtt - 1) / 2];
		rmax = rtts[nrtt - 1];
		rp95 = rtts[(nrtt * 95) / 100 < nrtt ? (nrtt * 95) / 100 : nrtt - 1];
	}
	printk("DONE ok=%u bad=%u lost=%u rtt_us_min=%u rtt_us_median=%u rtt_us_max=%u "
	       "rtt_us_p95=%u late100=%u t_us=%llu\n",
	       ok, bad, lost, rmin, rmed, rmax, rp95, late100, now_us());
	zsock_close(s);
}
#else
static void run_noise(void)
{
	int s = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	struct sockaddr_in da = {
		.sin_family = AF_INET,
		.sin_port = htons(9000),
	};
	int yes = 1;
	uint8_t payload[60];
	uint32_t sent = 0;

	net_addr_pton(AF_INET, "10.0.0.255", &da.sin_addr);
	if (s < 0) {
		printk("NOISE socket err=%d\n", errno);
		return;
	}
	zsock_setsockopt(s, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
	memset(payload, 0x5A, sizeof(payload));
	for (uint32_t i = 0; i < sizeof(payload); i++) {
		payload[i] = (uint8_t)(0xA0 + i);
	}
	k_sleep(K_MSEC(500));
	uint32_t next_ticks = k_uptime_ticks();

	for (uint32_t i = 0; i < 6000; i++) {
		uint32_t nowt = k_uptime_ticks();

		if ((int32_t)(next_ticks - nowt) > 0) {
			k_sleep(K_TICKS(next_ticks - nowt));
		}
		payload[0] = (uint8_t)i;
		payload[1] = (uint8_t)(i >> 8);
		int r = zsock_sendto(s, payload, sizeof(payload), 0,
				     (struct sockaddr *)&da, sizeof(da));

		if (r > 0) {
			sent++;
		}
		if ((i + 1) % 1000 == 0) {
			printk("NOISE progress n=%u sent=%u t_us=%llu\n", i + 1, sent, now_us());
		}
		next_ticks += CONFIG_SYS_CLOCK_TICKS_PER_SEC / 200; /* 5 ms */
		if ((int32_t)(next_ticks - k_uptime_ticks()) < 0) {
			next_ticks = k_uptime_ticks() + CONFIG_SYS_CLOCK_TICKS_PER_SEC / 200;
		}
	}
	printk("NOISE done sent=%u t_us=%llu\n", sent, now_us());
	zsock_close(s);
}
#endif

int main(void)
{
	if (net_setup() != 0) {
		return 0;
	}
#if APP_ROLE == 0
	run_server();
#elif APP_ROLE == 1
	run_client();
#else
	run_noise();
#endif
	return 0;
}
