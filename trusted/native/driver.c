/* The participant's pure functions behind labkit.hostjudge: each call returns raw values, and the
 * cases and verdict stay in suite.py on the grader's side. Compiled with the participant's module
 * sources and run as the participant user. */
#include <string.h>

#include "labkit_producer.h"

#include "obc_bench.h"
#include "obc_modules.h"

/* Given trusted code: CRC-32 and HMAC-SHA-256. */
#include "crc32.c"
#include "hmac_sha256.c"

/* Host MRAM: two copies of obc_record and the configuration page. record.c only uses
 * mram_read/mram_write; mram_config keeps the interface complete for a participant that calls it. */
static struct obc_record host_copies[2];
static const struct mram_config host_config = {
	.magic = 0x31435343u,
};

const struct mram_config *mram_config(void)
{
	return &host_config;
}

void mram_write(enum mram_copy c, const struct obc_record *r)
{
	host_copies[c] = *r;
}

void mram_read(enum mram_copy c, struct obc_record *r)
{
	*r = host_copies[c];
}

static const struct obc_record *copy_at(int c)
{
	return &host_copies[c == 0 ? 0 : 1];
}

/* ---- CCSDS packets ------------------------------------------------------------------------ */

static void build(const lk_args *in)
{
	uint8_t out[64];
	uint16_t seq = (uint16_t)lk_int(in, 2);

	memset(out, 0xEE, sizeof(out));
	size_t len = ccsds_build(out, (uint8_t)lk_int(in, 0), lk_bytes(in, 1), lk_len(in, 1), &seq);
	lk_ret_bytes(out, len <= sizeof(out) ? len : 0u);
	lk_ret_u64(seq);
	lk_ret_u64((uint64_t)len);
}

static void parse(const lk_args *in)
{
	struct ccsds_hdr h;
	uint8_t buf[512];

	memset(&h, 0, sizeof(h));
	size_t n = lk_len(in, 0);
	if (n > sizeof(buf)) {
		n = sizeof(buf);
	}
	memcpy(buf, lk_bytes(in, 0), n);
	int code = ccsds_parse(buf, n, &h);
	lk_ret_i64(code);
	lk_ret_u64(h.version);
	lk_ret_u64(h.type);
	lk_ret_u64(h.sec_hdr);
	lk_ret_u64(h.seq_flags);
	lk_ret_u64(h.apid);
	lk_ret_u64(h.seq_count);
	lk_ret_u64(h.length);
}

/* ---- telecommands ------------------------------------------------------------------------- */

static void tc(const lk_args *in)
{
	struct tc_state s;
	struct tc out;
	uint8_t buf[512];

	memset(&s, 0, sizeof(s));
	memset(&out, 0, sizeof(out));
	memcpy(s.key, lk_bytes(in, 0), 16);
	s.last_counter = (uint32_t)lk_int(in, 1);
	s.mode = (enum obc_mode)lk_int(in, 2);
	s.soc = (uint8_t)lk_int(in, 3);
	size_t n = lk_len(in, 4);
	if (n > sizeof(buf)) {
		n = sizeof(buf);
	}
	memcpy(buf, lk_bytes(in, 4), n);
	enum tc_code code = tc_check(&s, buf, n, &out);
	lk_ret_u64((uint64_t)code);
	lk_ret_u64(out.counter);
	lk_ret_u64(out.opcode);
	lk_ret_u64(out.arg);
	lk_ret_u64(s.last_counter);
}

/* ---- modes -------------------------------------------------------------------------------- */

/* Each event is 4 bytes little-endian: flags (bit0 eps_new, bit1 rate_new, bit2 leave_safe),
 * soc, rate_x100 (u16). */
