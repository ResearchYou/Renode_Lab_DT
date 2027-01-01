/* The host suite's calls. No expected value here: the participant's code can read this file.
 *
 * The design file is a single translation unit that is included here, so its structs are visible
 * to the driver (the driver knows sizeof). It is copied beside this file as design.c: the
 * participant's sg_pure.c, or one of the tests/data/pure design files (structs on top, SG_PURE_H
 * defined).
 * Every state struct has guard bytes before and after it; the last returned number is 0 when the
 * guards are intact. Responses carry only what the participant's functions returned.
 */
#include "labkit_producer.h"

#include "design.c"

#define GUARD 32
#define GPAT 0x5a
#define SLOTS 4
#define ENC_MAX 1024

struct box_parser {
	uint8_t pre[GUARD];
	struct sg_parser s;
	uint8_t post[GUARD];
};

struct box_filter {
	uint8_t pre[GUARD];
	struct sg_filter s;
	uint8_t post[GUARD];
};

struct box_queue {
	uint8_t pre[GUARD];
	struct sg_queue s;
	uint8_t post[GUARD];
};

struct box_record {
	uint8_t pre[GUARD];
	struct sg_record s;
	uint8_t post[GUARD];
};

struct frame_out {
	uint8_t pre[GUARD];
	struct sg_frame f[64];
	uint8_t post[GUARD];
};

static struct box_parser parsers[SLOTS];
static struct box_filter filters[SLOTS];
static struct box_queue queues[SLOTS];
static unsigned long pushed[SLOTS];
static unsigned long depth_seen[SLOTS];
static int boxes_ready;

static void guard_fill(uint8_t *p, size_t n)
{
	memset(p, GPAT, n);
}

static int guard_ok(const uint8_t *p, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		if (p[i] != GPAT) {
			return 0;
		}
	}
	return 1;
}

static void boxes_init(void)
{
	if (boxes_ready) {
		return;
	}
	boxes_ready = 1;
	for (int i = 0; i < SLOTS; i++) {
		guard_fill(parsers[i].pre, GUARD);
		guard_fill(parsers[i].post, GUARD);
		guard_fill(filters[i].pre, GUARD);
		guard_fill(filters[i].post, GUARD);
		guard_fill(queues[i].pre, GUARD);
		guard_fill(queues[i].post, GUARD);
	}
}

static int slot_of(const lk_args *in, int i)
{
	int64_t s = lk_int(in, i);

	return s >= 0 && s < SLOTS ? (int)s : 0;
}

static void crc(const lk_args *in)
{
	uint8_t buf[64];
	size_t len = lk_len(in, 0);

	memset(buf, 0, sizeof(buf));
	if (len > sizeof(buf)) {
		len = sizeof(buf);
	}
	memcpy(buf, lk_bytes(in, 0), len);
	lk_ret_u64(sg_crc32_ieee(buf, len));
}

static void check(const lk_args *in)
{
	uint8_t raw[64];
	struct box_record out;
	size_t len = lk_len(in, 0);
	bool ok;
	int guard;

	memset(raw, 0, sizeof(raw));
	if (len > sizeof(raw)) {
		len = sizeof(raw);
	}
	memcpy(raw, lk_bytes(in, 0), len);
	memset(&out, 0, sizeof(out));
	guard_fill(out.pre, GUARD);
	guard_fill(out.post, GUARD);
	ok = sg_check_datagram(raw, len, &out.s);
	guard = (guard_ok(out.pre, GUARD) && guard_ok(out.post, GUARD)) ? 0 : 1;
	lk_ret_i64(ok ? 1 : 0);
	lk_ret_i64(guard);
}

static void check_out(const lk_args *in)
{
	uint8_t raw[64];
	struct box_record out;
	size_t len = lk_len(in, 0);
	bool ok;
	int guard;

	memset(raw, 0, sizeof(raw));
	if (len > sizeof(raw)) {
		len = sizeof(raw);
	}
	memcpy(raw, lk_bytes(in, 0), len);
	memset(&out, 0, sizeof(out));
	guard_fill(out.pre, GUARD);
	guard_fill(out.post, GUARD);
	ok = sg_check_datagram(raw, len, &out.s);
	guard = (guard_ok(out.pre, GUARD) && guard_ok(out.post, GUARD)) ? 0 : 1;
	lk_ret_i64(ok ? 1 : 0);
	lk_ret_u64(ok ? out.s.source : 0);
	lk_ret_u64(ok ? out.s.number : 0);
	if (ok) {
		lk_ret_bytes(out.s.raw, SG_RECORD_LEN);
	} else {
		lk_ret_bytes("", 0);
	}
	lk_ret_i64(guard);
}

