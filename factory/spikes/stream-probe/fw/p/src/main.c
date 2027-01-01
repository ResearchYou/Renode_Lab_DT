/* StreamGate board P (trusted): plays the two sensors (UDP records to S:5000) and all TCP
 * clients of S:502. Behaviour is read from a 296-byte plan loaded at 0x080C0000 by the run script.
 */
#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/net_ip.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>

#include <errno.h>
#include <string.h>

#include "record.h"

#define SG_PLAN_ADDR 0x080C0000u
#define MAX_CLIENTS 4
#define MAX_BURSTS 16
#define PLAN_VERSION 1

struct sg_client_plan {
	uint32_t connect_us;
	uint32_t mode;
	uint32_t period_us;
	uint32_t stop_us;
	uint32_t resume_us;
	uint32_t reconnect_us;
	uint32_t ping_us;
	uint32_t reserved;
};

struct sg_plan {
	char magic[4];
	uint32_t version;
	uint32_t end_us;
	uint32_t record_period_us;
	uint32_t record_start_us;
	uint32_t n_clients;
	uint32_t sensor_mode;
	uint32_t n_bursts;
	uint32_t reserved[2];
	uint32_t burst_t_us[MAX_BURSTS];
	uint32_t burst_count[MAX_BURSTS];
	struct sg_client_plan clients[MAX_CLIENTS];
};

static const struct sg_plan *plan;
static uint32_t seq_counter;
static struct sockaddr_in server_addr;
static struct sockaddr_in sensor_addr;

