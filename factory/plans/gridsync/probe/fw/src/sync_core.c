/* GridSync spike firmware core: pure C, no Zephyr dependency. */
#include "sync_core.h"
#include <string.h>

static int64_t g_known_asym;

static uint16_t rd16(const uint8_t *p) { return (uint16_t)((p[0] << 8) | p[1]); }
static uint32_t rd32(const uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}
static int64_t rd64s(const uint8_t *p)
{
	uint64_t v = 0;
	for (int i = 0; i < 8; i++) {
		v = (v << 8) | p[i];
	}
	return (int64_t)v;
}
static uint64_t rd48(const uint8_t *p)
{
	uint64_t v = 0;
	for (int i = 0; i < 6; i++) {
		v = (v << 8) | p[i];
	}
	return v;
}
static void wr16(uint8_t *p, uint16_t v) { p[0] = v >> 8; p[1] = v & 0xff; }
static void wr64s(uint8_t *p, int64_t v)
{
	uint64_t u = (uint64_t)v;

	for (int i = 0; i < 8; i++) {
		p[7 - i] = (uint8_t)(u >> (8 * i));
	}
}
static uint64_t rd_ts(const uint8_t *p)
{
	return rd48(p) * 1000000000ull + rd32(p + 6);
}
static int64_t tdiv(int64_t a, int64_t b) { return a / b; } /* C truncates toward zero */

static size_t build_header(uint8_t *b, uint8_t mtype, size_t len, int64_t corr_ns,
			   const uint8_t id[8], uint16_t seq, uint16_t flags, uint8_t ctrl)
{
	memset(b, 0, len);
	b[0] = mtype & 0x0f;
	b[1] = 0x02;
	wr16(b + 2, (uint16_t)len);
	b[4] = 0;
	wr16(b + 6, flags);
	wr64s(b + 8, corr_ns * 65536);
	memcpy(b + 20, id, 8);
	wr16(b + 28, 1);
	wr16(b + 30, seq);
	b[32] = ctrl;
	return len;
}

void gs_init(struct gs_fw *s, const uint8_t own_id[8], int64_t known_asym)
{
	memset(s, 0, sizeof(*s));
	memcpy(s->own_id, own_id, 8);
	g_known_asym = known_asym;
}

size_t gs_build_delay_req(uint8_t *buf, const uint8_t own[8], const uint8_t master[8],
			  uint16_t seq)
{
	build_header(buf, GS_MSG_DELAY_REQ, 52, 0, own, seq, 0, 1);
	/* originTimestamp body 34..43 stays zero; target clockIdentity trailer 44..51 */
	memcpy(buf + 44, master, 8);
	return 52;
}

static void gs_sample(struct gs_fw *s, int64_t ms, int64_t sm,
		      const struct gs_ops *ops)
{
	int64_t delay_s, delay, raw_off, off, integ, adj;
	int64_t tmp[8];

	s->samples++;
	delay_s = tdiv(ms + sm, 2);
	if (s->del_cnt == 8) {
		memmove(s->del_h, s->del_h + 1, 7 * sizeof(int64_t));
		s->del_cnt = 7;
	}
	s->del_h[s->del_cnt++] = delay_s;
	delay = s->del_h[0];
	for (int i = 1; i < s->del_cnt; i++) {
		if (s->del_h[i] < delay) {
			delay = s->del_h[i];
		}
	}
	raw_off = ms - delay - g_known_asym;
	if (!s->stepped) {
		ops->write_step(ops->ctx, -raw_off);
		s->steps++;
		s->stepped = 1;
		s->del_cnt = 0;
		s->off_cnt = 0;
		return;
	}
	if (s->off_cnt == 5) {
		memmove(s->off_h, s->off_h + 1, 4 * sizeof(int64_t));
		s->off_cnt = 4;
	}
	s->off_h[s->off_cnt++] = raw_off;
	for (int i = 0; i < s->off_cnt; i++) {
		tmp[i] = s->off_h[i];
	}
	for (int i = 1; i < s->off_cnt; i++) {
		int64_t v = tmp[i];
		int j = i - 1;

		while (j >= 0 && tmp[j] > v) {
			tmp[j + 1] = tmp[j];
			j--;
		}
		tmp[j + 1] = v;
	}
	off = tmp[s->off_cnt / 2];
	integ = s->integ - tdiv(off, 4);
	if (integ > 100000) {
		integ = 100000;
	} else if (integ < -100000) {
		integ = -100000;
	}
	s->integ = integ;
	adj = integ - tdiv(off * 28, 10);
	if (adj > 100000) {
		adj = 100000;
	} else if (adj < -100000) {
		adj = -100000;
	}
	if (s->quality != 0) {
		if (adj > integ + 40000) {
			adj = integ + 40000;
		} else if (adj < integ - 40000) {
			adj = integ - 40000;
		}
	}
	s->adj = (int32_t)adj;
	ops->write_adj(ops->ctx, s->adj);
	if (off < 400 && off > -400) {
		s->good++;
	} else {
		s->good = 0;
	}
	if (s->good >= 8) {
		s->quality = 1;
	} else if ((off > 800 || off < -800) && s->quality == 1) {
		s->quality = 2;
	}
}

