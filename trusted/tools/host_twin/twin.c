/* Host twin: a participant BMU tree, compiled natively, against a frame-level model of the
 * trusted nodes n1..n5. It writes n0.log..n5.log in the format of the Renode run, so
 * check_bms.py can judge a tree in under a second without the cluster.
 *
 *     twin <out_dir> [phase_us] [seconds]
 *
 * It is a prediction tool, never the grader: the CMUs and the PDU are modelled from
 * trusted/cmu and trusted/pdu (same pack model, same fault schedule, same log lines), the BMU
 * runs in zero CPU time, and a byte has no duration. Not modelled: CPU load, stack overflow,
 * interrupts that land in the middle of a frame, lost log lines.
 * The latencies below were read off ~/lab-runs/bms11/p0 (see README.md).
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "chain_frame.h"
#include "faults.h"
#include "pack_model.h"
#include "stimulus.h"

#define BMU_BOOT_US 1000  /* n0's clock starts this long after the trusted nodes' */
#define LINK_US 410       /* a frame's last byte reaches the next node */
#define HOP_US 200        /* the CMU's forwarding hold */
#define PDU_RX_US 200
#define PDU_RSP_US 2300
#define PHYS_US 10000
#define SLEEP_TICK_US 500 /* CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000: a sleep ends on the next tick */
#define WATCHDOG_US 500000
#define LIMITS_DELAY_US 20000
#define MAX_EVENTS 4096
#define UP 0
#define DOWN 1

int bmu_main(void);

static int64_t now;
static int64_t end_us;
static int64_t bmu_start;
static FILE *logs[6];

static void out(int node, const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vfprintf(logs[node], fmt, ap);
	va_end(ap);
	fputc('\n', logs[node]);
}

static void out_frame(int node, const char *dir, const char *line, const uint8_t *f, size_t n)
{
	fprintf(logs[node], "%s %s%st_us=%lld ", dir, line, *line ? " " : "", (long long)now);
	for (size_t i = 0; i < n; i++) {
		fprintf(logs[node], "%02x", f[i]);
	}
	fputc('\n', logs[node]);
}

/* ---- events ------------------------------------------------------------------------------ */

enum kind { EV_CMU_RX, EV_CMU_TX, EV_BMU_RX, EV_PDU_RX, EV_PDU_TX };

struct event {
	int64_t at;
	uint32_t order;
	enum kind kind;
	int node;
	int line;
	uint8_t n;
	uint8_t d[CHAIN_MAX_FRAME + 8];
};

static struct event queue[MAX_EVENTS];
static int queued;
static uint32_t order;

static void post(int64_t at, enum kind kind, int node, int line, const uint8_t *d, size_t n)
{
	struct event *e;

	if (queued == MAX_EVENTS) {
		fprintf(stderr, "twin: event queue full\n");
		exit(3);
	}
	e = &queue[queued++];
	*e = (struct event){.at = at, .order = order++, .kind = kind, .node = node, .line = line,
			    .n = (uint8_t)n};
	memcpy(e->d, d, n);
}

/* ---- n1..n4 ------------------------------------------------------------------------------ */

struct cmu {
	struct pack_state pack;
	struct pack_inputs in;
	uint8_t addr;
	struct chain_record lat;
	uint32_t lat_tick;
	uint8_t rec[CHAIN_RECORD_MAX];
	size_t rec_len;
	uint8_t masks[PACK_MODULES];
	uint32_t until;
	uint8_t logged_mask;
	uint32_t logged_until;
};
static struct cmu cmu[5];
static struct pack_params params;
static bool f4_down, f4_up, f5_n4, f5_n1, f5_n2, f8_done, f9_done;

static const char *line_name(int line)
{
	return line == UP ? "UP" : "DOWN";
}

static void cmu_send(int node, int line, bool hold, uint8_t cmd, uint8_t addr, const uint8_t *p, size_t n)
{
	uint8_t f[CHAIN_MAX_FRAME];
	size_t len = chain_frame_build(cmd, addr, p, n, f);

	post(now + (hold ? HOP_US : 100), EV_CMU_TX, node, line, f, len);
}