static void modes_run(const lk_args *in)
{
	struct modes m;
	const uint8_t *events = lk_bytes(in, 0);
	size_t len = lk_len(in, 0);

	memset(&m, 0, sizeof(m));
	m.mode = MODE_DETUMBLE;
	for (size_t i = 0; i + 4u <= len; i += 4u) {
		struct obc_inputs inp;
		uint8_t flags = events[i];

		memset(&inp, 0, sizeof(inp));
		inp.eps_new = (flags & 1u) != 0u;
		inp.rate_new = (flags & 2u) != 0u;
		inp.leave_safe = (flags & 4u) != 0u;
		inp.soc = events[i + 1u];
		inp.rate_x100 = (uint16_t)(events[i + 2u] | ((uint16_t)events[i + 3u] << 8));
		(void)modes_step(&m, &inp);
	}
	lk_ret_u64((uint64_t)m.mode);
}

static void switches(const lk_args *in)
{
	struct obc_inputs inp;
	struct switches sw;

	memset(&inp, 0, sizeof(inp));
	inp.sun = lk_int(in, 1) != 0;
	sw = modes_switches((enum obc_mode)lk_int(in, 0), &inp, lk_int(in, 2) != 0);
	lk_ret_u64(sw.adcs ? 1u : 0u);
	lk_ret_u64(sw.heater ? 1u : 0u);
	lk_ret_u64(sw.payload ? 1u : 0u);
}

#if CS_LEVEL >= 2
/* ---- level 2: planner --------------------------------------------------------------------- */

static void planner(const lk_args *in)
{
	struct planner p;
	struct obc_inputs inp;

	memset(&p, 0, sizeof(p));
	memset(&inp, 0, sizeof(inp));
	p.on = lk_int(in, 0) != 0;
	inp.soc = (uint8_t)lk_int(in, 1);
	inp.sun = lk_int(in, 2) != 0;
	inp.eclipse_entry_ds = (uint16_t)lk_int(in, 3);
	inp.eclipse_exit_ds = (uint16_t)lk_int(in, 4);
	inp.rate_x100 = (uint16_t)lk_int(in, 5);
	inp.payload_w10 = (uint8_t)lk_int(in, 6);
	inp.array_w10 = inp.sun ? 45 : 0; /* what the array reports: 4.5 W in sun, nothing in eclipse */
	bool on = planner_payload(&p, &inp);
	lk_ret_u64(on ? 1u : 0u);
	lk_ret_u64(p.on ? 1u : 0u);
}

/* ---- level 2: record ---------------------------------------------------------------------- */

static void record_store_call(const lk_args *in)
{
	struct obc_record r;

	memset(&r, 0, sizeof(r));
	r.counter = (uint32_t)lk_int(in, 0);
	r.seq = (uint16_t)lk_int(in, 1);
	r.mode = (uint8_t)lk_int(in, 2);
	record_store(&r);
	lk_ret_bytes(copy_at(0), sizeof(struct obc_record));
	lk_ret_bytes(copy_at(1), sizeof(struct obc_record));
}

static void record_load_call(const lk_args *in)
{
	struct obc_record r;

	(void)in;
	memset(&r, 0, sizeof(r));
	bool ok = record_load(&r);
	lk_ret_u64(ok ? 1u : 0u);
	lk_ret_u64(r.generation);
	lk_ret_u64(r.counter);
	lk_ret_u64(r.seq);
	lk_ret_u64(r.mode);
	lk_ret_u64(r.reserved);
	lk_ret_u64(r.crc);
}

static void record_flip_call(const lk_args *in)
{
	uint8_t *raw = (uint8_t *)&host_copies[0];
	int copy = (int)lk_int(in, 0);
	int offset = (int)lk_int(in, 1);
	int bit = (int)lk_int(in, 2);
	int c = copy == 0 ? 0 : 1;

	raw[c * (int)sizeof(struct obc_record) + offset] ^= (uint8_t)(1u << bit);
	lk_ret_u64(0);
}

static void record_copy_call(const lk_args *in)
{
	int src = (int)lk_int(in, 0) == 0 ? 0 : 1;
	int dst = (int)lk_int(in, 1) == 0 ? 0 : 1;

	host_copies[dst] = host_copies[src];
	lk_ret_u64(0);
}