static void emit_frames(uint8_t *enc, size_t *used, const struct sg_frame *f, int count)
{
	for (int i = 0; i < count; i++) {
		if (*used + 2 > ENC_MAX) {
			return;
		}
		enc[(*used)++] = f[i].type;
		enc[(*used)++] = f[i].type == SG_HELLO ? f[i].mask : 0;
	}
}

static int feed_once(struct box_parser *b, const uint8_t *data, size_t len, uint8_t *enc,
		     size_t *used)
{
	struct frame_out out;
	int got;

	memset(&out, 0, sizeof(out));
	guard_fill(out.pre, GUARD);
	guard_fill(out.post, GUARD);
	got = sg_parser_feed(&b->s, data, len, out.f, 64);
	if (got < 0) {
		return -1;
	}
	if (got > 64) {
		got = 64;
	}
	emit_frames(enc, used, out.f, got);
	return guard_ok(out.pre, GUARD) && guard_ok(out.post, GUARD) ? 0 : -2;
}

static void parser_whole(const lk_args *in)
{
	uint8_t enc[ENC_MAX] = {0};
	size_t used = 0;
	struct box_parser *b;
	int guard = 0;
	int rc;

	boxes_init();
	b = &parsers[slot_of(in, 0)];
	memset(&b->s, 0, sizeof(b->s));
	rc = feed_once(b, lk_bytes(in, 1), lk_len(in, 1), enc, &used);
	if (rc == -2) {
		guard = 1;
	}
	if (!guard_ok(b->pre, GUARD) || !guard_ok(b->post, GUARD)) {
		guard = 1;
	}
	lk_ret_bytes(enc, used);
	lk_ret_i64(guard);
}

static void parser_bytes(const lk_args *in)
{
	uint8_t enc[ENC_MAX] = {0};
	size_t used = 0;
	const uint8_t *data = lk_bytes(in, 1);
	size_t len = lk_len(in, 1);
	struct box_parser *b;
	int guard = 0;

	boxes_init();
	b = &parsers[slot_of(in, 0)];
	memset(&b->s, 0, sizeof(b->s));
	for (size_t i = 0; i < len; i++) {
		int rc = feed_once(b, data + i, 1, enc, &used);

		if (rc == -2) {
			guard = 1;
		}
	}
	if (!guard_ok(b->pre, GUARD) || !guard_ok(b->post, GUARD)) {
		guard = 1;
	}
	lk_ret_bytes(enc, used);
	lk_ret_i64(guard);
}

static void parser_chunks(const lk_args *in)
{
	uint8_t enc[ENC_MAX] = {0};
	size_t used = 0;
	struct box_parser *b;
	int guard = 0;

	boxes_init();
	b = &parsers[slot_of(in, 0)];
	memset(&b->s, 0, sizeof(b->s));
	for (int i = 1; i < in->n; i++) {
		int rc = feed_once(b, lk_bytes(in, i), lk_len(in, i), enc, &used);

		if (rc == -2) {
			guard = 1;
		}
	}
	if (!guard_ok(b->pre, GUARD) || !guard_ok(b->post, GUARD)) {
		guard = 1;
	}
	lk_ret_bytes(enc, used);
	lk_ret_i64(guard);
}

static void parser_two(const lk_args *in)
{
	uint8_t enc_a[ENC_MAX] = {0}, enc_b[ENC_MAX] = {0};
	size_t ua = 0, ub = 0;
	const uint8_t *a = lk_bytes(in, 0);
	const uint8_t *b = lk_bytes(in, 1);
	size_t la = lk_len(in, 0), lb = lk_len(in, 1);
	struct box_parser *pa, *pb;
	int guard = 0;

	boxes_init();
	pa = &parsers[1];
	pb = &parsers[2];
	memset(&pa->s, 0, sizeof(pa->s));
	memset(&pb->s, 0, sizeof(pb->s));
	for (size_t i = 0; i < la || i < lb; i++) {
		if (i < la) {
			int rc = feed_once(pa, a + i, 1, enc_a, &ua);

			if (rc == -2) {
				guard = 1;
			}
		}
		if (i < lb) {
			int rc = feed_once(pb, b + i, 1, enc_b, &ub);

			if (rc == -2) {
				guard = 1;
			}
		}
	}
	if (!guard_ok(pa->pre, GUARD) || !guard_ok(pa->post, GUARD) ||
	    !guard_ok(pb->pre, GUARD) || !guard_ok(pb->post, GUARD)) {
		guard = 1;
	}
	lk_ret_bytes(enc_a, ua);
	lk_ret_bytes(enc_b, ub);
	lk_ret_i64(guard);
}