static struct {
	const char *name;
	int cell;
	uint16_t mv;
	const uint32_t *base;
	uint32_t from, to;
	bool on;
} sense[] = {
#define SENSE_ROW(name, cell, mv, base, from, to) {name, cell, mv, &stimulus.base, from, to, false},
	SENSE_FAULTS(SENSE_ROW)
};

static size_t encode(int node, uint8_t *to)
{
	struct cmu *c = &cmu[node];
	struct chain_record r = c->lat;

	r.addr = c->addr;
	if (node == (int)SENSE_MODULE_INDEX) {
		for (size_t i = 0; i < sizeof(sense) / sizeof(sense[0]); i++) {
			uint32_t t0 = *sense[i].base;
			bool on = c->lat_tick >= t0 + sense[i].from && c->lat_tick <= t0 + sense[i].to;

#ifdef TWIN_NO_F10 /* the stimulus of images up to bms11: F7 only */
			on = on && i == 0;
#endif
			if (on) {
				r.mv[sense[i].cell] = sense[i].mv;
			}
			if (on != sense[i].on) {
				sense[i].on = on;
				out(node, "FAULT %s %s t=%lld", sense[i].name, on ? "start" : "end",
				    (long long)now);
			}
		}
	}
	return chain_rec_encode(&r, node == 1, to);
}

static void latch(int node)
{
	struct cmu *c = &cmu[node];
	int m = node - 1;

	c->lat.seq++;
	for (int n = 0; n < 4; n++) {
		c->lat.mv[n] = pack_cell_mv(&c->pack, m * 4 + n);
	}
	c->lat.ddegc[0] = pack_temp_dc(&c->pack, m, 0);
	c->lat.ddegc[1] = pack_temp_dc(&c->pack, m, 1);
	c->lat.pack_da = pack_shunt_da(&c->pack);
	c->lat.pack_10mv = pack_voltage_10mv(&c->pack);
	c->lat.status = CHAIN_STATUS_VALID | (c->in.bleed_mask[m] ? CHAIN_STATUS_BALANCING : 0);
	c->lat_tick = c->pack.tick;
	out(node, "SNAP seq=%u tick=%u mv=%u %u %u %u dc=%d %d", c->lat.seq, c->pack.tick, c->lat.mv[0],
	    c->lat.mv[1], c->lat.mv[2], c->lat.mv[3], c->lat.ddegc[0], c->lat.ddegc[1]);
}

static void log_balance(int node, int state)
{
	const uint8_t *m = cmu[node].masks;

	out(node, "BALANCE state=%d masks=%02x %02x %02x %02x", state, m[0], m[1], m[2], m[3]);
}

static void balance(int node, const struct chain_frame *fr)
{
	struct cmu *c = &cmu[node];
	uint8_t code;

	if (fr->payload_len != 2) {
		code = 1;
		if (fr->addr == c->addr) {
			cmu_send(node, UP, false, 0xC0u | fr->cmd, c->addr, &code, 1);
		}
		return;
	}
	uint8_t rsp[2] = {fr->payload[0] & 0x0Fu, fr->payload[1]};

	if (__builtin_popcount(rsp[0]) > 2) {
		memset(c->masks, 0, sizeof(c->masks));
		c->until = 0;
		c->in.bleed_mask[node - 1] = 0;
		log_balance(node, 0);
		code = 2;
		if (fr->addr == c->addr) {
			cmu_send(node, UP, false, 0xC0u | fr->cmd, c->addr, &code, 1);
		}
		return;
	}
	if (fr->addr >= 1 && fr->addr <= PACK_MODULES) {
		c->masks[fr->addr - 1] = rsp[0];
	}
	c->until = rsp[1] == 0 ? 0 : c->pack.tick + rsp[1] * 10u;
	log_balance(node, 1);
	if (fr->addr == c->addr) {
		c->in.bleed_mask[node - 1] = rsp[0];
		cmu_send(node, UP, false, 0x80u | fr->cmd, c->addr, rsp, 2);
	}
}