static uint32_t now_us(void)
{
	return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static uint64_t now_us64(void)
{
	return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void sleep_until_us(uint32_t target)
{
	int32_t left = (int32_t)(target - now_us());

	if (left > 0) {
		k_sleep(K_TIMEOUT_ABS_US(target));
	}
}

struct pclient {
	int id;
	uint8_t rx[2048];
	int rx_len;
	uint32_t conn_attempts;
	uint32_t bad_bytes;
	uint32_t bad_logged;
	uint32_t rec_count;
	uint32_t cycle_count;
	uint32_t last_seq;
};

static struct pclient pclients[MAX_CLIENTS];

static void print_hex_short(const uint8_t *p, int n)
{
	for (int i = 0; i < n && i < 16; i++) {
		printk("%02x", p[i]);
	}
}

static void parse_records(struct pclient *pc)
{
	uint8_t *rx = pc->rx;

	for (;;) {
		int i = 0;

		while (i + 4 <= pc->rx_len && sg_get32(rx + i) != SG_MAGIC) {
			i++;
		}
		if (i + 4 > pc->rx_len) {
			int drop = pc->rx_len - 3;

			if (drop > 0) {
				pc->bad_bytes += (uint32_t)drop;
				if (pc->bad_logged < 50) {
					pc->bad_logged++;
					printk("%u P BAD c=%d drop=%d total_bad=%u\n", now_us(), pc->id,
					       drop, pc->bad_bytes);
				}
				memmove(rx, rx + drop, 3);
				pc->rx_len = 3;
			}
			return;
		}
		if (i > 0) {
			pc->bad_bytes += (uint32_t)i;
			if (pc->bad_logged < 50) {
				pc->bad_logged++;
				printk("%u P BAD c=%d skip=%d first=", now_us(), pc->id, i);
				print_hex_short(rx, i);
				printk("\n");
			}
			pc->rx_len -= i;
			memmove(rx, rx + i, pc->rx_len);
			continue;
		}
		if (pc->rx_len < SG_RECORD_LEN) {
			return;
		}
		uint32_t seq = sg_seq(rx);
		uint16_t src = sg_get16(rx + 8);
		uint64_t t_sent = sg_get64(rx + 12);

		printk("%u P REC c=%d seq=%u src=%u tsent=%llu len=%d\n", now_us(), pc->id, seq, src,
		       (unsigned long long)t_sent, SG_RECORD_LEN);
		pc->rec_count++;
		pc->last_seq = seq;
		pc->rx_len -= SG_RECORD_LEN;
		memmove(rx, rx + SG_RECORD_LEN, pc->rx_len);
	}
}

static int do_connect(struct pclient *pc, uint32_t until_us, uint32_t retry_us)
{
	while ((int32_t)(until_us - now_us()) > 0) {
		uint32_t t0 = now_us();
		int s = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);

		pc->conn_attempts++;
		if (s < 0) {
			printk("%u P CONNFAIL c=%d attempt=%u errno=%d t_us=%u\n", now_us(), pc->id,
			       pc->conn_attempts, errno, now_us());
		} else if (zsock_connect(s, (struct sockaddr *)&server_addr, sizeof(server_addr)) == 0) {
			int one = 1;

			(void)zsock_setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
			pc->rx_len = 0;
			printk("%u P CONN c=%d attempt=%u took=%u t_us=%u\n", now_us(), pc->id,
			       pc->conn_attempts, now_us() - t0, now_us());
			return s;
		} else {
			printk("%u P CONNFAIL c=%d attempt=%u errno=%d t_us=%u\n", now_us(), pc->id,
			       pc->conn_attempts, errno, now_us());
			zsock_close(s);
		}
		uint32_t retry = retry_us ? retry_us : 50000u;
		uint32_t next = now_us() + retry;

		if ((int32_t)(next - until_us) > 0) {
			next = until_us;
		}
		sleep_until_us(next);
	}
	return -1;
}

/* Reads whatever is available once; returns 0 ok, -1 on close/error. */
static int recv_once(struct pclient *pc, int fd, int max_read)
{
	int space = (int)sizeof(pc->rx) - pc->rx_len;
	int n;

	if (space <= 0) {
		printk("%u P RXOVF c=%d\n", now_us(), pc->id);
		pc->rx_len = 0;
		space = sizeof(pc->rx);
	}
	if (max_read > 0 && space > max_read) {
		space = max_read;
	}
	n = zsock_recv(fd, pc->rx + pc->rx_len, space, ZSOCK_MSG_DONTWAIT);
	if (n > 0) {
		pc->rx_len += n;
		parse_records(pc);
		return 0;
	}
	if (n == 0) {
		printk("%u P EOF c=%d n=0 errno=0 t_us=%u\n", now_us(), pc->id, now_us());
		return -1;
	}
	if (errno == EAGAIN || errno == EWOULDBLOCK) {
		return 0;
	}
	printk("%u P EOF c=%d n=%d errno=%d t_us=%u\n", now_us(), pc->id, n, errno, now_us());
	return -1;
}

/* Fast continuous reading until deadline. Returns -1 if fd closed, 1 when deadline reached. */
static int pump_fast(struct pclient *pc, int *fdp, uint32_t deadline, uint32_t ping_us)
{
	int fd = *fdp;
	uint32_t next_ping = ping_us ? now_us() + ping_us : 0;

	while ((int32_t)(deadline - now_us()) > 0) {
		uint32_t now = now_us();
		int32_t left_us = (int32_t)(deadline - now);
		int timeout_ms = (int)((left_us + 999) / 1000);
		uint32_t wake = deadline;

		if (timeout_ms > 20) {
			timeout_ms = 20;
		}
		if (ping_us && (int32_t)(next_ping - wake) < 0) {
			wake = next_ping;
		}
		int32_t wait_ms = (int32_t)(wake - now + 999) / 1000;

		if (wait_ms < 0) {
			wait_ms = 0;
		}
		if (wait_ms > timeout_ms) {
			wait_ms = timeout_ms;
		}
		if (ping_us && (int32_t)(now - next_ping) >= 0) {
			int pr = zsock_send(fd, (const uint8_t *)"?", 1, ZSOCK_MSG_DONTWAIT);

			printk("%u P PINGTX c=%d ret=%d errno=%d t_us=%u\n", now, pc->id, pr,
			       pr < 0 ? errno : 0, now);
			next_ping = now + ping_us;
			if (pr < 0 && errno != EAGAIN && errno != EWOULDBLOCK) {
				zsock_close(fd);
				*fdp = -1;
				return -1;
			}
			continue;
		}
		struct zsock_pollfd p = {.fd = fd, .events = ZSOCK_POLLIN};

		int pr = zsock_poll(&p, 1, wait_ms);

		if (pr < 0) {
			printk("%u P POLLERR c=%d errno=%d\n", now_us(), pc->id, errno);
			zsock_close(fd);
			*fdp = -1;
			return -1;
		}
		if (pr == 0) {
			continue;
		}
		if (p.revents & (ZSOCK_POLLIN | ZSOCK_POLLERR | ZSOCK_POLLHUP | ZSOCK_POLLNVAL)) {
			if (recv_once(pc, fd, 0) < 0) {
				zsock_close(fd);
				*fdp = -1;
				return -1;
			}
		}
	}
	return 1;
}

static void log_close_own(struct pclient *pc, int fd)
{
	zsock_close(fd);
	printk("%u P CLOSE_OWN c=%d t_us=%u\n", now_us(), pc->id, now_us());
}

static int connect_initial(struct pclient *pc, const struct sg_client_plan *cp)
{
	sleep_until_us(cp->connect_us);
	uint32_t retry = cp->reconnect_us ? cp->reconnect_us : 50000u;

	return do_connect(pc, plan->end_us, retry);
}

static void client_thread(void *a1, void *a2, void *a3)
{
	int id = (int)(intptr_t)a1;
	struct pclient *pc = &pclients[id];
	const struct sg_client_plan *cp = &plan->clients[id];

	ARG_UNUSED(a2);
	ARG_UNUSED(a3);
	pc->id = id;
	if (cp->mode == 8) {
		sleep_until_us(cp->connect_us);
		uint32_t next = now_us();

		while ((int32_t)(plan->end_us - now_us()) > 0) {
			sleep_until_us(next);
			int fd = zsock_socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
			int ok = 0, e = 0;

			pc->cycle_count++;
			if (fd >= 0 && zsock_connect(fd, (struct sockaddr *)&server_addr,
						     sizeof(server_addr)) == 0) {
				ok = 1;
				k_sleep(K_MSEC(20));
				zsock_close(fd);
			} else {
				e = errno;
				if (fd >= 0) {
					zsock_close(fd);
				}
			}
			printk("%u P CYCLE c=%d n=%u ok=%d errno=%d t_us=%u\n", now_us(), id,
			       pc->cycle_count, ok, e, now_us());
			next = now_us() + (cp->period_us ? cp->period_us : 300000u);
		}
		return;
	}

	int fd = connect_initial(pc, cp);

	if (fd < 0) {
		return;
	}
	if (cp->mode == 5) {
		sleep_until_us(plan->end_us);
		zsock_close(fd);
		printk("%u P CLOSE_OWN c=%d t_us=%u\n", now_us(), id, now_us());
		return;
	}
	if (cp->mode == 0) {
		while ((int32_t)(plan->end_us - now_us()) > 0) {
			if (fd < 0) {
				if (!cp->reconnect_us) {
					sleep_until_us(plan->end_us);
					break;
				}
				sleep_until_us(now_us() + cp->reconnect_us);
				fd = do_connect(pc, plan->end_us, cp->reconnect_us);
				if (fd < 0) {
					break;
				}
			}
			if (pump_fast(pc, &fd, plan->end_us, cp->ping_us) < 0) {
				continue;
			}
		}
		return;
	}
	if (cp->mode == 1) {
		uint32_t period = cp->period_us ? cp->period_us : 100000u;

		while ((int32_t)(plan->end_us - now_us()) > 0) {
			if (fd < 0) {
				if (!cp->reconnect_us) {
					sleep_until_us(plan->end_us);
					break;
				}
				sleep_until_us(now_us() + cp->reconnect_us);
				fd = do_connect(pc, plan->end_us, cp->reconnect_us);
				if (fd < 0) {
					break;
				}
			}
			uint32_t next = now_us() + period;

			if ((int32_t)(next - plan->end_us) > 0) {
				next = plan->end_us;
			}
			sleep_until_us(next);
			if ((int32_t)(plan->end_us - now_us()) <= 0) {
				break;
			}
			struct zsock_pollfd p = {.fd = fd, .events = ZSOCK_POLLIN};
			int pr = zsock_poll(&p, 1, 0);

			if (pr > 0 || (pr == 0)) {
				if (recv_once(pc, fd, SG_RECORD_LEN) < 0) {
					zsock_close(fd);
					fd = -1;
				}
			}
		}
		return;
	}
	if (cp->mode == 2 || cp->mode == 3) {
		if (pump_fast(pc, &fd, cp->stop_us, cp->ping_us) < 0) {
			if (cp->reconnect_us) {
				fd = do_connect(pc, plan->end_us, cp->reconnect_us);
			}
		}
		if (fd >= 0 && cp->mode == 3) {
			sleep_until_us(cp->resume_us);
			if ((int32_t)(plan->end_us - now_us()) > 0) {
				pump_fast(pc, &fd, plan->end_us, 0);
			}
		} else {
			sleep_until_us(plan->end_us);
		}
		if (fd >= 0) {
			/* leave the stuck socket open without closing it */
		}
		return;
	}
	if (cp->mode == 4) {
		if (pump_fast(pc, &fd, cp->stop_us, cp->ping_us) < 0) {
			/* already closed */
		}
		if (fd >= 0) {
			log_close_own(pc, fd);
			fd = -1;
		}
		sleep_until_us(cp->resume_us);
		if ((int32_t)(plan->end_us - now_us()) <= 0) {
			return;
		}
		fd = do_connect(pc, plan->end_us, cp->reconnect_us ? cp->reconnect_us : 50000u);
		if (fd < 0) {
			return;
		}
		while ((int32_t)(plan->end_us - now_us()) > 0) {
			if (pump_fast(pc, &fd, plan->end_us, cp->ping_us) < 0) {
				if (!cp->reconnect_us) {
					sleep_until_us(plan->end_us);
					break;
				}
				sleep_until_us(now_us() + cp->reconnect_us);
				fd = do_connect(pc, plan->end_us, cp->reconnect_us);
				if (fd < 0) {
					break;
				}
			}
		}
		return;
	}
	sleep_until_us(plan->end_us);
}

static void sensor_thread(void *a1, void *a2, void *a3)
{
	int s = zsock_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
	uint32_t next_periodic = plan->record_start_us;
	uint32_t burst_idx = 0;
	int periodic = (plan->sensor_mode == 0);

	ARG_UNUSED(a1);
	ARG_UNUSED(a2);
	ARG_UNUSED(a3);
	if (s < 0) {
		printk("%u P SENSOR_SOCK_ERR errno=%d\n", now_us(), errno);
		return;
	}
	printk("%u P SENSOR_START mode=%u period_us=%u start_us=%u bursts=%u\n", now_us(),
	       plan->sensor_mode, plan->record_period_us, plan->record_start_us, plan->n_bursts);
	for (;;) {
		uint32_t now = now_us();

		if ((int32_t)(plan->end_us - now) <= 0) {
			break;
		}
		int have_periodic = periodic && burst_idx <= plan->n_bursts &&
				    (int32_t)(next_periodic - plan->end_us) < 0 &&
				    (int32_t)(next_periodic - now) > 0;
		int have_burst = burst_idx < plan->n_bursts &&
				 (int32_t)(plan->burst_t_us[burst_idx] - now) > 0;
		uint32_t ev = plan->end_us;

		if (have_periodic && (int32_t)(next_periodic - ev) < 0) {
			ev = next_periodic;
		}
		if (have_burst && (int32_t)(plan->burst_t_us[burst_idx] - ev) < 0) {
			ev = plan->burst_t_us[burst_idx];
		}
		if (ev == plan->end_us) {
			break;
		}
		sleep_until_us(ev);
		now = now_us();
		if ((int32_t)(plan->end_us - now) <= 0) {
			break;
		}
		int burst_due = burst_idx < plan->n_bursts &&
				(int32_t)(now - plan->burst_t_us[burst_idx]) >= 0;
		int periodic_due = periodic && (int32_t)(now - next_periodic) >= 0;

		if (burst_due) {
			uint32_t n = plan->burst_count[burst_idx];
			uint32_t t0 = now_us(), ok = 0, fail = 0;
			int last_err = 0;

			for (uint32_t k = 0; k < n; k++) {
				uint8_t buf[SG_RECORD_LEN];

				seq_counter++;
				sg_encode(buf, seq_counter, (uint16_t)(1 + (seq_counter % 2)),
					  now_us64());
				int ret = zsock_sendto(s, buf, sizeof(buf), ZSOCK_MSG_DONTWAIT,
						       (struct sockaddr *)&sensor_addr,
						       sizeof(sensor_addr));
				if (ret == SG_RECORD_LEN) {
					ok++;
				} else {
					fail++;
					last_err = ret < 0 ? errno : ret;
				}
			}
			printk("%u P SBURST i=%u n=%u ok=%u fail=%u last_err=%d t0_us=%u t1_us=%u\n",
			       now_us(), burst_idx, n, ok, fail, last_err, t0, now_us());
			burst_idx++;
		}
		if (periodic_due) {
			uint8_t buf[SG_RECORD_LEN];

			seq_counter++;
			sg_encode(buf, seq_counter, (uint16_t)(1 + (seq_counter % 2)), now_us64());
			int ret = zsock_sendto(s, buf, sizeof(buf), ZSOCK_MSG_DONTWAIT,
					       (struct sockaddr *)&sensor_addr,
					       sizeof(sensor_addr));
			if (ret != SG_RECORD_LEN) {
				printk("%u P SENDERR seq=%u ret=%d errno=%d\n", now_us(), seq_counter,
				       ret, ret < 0 ? errno : 0);
			}
			next_periodic += plan->record_period_us;
			/* if we fell far behind (should not with 20 ms), skip missed slots */
			if ((int32_t)(next_periodic - now) <= 0) {
				while ((int32_t)(next_periodic - now) <= 0) {
					next_periodic += plan->record_period_us;
				}
			}
		}
	}
	printk("%u P SENSOR_END seq=%u\n", now_us(), seq_counter);
}

static int net_setup(void)
{
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask = {.s4_addr = {255, 255, 255, 0}};
	struct net_linkaddr *link;
	const char *my_ip = "10.0.0.1";

	if (iface == NULL) {
		printk("%u P NET no iface\n", now_us());
		return -1;
	}
	if (!net_if_is_up(iface)) {
		(void)net_if_up(iface);
	}
	link = net_if_get_link_addr(iface);
	if (link != NULL && link->len >= 6 && link->addr[5] == 3) {
		my_ip = "10.0.0.3";
	}
	net_addr_pton(AF_INET, my_ip, &addr);
	(void)net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	memset(&server_addr, 0, sizeof(server_addr));
	server_addr.sin_family = AF_INET;
	server_addr.sin_port = htons(502);
	net_addr_pton(AF_INET, "10.0.0.2", &server_addr.sin_addr);
	memset(&sensor_addr, 0, sizeof(sensor_addr));
	sensor_addr.sin_family = AF_INET;
	sensor_addr.sin_port = htons(5000);
	net_addr_pton(AF_INET, "10.0.0.2", &sensor_addr.sin_addr);
	printk("%u P NET ready ip=%s mac=%02x%02x%02x%02x%02x%02x hw_hz=%u ticks_hz=%d\n", now_us(),
	       my_ip, link ? link->addr[0] : 0, link ? link->addr[1] : 0, link ? link->addr[2] : 0,
	       link ? link->addr[3] : 0, link ? link->addr[4] : 0, link ? link->addr[5] : 0,
	       sys_clock_hw_cycles_per_sec(), CONFIG_SYS_CLOCK_TICKS_PER_SEC);
	return 0;
}

static K_THREAD_STACK_DEFINE(sensor_stack, 2048);
static struct k_thread sensor_tid;
static K_THREAD_STACK_DEFINE(client_stacks[MAX_CLIENTS], 2048);
static struct k_thread client_tids[MAX_CLIENTS];

int main(void)
{
	plan = (const struct sg_plan *)SG_PLAN_ADDR;
	if (memcmp(plan->magic, "SGP1", 4) != 0 || plan->version != PLAN_VERSION) {
		printk("%u P PLANERR magic=%.4s version=%u\n", now_us(), plan->magic, plan->version);
		k_sleep(K_MSEC(100));
		return 0;
	}
	printk("%u P BOOT plan_version=%u end_us=%u period_us=%u start_us=%u clients=%u sensor_mode=%u bursts=%u\n",
	       now_us(), plan->version, plan->end_us, plan->record_period_us, plan->record_start_us,
	       plan->n_clients, plan->sensor_mode, plan->n_bursts);
	if (net_setup() != 0) {
		return 0;
	}
	k_thread_create(&sensor_tid, sensor_stack, K_THREAD_STACK_SIZEOF(sensor_stack),
			sensor_thread, NULL, NULL, NULL, 5, 0, K_NO_WAIT);
	for (int i = 0; i < (int)plan->n_clients && i < MAX_CLIENTS; i++) {
		if (plan->clients[i].mode == 0 && plan->clients[i].connect_us == 0 &&
		    plan->clients[i].ping_us == 0 && plan->clients[i].stop_us == 0 &&
		    plan->clients[i].period_us == 0 && plan->clients[i].resume_us == 0 &&
		    plan->clients[i].reconnect_us == 0) {
			continue; /* unused slot */
		}
		k_thread_create(&client_tids[i], client_stacks[i],
				K_THREAD_STACK_SIZEOF(client_stacks[i]), client_thread,
				(void *)(intptr_t)i, NULL, NULL, 5, 0, K_NO_WAIT);
	}
	sleep_until_us(plan->end_us);
	printk("%u P PEND t_us=%u seq=%u\n", now_us(), now_us(), seq_counter);
	for (;;) {
		k_sleep(K_MSEC(1000));
	}
	return 0;
}