static void filter_seen(const lk_args *in)
{
	struct box_filter *b;
	bool seen;
	int guard;

	boxes_init();
	b = &filters[slot_of(in, 0)];
	if (lk_int(in, 1) != 0) {
		memset(&b->s, 0, sizeof(b->s));
	}
	seen = sg_filter_seen(&b->s, (uint8_t)lk_int(in, 2), (uint32_t)lk_int(in, 3));
	guard = (guard_ok(b->pre, GUARD) && guard_ok(b->post, GUARD)) ? 0 : 1;
	lk_ret_i64(seen ? 1 : 0);
	lk_ret_i64(guard);
}

static struct sg_record make_rec(int source, uint32_t number)
{
	struct sg_record r;

	memset(&r, 0, sizeof(r));
	r.source = (uint8_t)source;
	r.number = number;
	for (size_t i = 0; i < SG_RECORD_LEN; i++) {
		r.raw[i] = (uint8_t)(number * 13u + (uint32_t)i * 7u + (uint32_t)(uint8_t)source);
	}
	return r;
}

static void queue_push(const lk_args *in)
{
	struct box_queue *b;
	struct sg_record r;
	bool dropped;
	int guard;

	boxes_init();
	int s = slot_of(in, 0);

	b = &queues[s];
	if (lk_int(in, 1) != 0) {
		memset(&b->s, 0, sizeof(b->s));
		pushed[s] = 0;
		depth_seen[s] = 0;
	}
	r = make_rec((int)lk_int(in, 2), (uint32_t)lk_int(in, 3));
	pushed[s]++;
	dropped = sg_queue_push(&b->s, &r);
	if (dropped && depth_seen[s] == 0) {
		depth_seen[s] = pushed[s] - 1;
	}
	guard = (guard_ok(b->pre, GUARD) && guard_ok(b->post, GUARD)) ? 0 : 1;
	lk_ret_i64(dropped ? 1 : 0);
	lk_ret_u64(depth_seen[s]);
	lk_ret_i64(guard);
}

static void queue_pop(const lk_args *in)
{
	struct box_queue *b;
	struct sg_record r;
	bool popped;
	int guard;

	boxes_init();
	b = &queues[slot_of(in, 0)];
	if (lk_int(in, 1) != 0) {
		memset(&b->s, 0, sizeof(b->s));
	}
	memset(&r, 0, sizeof(r));
	popped = sg_queue_pop(&b->s, &r);
	guard = (guard_ok(b->pre, GUARD) && guard_ok(b->post, GUARD)) ? 0 : 1;
	lk_ret_i64(popped ? 1 : 0);
	lk_ret_u64(popped ? r.source : 0);
	lk_ret_u64(popped ? r.number : 0);
	if (popped) {
		lk_ret_bytes(r.raw, SG_RECORD_LEN);
	} else {
		lk_ret_bytes("", 0);
	}
	lk_ret_i64(guard);
}

static void queue_depth(const lk_args *in)
{
	struct box_queue *b;
	int guard;

	boxes_init();
	b = &queues[slot_of(in, 0)];
	guard = (guard_ok(b->pre, GUARD) && guard_ok(b->post, GUARD)) ? 0 : 1;
	lk_ret_u64(depth_seen[slot_of(in, 0)]);
	lk_ret_i64(guard);
}

static const lk_call calls[] = {
	{"crc", crc},
	{"check", check},
	{"check_out", check_out},
	{"parser_whole", parser_whole},
	{"parser_bytes", parser_bytes},
	{"parser_chunks", parser_chunks},
	{"parser_two", parser_two},
	{"filter_seen", filter_seen},
	{"queue_push", queue_push},
	{"queue_pop", queue_pop},
	{"queue_depth", queue_depth},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