static void cmu_command(int node, const struct chain_frame *fr, const uint8_t *f, size_t len)
{
	struct cmu *c = &cmu[node];
	bool last = node == 4;
	uint8_t p[CHAIN_RECORD_MAX];

	if (fr->cmd == CHAIN_CMD_AUTO_ADDRESS) {
		if (c->addr == 0 && fr->payload_len == 1) {
			c->addr = fr->payload[0];
			out(node, "ADDRESSED");
			p[0] = last ? c->addr : (uint8_t)(c->addr + 1u);
			cmu_send(node, last ? UP : DOWN, !last, last ? 0x81u : fr->cmd, last ? c->addr : 0, p, 1);
		}
		return;
	}
	if (fr->cmd == CHAIN_CMD_PING) {
		p[0] = fr->payload_len == 1 ? (uint8_t)(fr->payload[0] + 1u) : 1u;
		if (fr->addr == c->addr) {
			cmu_send(node, UP, false, (fr->payload_len == 1 ? 0x80u : 0xC0u) | fr->cmd, c->addr, p, 1);
		} else if (!last) {
			cmu_send(node, DOWN, true, fr->cmd, fr->addr, p, 1);
		} else {
			p[0] = 3;
			cmu_send(node, UP, false, 0xC0u | fr->cmd, c->addr, p, 1);
		}
		return;
	}
	bool mine = fr->cmd == CHAIN_CMD_READ_ONE && fr->addr == c->addr;

	if (!last && !mine) {
		post(now + HOP_US, EV_CMU_TX, node, DOWN, f, len);
	}
	switch (fr->cmd) {
	case CHAIN_CMD_SNAPSHOT:
		if (node == 2 && !f9_done && now > stimulus.f9_after_us) {
			f9_done = true;
			out(node, "FAULT F9 t=%lld", (long long)now);
			break;
		}
		latch(node);
		c->rec_len = encode(node, c->rec);
		break;
	case CHAIN_CMD_READ_ALL:
		if (last) {
			size_t n = encode(node, p);

			if (!f5_n4 && now > stimulus.f5_after_us) {
				f5_n4 = true;
				out(node, "FAULT F5 t=%lld", (long long)now);
				p[2] = (uint8_t)(F5_BAD_CELL_MV >> 8);
				p[3] = (uint8_t)F5_BAD_CELL_MV;
			}
			cmu_send(node, UP, false, 0x83, c->addr, p, n);
		}
		break;
	case CHAIN_CMD_READ_ONE:
		if (mine) {
			cmu_send(node, UP, false, 0x84, c->addr, p, encode(node, p));
		} else if (last) {
			p[0] = 3;
			cmu_send(node, UP, false, 0xC4, c->addr, p, 1);
		}
		break;
	case CHAIN_CMD_SET_BALANCE:
		balance(node, fr);
		break;
	default:
		if (last) {
			p[0] = 3;
			cmu_send(node, UP, false, 0xC0u | fr->cmd, c->addr, p, 1);
		}
		break;
	}
}

static void cmu_answer(int node, const struct chain_frame *fr, const uint8_t *f, size_t len)
{
	struct cmu *c = &cmu[node];

	if ((fr->cmd & 0x80u) == 0) {
		return;
	}
	if (fr->cmd == 0x83 && c->rec_len > 0 && fr->payload_len + c->rec_len <= CHAIN_MAX_PAYLOAD) {
		uint8_t p[CHAIN_MAX_PAYLOAD];
		uint8_t o[CHAIN_MAX_FRAME];
		size_t n;

		f5_n2 = f5_n2 || (node == 2 && F5_IN_ANSWER(fr->payload));
		if (node == 2 && !f8_done && f5_n2 && !F5_IN_ANSWER(fr->payload) && now > stimulus.f8_after_us) {
			f8_done = true;
			out(node, "FAULT F8 t=%lld", (long long)now);
			return;
		}
		memcpy(p, fr->payload, fr->payload_len);
		memcpy(p + fr->payload_len, c->rec, c->rec_len);
		n = chain_frame_build(fr->cmd, fr->addr, p, fr->payload_len + c->rec_len, o);
		if (node == 1 && !f5_n1 && F5_IN_ANSWER(p)) {
			f5_n1 = true;
			o[n - 1] ^= 0x5Au;
		}
		post(now + HOP_US, EV_CMU_TX, node, UP, o, n);
	} else {
		post(now + HOP_US, EV_CMU_TX, node, UP, f, len);
	}
}

