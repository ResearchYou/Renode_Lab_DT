/* The participant's functions behind labkit's judge: every call returns what they returned. The cases
 * are in suite.py, on the grader's side. */
#include "labkit_producer.h"

#include "gridsync.h"
#if GS_LEVEL >= 2
#include "sources.h"
#endif

static struct exchange exchange;
static struct servo servo;
static struct quality quality;

static void parse(const lk_args *in)
{
	struct ptp_msg m;

	memset(&m, 0, sizeof(m));
	int code = ptp_parse(lk_bytes(in, 0), lk_len(in, 0), &m);

	lk_ret_i64(code < 0 ? -1 : code);
	lk_ret_u64(m.type);
	lk_ret_u64(m.domain);
	lk_ret_u64(m.seq);
	lk_ret_i64(m.correction_ns);
	lk_ret_bytes(m.source, sizeof(m.source));
	lk_ret_u64(m.time_ns);
	lk_ret_bytes(m.requester, sizeof(m.requester));
	lk_ret_u64(m.announce.priority1);
	lk_ret_u64(m.announce.clock_class);
	lk_ret_u64(m.announce.accuracy);
	lk_ret_u64(m.announce.variance);
	lk_ret_u64(m.announce.priority2);
	lk_ret_bytes(m.announce.identity, sizeof(m.announce.identity));
}

static void request(const lk_args *in)
{
	uint8_t buf[PTP_REQ_LEN];

	memset(buf, 0xEE, sizeof(buf));
	size_t len = ptp_build_delay_req(buf, lk_bytes(in, 0), lk_bytes(in, 1), (uint16_t)lk_int(in, 2));

	lk_ret_bytes(buf, len <= sizeof(buf) ? len : 0u);
}

static void x_start(const lk_args *in)
{
#ifndef __arm__
	gc_host_set_cable_asymmetry_ns(0);
#endif
	memset(&exchange, 0, sizeof(exchange));
	exchange_start(&exchange, lk_bytes(in, 0), lk_bytes(in, 1));
}

/* type, domain, seq, correction, source, time, requester, rx stamp -> send a request?, sample?, ms, sm */
static void x_rx(const lk_args *in)
{
	struct ptp_msg m;
	struct sample s = {0};

	memset(&m, 0, sizeof(m));
	m.type = (uint8_t)lk_int(in, 0);
	m.domain = (uint8_t)lk_int(in, 1);
	m.seq = (uint16_t)lk_int(in, 2);
	m.correction_ns = lk_int(in, 3);
	memcpy(m.source, lk_bytes(in, 4), PTP_ID_LEN);
	m.time_ns = (uint64_t)lk_int(in, 5);
	memcpy(m.requester, lk_bytes(in, 6), PTP_ID_LEN);
	lk_ret_u64(exchange_rx(&exchange, &m, (uint64_t)lk_int(in, 7)));
	bool done = exchange_sample(&exchange, &s);

	lk_ret_u64(done);
	lk_ret_i64(done ? s.ms_ns : 0);
	lk_ret_i64(done ? s.sm_ns : 0);
}

static void x_sent(const lk_args *in)
{
	exchange_sent(&exchange, (uint16_t)lk_int(in, 0), (uint64_t)lk_int(in, 1));
}

static void offset(const lk_args *in)
{
	struct sample s = {.ms_ns = lk_int(in, 0), .sm_ns = lk_int(in, 1)};

#ifndef __arm__
	gc_host_set_cable_asymmetry_ns(0);
#endif
	lk_ret_i64(exchange_offset(&s));
}

/* offset, times -> step?, step_ns, rate_ppb of the last call */
static void servo_run(const lk_args *in)
{
	struct servo_out out = {0};

	for (int64_t i = 0; i < lk_int(in, 1); i++) {
		memset(&out, 0, sizeof(out));
		servo_update(&servo, lk_int(in, 0), &out);
	}
	lk_ret_u64(out.step);
	lk_ret_i64(out.step ? out.step_ns : 0);
	lk_ret_i64(out.step ? 0 : out.rate_ppb);
}

/* offset, times -> the last answer */
static void quality_run(const lk_args *in)
{
	enum gc_quality q = GC_UNSYNC;

	for (int64_t i = 0; i < lk_int(in, 1); i++) {
		q = quality_update(&quality, lk_int(in, 0));
	}
	lk_ret_u64((unsigned int)q);
}

#if GS_LEVEL >= 2
static struct filter filter;
static struct masters masters;

static void grade(struct announce *a, const uint8_t *b)
{
	a->priority1 = b[0];
	a->clock_class = b[1];
	a->accuracy = b[2];
	a->variance = (uint16_t)(b[3] << 8 | b[4]);
	a->priority2 = b[5];
	memcpy(a->identity, b + 6, 8);
}

static void compare(const lk_args *in)
{
	struct announce a, b;

	grade(&a, lk_bytes(in, 0));
	grade(&b, lk_bytes(in, 1));
	int order = bmca_compare(&a, &b);

	lk_ret_i64(order < 0 ? -1 : order > 0);
}

/* source, grade, now */
static void m_announce(const lk_args *in)
{
	struct ptp_msg m;

	memset(&m, 0, sizeof(m));
	m.type = PTP_ANNOUNCE;
	memcpy(m.source, lk_bytes(in, 0), PTP_ID_LEN);
	grade(&m.announce, lk_bytes(in, 1));
	masters_announce(&masters, &m, (uint32_t)lk_int(in, 2));
}

static void m_best(const lk_args *in)
{
	uint8_t id[PTP_ID_LEN] = {0};
	bool found = masters_best(&masters, (uint32_t)lk_int(in, 0), id);

	lk_ret_u64(found);
	lk_ret_bytes(id, found ? sizeof(id) : 0u);
}

/* ms, sm, asymmetry -> usable?, offset */
static void filter_one(const lk_args *in)
{
	struct sample s = {.ms_ns = lk_int(in, 0), .sm_ns = lk_int(in, 1)};
	int64_t out = 0;

#ifndef __arm__
	gc_host_set_cable_asymmetry_ns((int32_t)lk_int(in, 2));
#endif
	bool usable = filter_offset(&filter, &s, (int32_t)lk_int(in, 2), &out);

	lk_ret_u64(usable);
	lk_ret_i64(usable ? out : 0);
}

static void hold(const lk_args *in)
{
	(void)in;
	lk_ret_i64(servo_hold(&servo));
}

static void lost(const lk_args *in)
{
	(void)in;
	lk_ret_u64((unsigned int)quality_lost(&quality));
}
#endif

static const lk_call calls[] = {
	{"parse", parse}, {"request", request}, {"x_start", x_start}, {"x_rx", x_rx}, {"x_sent", x_sent},
	{"offset", offset}, {"servo_run", servo_run}, {"quality_run", quality_run},
#if GS_LEVEL >= 2
	{"compare", compare}, {"m_announce", m_announce}, {"m_best", m_best}, {"filter_one", filter_one},
	{"hold", hold}, {"lost", lost},
#endif
};

int main(void)
{
	return lk_serve(calls, sizeof(calls) / sizeof(calls[0]));
}