int gs_rx_frame(struct gs_fw *s, const uint8_t *d, size_t len, uint64_t stamp,
		const struct gs_ops *ops)
{
	uint8_t mtype;
	uint16_t seq;
	int64_t cf, ms, sm;
	uint64_t ts;

	if (len < 34) {
		return 0;
	}
	mtype = d[0] & 0x0f;
	if (d[1] != 0x02 || d[4] != 0 || rd16(d + 2) != len) {
		return 0;
	}
	seq = rd16(d + 30);
	if (s->last_source_phc != 0 &&
	    (int64_t)stamp - (int64_t)s->last_source_phc > 1500000000LL) {
		if (s->quality == 1) {
			s->quality = 2;
		}
		s->good = 0;
		s->off_cnt = 0;
		s->del_cnt = 0;
		s->source_ok = 0;
	}
	s->last_source_phc = stamp;
	s->source_ok = 1;
	if (mtype == GS_MSG_SYNC) {
		memcpy(s->master_id, d + 20, 8);
		s->pending_sync = 1;
		s->sync_seq = seq;
		s->t2 = stamp;
		s->corr_sync = tdiv(rd64s(d + 8), 65536);
	} else if (mtype == GS_MSG_FOLLOW_UP) {
		uint8_t tx[GS_FRAME_MAX];
		size_t tl;

		if (len < 44 || !s->pending_sync || seq != s->sync_seq) {
			return 0;
		}
		ts = rd_ts(d + 34);
		cf = tdiv(rd64s(d + 8), 65536);
		ms = (int64_t)s->t2 - (int64_t)ts - s->corr_sync - cf;
		s->pending_sync = 0;
		tl = gs_build_delay_req(tx, s->own_id, s->master_id, seq);
		if (ops->tx_send(ops->ctx, tx, tl, &s->t3)) {
			s->pending_req = 1;
			s->req_seq = seq;
			s->ms = ms;
		}
	} else if (mtype == GS_MSG_DELAY_RESP) {
		if (len < 44 || !s->pending_req || seq != s->req_seq) {
			return 0;
		}
		ts = rd_ts(d + 34);
		cf = tdiv(rd64s(d + 8), 65536);
		sm = (int64_t)ts - (int64_t)s->t3 - cf;
		s->pending_req = 0;
		gs_sample(s, s->ms, sm, ops);
	} else if (mtype == GS_MSG_ANNOUNCE) {
		if (len >= 64) {
			memcpy(s->master_id, d + 20, 8);
		}
	}
	return 1;
}

void gs_timeout(struct gs_fw *s, uint64_t now_phc, const struct gs_ops *ops)
{
	int64_t diff;

	if (s->last_source_phc == 0) {
		return;
	}
	diff = (int64_t)(now_phc - s->last_source_phc);
	if (diff > 1500000000LL) {
		if (s->source_ok) {
			s->source_ok = 0;
			if (s->quality == 1) {
				s->quality = 2;
			}
			s->good = 0;
			s->off_cnt = 0;
			s->del_cnt = 0;
		}
		if (s->adj != (int32_t)s->integ) {
			s->adj = (int32_t)s->integ;
			ops->write_adj(ops->ctx, s->adj);
		}
	}
}