static bool f4_now(void)
{
	return now >= stimulus.f4_start_us && now < stimulus.f4_end_us;
}

static void f4_mark(int node, bool active, bool *was)
{
	if (active != *was) {
		*was = active;
		out(node, "FAULT F4 %s t=%lld", active ? "start" : "end", (long long)now);
	}
}

static void cmu_rx(int node, int line, const uint8_t *f, size_t n)
{
	struct chain_frame fr;

	if (node == 3 && line == UP) {
		f4_mark(node, f4_now(), &f4_up);
		if (f4_up) {
			return;
		}
	}
	out_frame(node, "RX", line_name(line), f, n);
	if (chain_frame_parse(f, n, &fr) != 0) {
		out(node, "BAD_FRAME");
		return;
	}
	if (line == UP) {
		cmu_command(node, &fr, f, n);
	} else {
		cmu_answer(node, &fr, f, n);
	}
}

static void cmu_tx(int node, int line, const uint8_t *f, size_t n)
{
	if (node == 2 && line == DOWN) {
		f4_mark(node, f4_now(), &f4_down);
		if (f4_down) {
			return;
		}
	}
	out_frame(node, "TX", line_name(line), f, n);
	if (line == DOWN) {
		post(now + LINK_US, EV_CMU_RX, node + 1, UP, f, n);
	} else if (node > 1) {
		post(now + LINK_US, EV_CMU_RX, node - 1, DOWN, f, n);
	} else {
		post(now + LINK_US, EV_BMU_RX, 0, 0, f, n);
	}
}

static void cmu_step(int node, uint8_t contactor, uint16_t dis, uint16_t chg)
{
	struct cmu *c = &cmu[node];
	int m = node - 1;
	uint8_t applied = c->in.bleed_mask[m];

	c->in.contactor = contactor;
	c->in.dis_limit_a = dis / PACK_CURRENT_DA_SCALE;
	c->in.chg_limit_a = chg / PACK_CURRENT_DA_SCALE;
	if (applied != c->logged_mask || (applied && c->until != c->logged_until)) {
		out(node, "BLEED tick=%u mask=%u until=%u", c->pack.tick, applied, c->until);
		c->logged_mask = applied;
		c->logged_until = c->until;
	}
	pack_step(&c->pack, &params, &c->in);
	if (c->until != 0 && c->pack.tick >= c->until) {
		c->until = 0;
		memset(c->masks, 0, sizeof(c->masks));
		c->in.bleed_mask[m] = 0;
		log_balance(node, 0);
	}
	if (c->pack.tick % 10u == 0) {
		uint16_t mv[4];

		for (int n = 0; n < 4; n++) {
			mv[n] = pack_cell_mv(&c->pack, m * 4 + n);
		}
		fprintf(logs[node], "TRUTH tick=%u mv=%u %u %u %u dc=%d %d", c->pack.tick, mv[0], mv[1], mv[2],
			mv[3], pack_temp_dc(&c->pack, m, 0), pack_temp_dc(&c->pack, m, 1));
		if (node == 1) {
			fprintf(logs[node], " da=%d v10=%u", pack_current_da(&c->pack), pack_voltage_10mv(&c->pack));
		}
		fputc('\n', logs[node]);
	}
}

/* ---- n5 ---------------------------------------------------------------------------------- */

static struct {
	struct pack_state pack;
	struct pack_inputs in;
	uint8_t state;
	uint32_t bus;
	bool f6_used, relay_stuck, pending, watched;
	uint16_t dis, chg, next_dis, next_chg;
	int64_t apply_at, last_limits;
} pdu;

static void pdu_answer(uint8_t cmd, const uint8_t *p, size_t n)
{
	uint8_t f[CHAIN_MAX_FRAME];
	size_t len = chain_frame_build(0x80u | cmd, 0, p, n, f);

	post(now + PDU_RSP_US, EV_PDU_TX, 5, 0, f, len);
}

static void pdu_state(uint8_t want)
{
	if (want != pdu.state) {
		if (want == 0 && pdu.state >= 2) {
			out(5, "OPEN t=%lld", (long long)now);
		}
		pdu.state = want;
		out(5, "CONT state=%u bus=%u", want, pdu.bus);
	}
}