static void record_set_call(const lk_args *in)
{
	int dst = (int)lk_int(in, 0) == 0 ? 0 : 1;

	if (lk_len(in, 1) == sizeof(struct obc_record)) {
		memcpy(&host_copies[dst], lk_bytes(in, 1), sizeof(struct obc_record));
	}
	lk_ret_u64(0);
}

static void record_save_call(const lk_args *in)
{
	static struct obc_record saved[2];

	if (lk_int(in, 0) == 0) {
		saved[0] = host_copies[0];
		saved[1] = host_copies[1];
	} else {
		int which = (int)lk_int(in, 1) == 0 ? 0 : 1;
		int src = (int)lk_int(in, 2) == 0 ? 0 : 1;
		host_copies[which] = saved[src];
	}
	lk_ret_u64(0);
}

/* Self-contained one-copy-damaged case: store one record with the given fields, flip one bit in
 * one copy, then load. Returns ok, generation, counter, seq, mode, reserved, crc. */
static void record_flip_case(const lk_args *in)
{
	struct obc_record r, got;
	uint8_t *raw = (uint8_t *)host_copies;
	int copy = (int)lk_int(in, 0) == 0 ? 0 : 1;
	int offset = (int)lk_int(in, 1);
	int bit = (int)lk_int(in, 2);

	memset(&r, 0, sizeof(r));
	r.counter = (uint32_t)lk_int(in, 3);
	r.seq = (uint16_t)lk_int(in, 4);
	r.mode = (uint8_t)lk_int(in, 5);
	record_store(&r);
	raw[copy * (int)sizeof(struct obc_record) + offset] ^= (uint8_t)(1u << bit);
	memset(&got, 0, sizeof(got));
	bool ok = record_load(&got);
	lk_ret_u64(ok ? 1u : 0u);
	lk_ret_u64(got.counter);
	lk_ret_u64(got.seq);
	lk_ret_u64(got.mode);
}

/* Store old, save; store new; damage one copy of the new record (flip a bit in it); load. The
 * other copy must still give the new state. Returns ok, counter, seq, mode. */
static void record_two_store_case(const lk_args *in)
{
	struct obc_record r, got;
	static struct obc_record old[2];
	int copy = (int)lk_int(in, 0) == 0 ? 0 : 1;
	uint8_t *raw = (uint8_t *)host_copies;

	memset(&r, 0, sizeof(r));
	r.counter = 100u;
	r.seq = 5u;
	r.mode = 1u;
	record_store(&r);
	old[0] = host_copies[0];
	old[1] = host_copies[1];
	memset(&r, 0, sizeof(r));
	r.counter = 101u;
	r.seq = 6u;
	r.mode = 2u;
	record_store(&r);
	if (lk_int(in, 1) == 1) {
		/* stale older copy beside the newer one */
		host_copies[copy] = old[copy];
	} else {
		raw[copy * (int)sizeof(struct obc_record) + 4] ^= 1u;
	}
	memset(&got, 0, sizeof(got));
	bool ok = record_load(&got);
	lk_ret_u64(ok ? 1u : 0u);
	lk_ret_u64(got.counter);
	lk_ret_u64(got.seq);
	lk_ret_u64(got.mode);
}

#endif /* CS_LEVEL >= 2 */

static const lk_call calls[] = {
	{"build", build}, {"parse", parse}, {"tc", tc}, {"modes_run", modes_run},
	{"switches", switches},
#if CS_LEVEL >= 2
	{"planner", planner},
	{"record_store", record_store_call}, {"record_load", record_load_call},
	{"record_flip", record_flip_call}, {"record_copy", record_copy_call},
	{"record_set", record_set_call}, {"record_save", record_save_call},
	{"record_flip_case", record_flip_case}, {"record_two_store_case", record_two_store_case},
#endif
};

int main(void)
{
	return lk_serve(calls, sizeof(calls) / sizeof(calls[0]));
}