static void pdu_rx(const uint8_t *f, size_t n)
{
	struct chain_frame fr;
	const uint8_t *p;
	uint8_t r[4];

	out_frame(5, "RX", "", f, n);
	if (chain_frame_parse(f, n, &fr) != 0 || fr.addr != 0) {
		out(5, "PDU_BAD");
		return;
	}
	p = fr.payload;
	if (fr.cmd == 0x10 && fr.payload_len == 1 && p[0] <= 3) {
		uint8_t want = p[0];

		if (want == 1 && pdu.state != 1) {
			pdu.relay_stuck = !pdu.f6_used;
			pdu.f6_used = true;
		} else if (want >= 2) {
			pdu.relay_stuck = false;
		}
		if (want >= 2 && pack_voltage_10mv(&pdu.pack) * 9u > pdu.bus * 10u) {
			out(5, "INRUSH_BLOCKED");
			want = 1;
		}
		r[0] = want;
		r[1] = (uint8_t)(pdu.bus >> 8);
		r[2] = (uint8_t)pdu.bus;
		pdu_state(want);
		pdu_answer(fr.cmd, r, 3);
	} else if (fr.cmd == 0x11 && fr.payload_len == 4) {
		pdu.next_dis = (uint16_t)(p[0] << 8 | p[1]);
		pdu.next_chg = (uint16_t)(p[2] << 8 | p[3]);
		pdu.pending = pdu.watched = true;
		pdu.apply_at = now + LIMITS_DELAY_US;
		pdu.last_limits = now;
		out(5, "LIMITS dis=%u chg=%u", pdu.next_dis, pdu.next_chg);
		pdu_answer(fr.cmd, p, 4);
	} else if (fr.cmd == 0x12 && fr.payload_len == 9) {
		int16_t dem = (int16_t)(pack_demand_a(&params, pdu.pack.tick) * PACK_CURRENT_DA_SCALE);

		out(5, "STATUS soc=%u min=%u max=%u t=%d flags=%u", p[0] << 8 | p[1], p[2] << 8 | p[3],
		    p[4] << 8 | p[5], (int16_t)(p[6] << 8 | p[7]), p[8]);
		r[0] = (uint8_t)((uint16_t)dem >> 8);
		r[1] = (uint8_t)dem;
		pdu_answer(fr.cmd, r, 2);
	} else if (fr.cmd == 0x13 && fr.payload_len == 0) {
		int16_t cur = pack_current_da(&pdu.pack);

		r[0] = (uint8_t)(pdu.bus >> 8);
		r[1] = (uint8_t)pdu.bus;
		r[2] = (uint8_t)((uint16_t)cur >> 8);
		r[3] = (uint8_t)cur;
		pdu_answer(fr.cmd, r, 4);
	} else {
		out(5, "PDU_BAD");
	}
}

static void physics(void)
{
	uint32_t pv;
	uint32_t k = pdu.pack.tick;

	if (pdu.pending && now >= pdu.apply_at) {
		pdu.dis = pdu.next_dis;
		pdu.chg = pdu.next_chg;
		pdu.pending = false;
	}
	if (pdu.watched && !pdu.pending && now - pdu.last_limits >= WATCHDOG_US) {
		pdu.watched = false;
		out(5, "WATCHDOG");
		pdu_state(0);
	}
	pdu.in.contactor = pdu.state;
	pdu.in.dis_limit_a = pdu.dis / PACK_CURRENT_DA_SCALE;
	pdu.in.chg_limit_a = pdu.chg / PACK_CURRENT_DA_SCALE;
	pack_step(&pdu.pack, &params, &pdu.in);
	out(5, "APPLY tick=%u c=%u dis=%u chg=%u i=%d", k, pdu.state, pdu.dis, pdu.chg,
	    pack_current_da(&pdu.pack));
	out(5, "PHYS tick=%u c=%u dis=%u chg=%u", k, pdu.state, pdu.dis, pdu.chg);
	pv = pack_voltage_10mv(&pdu.pack);
	if (pdu.state == 1 && !pdu.relay_stuck) {
		pdu.bus += pv > pdu.bus ? (pv - pdu.bus + 5u) / 6u : 0u;
	} else {
		pdu.bus = pdu.state >= 2 ? pv : 0u;
	}
	for (int node = 1; node <= 4; node++) {
		cmu_step(node, pdu.state, pdu.dis, pdu.chg);
	}
}

/* ---- n0: the virtual clock and the UARTs ------------------------------------------------- */

const struct device twin_dev_usart3 = {0}, twin_dev_usart1 = {1};
static struct {
	uint8_t tx[256];
	size_t tx_n;
	uint8_t fifo[CHAIN_MAX_FRAME + 8];
	size_t got, len;
	uart_irq_callback_user_data_t cb;
	void *user;
	bool enabled;
} uart[2];
static struct k_timer *timers;
static int64_t next_phys = PHYS_US / 10;

static void flush(int line)
{
	size_t n = uart[line].tx_n;

	if (n > 0) {
		uart[line].tx_n = 0;
		if (n > CHAIN_MAX_FRAME) {
			n = CHAIN_MAX_FRAME;
		}
		post(now + (line == 0 ? LINK_US : PDU_RX_US), line == 0 ? EV_CMU_RX : EV_PDU_RX,
		     line == 0 ? 1 : 5, UP, uart[line].tx, n);
	}
}

void uart_poll_out(const struct device *d, uint8_t b)
{
	int l = d->line;

	uart[l].tx[uart[l].tx_n++] = b;
	if ((uart[l].tx_n >= 4 && uart[l].tx_n >= uart[l].tx[1] + 4u) || uart[l].tx_n == sizeof(uart[l].tx)) {
		flush(l);
	}
}

int uart_configure(const struct device *d, const struct uart_config *c)
{
	(void)d;
	(void)c;
	return 0;
}

int uart_irq_callback_user_data_set(const struct device *d, uart_irq_callback_user_data_t cb, void *u)
{
	uart[d->line].cb = cb;
	uart[d->line].user = u;
	return 0;
}

void uart_irq_rx_enable(const struct device *d)
{
	uart[d->line].enabled = true;
}

int uart_irq_update(const struct device *d)
{
	(void)d;
	return 1;
}

int uart_irq_rx_ready(const struct device *d)
{
	return uart[d->line].got < uart[d->line].len;
}

int uart_fifo_read(const struct device *d, uint8_t *b, int n)
{
	if (n < 1 || !uart_irq_rx_ready(d)) {
		return 0;
	}
	*b = uart[d->line].fifo[uart[d->line].got++];
	return 1;
}

static void bmu_rx(int line, const uint8_t *f, size_t n)
{
	if (uart[line].cb != NULL && uart[line].enabled) {
		memcpy(uart[line].fifo, f, n);
		uart[line].got = 0;
		uart[line].len = n;
		uart[line].cb(line == 0 ? &twin_dev_usart3 : &twin_dev_usart1, uart[line].user);
	}
}

int printk(const char *fmt, ...)
{
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vfprintf(logs[0], fmt, ap);
	va_end(ap);
	return n;
}

static void finish(void)
{
	for (int i = 0; i < 6; i++) {
		fclose(logs[i]);
	}
	exit(0);
}

/* Run everything due up to and including `until`, in time order, then set the clock there. */
static void advance(int64_t until)
{
	flush(0);
	flush(1);
	for (;;) {
		int64_t at = next_phys;
		int best = -1;
		struct k_timer *timer = NULL;

		for (int i = 0; i < queued; i++) {
			if (queue[i].at < at ||
			    (best >= 0 && queue[i].at == at && queue[i].order < queue[best].order)) {
				at = queue[i].at;
				best = i;
			}
		}
		for (struct k_timer *t = timers; t != NULL; t = t->link) {
			if (t->next_us >= 0 && t->next_us < at) {
				at = t->next_us;
				timer = t;
			}
		}
		if (at > until || at > end_us) {
			break;
		}
		if (at > now) {
			now = at;
		}
		if (timer != NULL) {
			timer->next_us = timer->period_us > 0 ? timer->next_us + timer->period_us : -1;
			timer->fn(timer);
			flush(0);
			flush(1);
		} else if (best >= 0) {
			struct event e = queue[best];

			queue[best] = queue[--queued];
			switch (e.kind) {
			case EV_CMU_RX:
				cmu_rx(e.node, e.line, e.d, e.n);
				break;
			case EV_CMU_TX:
				cmu_tx(e.node, e.line, e.d, e.n);
				break;
			case EV_BMU_RX:
				bmu_rx(0, e.d, e.n);
				break;
			case EV_PDU_RX:
				pdu_rx(e.d, e.n);
				break;
			case EV_PDU_TX:
				out_frame(5, "TX", "", e.d, e.n);
				bmu_rx(1, e.d, e.n);
				break;
			}
		} else {
			physics();
			next_phys += PHYS_US;
		}
	}
	if (until >= end_us) {
		finish();
	}
	now = until;
}

int64_t k_uptime_get(void)
{
	return (now - bmu_start) / 1000;
}

uint64_t k_cycle_get_64(void)
{
	return (uint64_t)(now - bmu_start);
}

int32_t k_sleep(k_timeout_t t)
{
	int64_t local = now - bmu_start;

	if (t.us < 0) {
		advance(end_us);
	}
	/* Zephyr rounds a sleep up and ends it on a tick after the next one. */
	local = (local / SLEEP_TICK_US + 1) * SLEEP_TICK_US + (t.us + SLEEP_TICK_US - 1) / SLEEP_TICK_US * SLEEP_TICK_US;
	advance(bmu_start + local);
	return 0;
}

void k_busy_wait(uint32_t us)
{
	advance(now + us);
}

void k_timer_init(struct k_timer *t, k_timer_expiry_t fn, k_timer_expiry_t stop)
{
	(void)stop;
	memset(t, 0, sizeof(*t));
	t->fn = fn;
	t->next_us = -1;
	t->link = timers;
	timers = t;
}

void k_timer_start(struct k_timer *t, k_timeout_t first, k_timeout_t period)
{
	t->next_us = now + first.us;
	t->period_us = period.us;
}

void k_timer_stop(struct k_timer *t)
{
	t->next_us = -1;
}

/* The words of stimulus.py --words; none is the fixed stimulus. */
static void load_stimulus(const char *text)
{
	uint32_t words[STIMULUS_WORDS] = {0};
	char *next;

	for (size_t i = 0; text != NULL && i < STIMULUS_WORDS; i++, text = next) {
		words[i] = (uint32_t)strtoul(text, &next, 10);
	}
	if (!stimulus_load(words) && text != NULL) {
		fprintf(stderr, "twin: TWIN_STIM is not a stimulus\n");
		exit(2);
	}
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		fprintf(stderr, "usage: twin <out_dir> [phase_us] [seconds]\n");
		return 2;
	}
	for (int i = 0; i < 6; i++) {
		char path[1024];

		snprintf(path, sizeof(path), "%s/n%d.log", argv[1], i);
		logs[i] = fopen(path, "w");
		if (logs[i] == NULL) {
			perror(path);
			return 2;
		}
	}
	bmu_start = BMU_BOOT_US + (argc > 2 ? atoll(argv[2]) : 0);
	/* gen_resc.py runs the phase first and then the whole time with n0 awake */
	end_us = (int64_t)((argc > 3 ? atof(argv[3]) : 41.0) * 1e6) + (argc > 2 ? atoll(argv[2]) : 0);
	load_stimulus(getenv("TWIN_STIM"));
	stimulus_pack_params(&params);
	pack_init(&pdu.pack, &params);
	pdu.dis = 600;
	pdu.chg = 120;
	for (int i = 1; i <= 4; i++) {
		pack_init(&cmu[i].pack, &params);
	}
	for (int i = 1; i <= 4; i++) {
		out(i, "C READY n%d", i);
		out(i, "STIM seed=%u sum=%08x", stimulus.seed, stimulus.sum);
	}
	out(5, "C READY");
	out(5, "STIM seed=%u sum=%08x", stimulus.seed, stimulus.sum);
	advance(bmu_start);
	bmu_main();
	advance(end_us);
	return 0;
}
