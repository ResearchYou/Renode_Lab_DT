/* Trusted driver of the host suite: calls one pure function and returns the raw result. */
#include "labkit_producer.h"
#include "corridor.h"

static void clearance(const lk_args *in)
{
	lk_ret_u64(clearance_ms((uint32_t)lk_int(in, 0)));
}

static void offset(const lk_args *in)
{
	lk_ret_u64(offset_for_travel((uint32_t)lk_int(in, 0), (uint32_t)lk_int(in, 1)));
}

static void phase(const lk_args *in)
{
	lk_ret_u64(corridor_phase((uint32_t)lk_int(in, 0), (uint32_t)lk_int(in, 1),
				  (uint32_t)lk_int(in, 2)));
}

static void slew(const lk_args *in)
{
	lk_ret_i64(slew_ppm((int32_t)lk_int(in, 0)));
}

/* ph, elapsed, pending, main, cross -> changed, next (-1 if unchanged), consume */
static void step(const lk_args *in)
{
	struct plan p;
	enum phase next = PH_G_MAIN;
	int consume = 0, changed;

	memset(&p, 0, sizeof(p));
	p.main_ms = (uint32_t)lk_int(in, 3);
	p.cross_ms = (uint32_t)lk_int(in, 4);
	p.cycle_ms = p.main_ms + p.cross_ms + 800;
	changed = seq_step((enum phase)lk_int(in, 0), (uint32_t)lk_int(in, 1), (int)lk_int(in, 2),
			   &p, 9000, &next, &consume);
	lk_ret_i64(changed != 0);
	lk_ret_i64(changed ? (int64_t)next : -1);
	lk_ret_i64(consume != 0);
}

static void aspects(const lk_args *in)
{
	lk_ret_u64(seq_aspects((enum phase)lk_int(in, 0), (uint8_t)lk_int(in, 1),
			       (int)lk_int(in, 2), 0, 750));
}

/* err -> 1 when slew_ppm is a bounded correction against the error: the gain stays free */
static void slew_bound(const lk_args *in)
{
	int32_t err = (int32_t)lk_int(in, 0);
	int32_t v = slew_ppm(err);

	lk_ret_i64(v >= -600 && v <= 600 && (err > 0 ? v < 0 : err < 0 ? v > 0 : v == 0));
}

#ifdef FRAME_MAX_LEN /* the corridor.h of level 2 */
static void crc(const lk_args *in)
{
	lk_ret_i64(crc16_ccitt_false(lk_bytes(in, 0), lk_len(in, 0)));
}

static void parse(const lk_args *in)
{
	struct frame f;
	int rc;

	memset(&f, 0, sizeof(f));
	rc = frame_parse(lk_bytes(in, 0), lk_len(in, 0), &f);
	lk_ret_i64(rc < 0 ? -1 : rc);
	if (rc == 0) {
		lk_ret_u64(f.addr);
		lk_ret_u64(f.type);
		lk_ret_u64(f.len);
		for (int i = 0; i < f.len && i < FRAME_MAX_PAYLOAD; i++) {
			lk_ret_u64(f.payload[i]);
		}
	}
}

#if UV_LEVEL >= 3
static void decode(const lk_args *in)
{
	struct frame f;
	struct plan p;
	int rc;

	memset(&f, 0, sizeof(f));
	memset(&p, 0, sizeof(p));
	f.type = (uint8_t)lk_int(in, 0);
	if (lk_len(in, 1) > FRAME_MAX_PAYLOAD) lk_die("payload");
	f.len = (uint8_t)lk_len(in, 1);
	memcpy(f.payload, lk_bytes(in, 1), lk_len(in, 1));
	rc = plan_decode(&f, &p);
	lk_ret_i64(rc < 0 ? -1 : rc);
	if (rc == 0) {
		lk_ret_u64(p.cycle_ms);
		lk_ret_u64(p.main_ms);
		lk_ret_u64(p.cross_ms);
		for (int i = 0; i < 4; i++) {
			lk_ret_u64(p.offset_ms[i]);
		}
	}
}
#endif
#endif

static const lk_call calls[] = {
	{"clearance", clearance},
	{"offset", offset}, {"phase", phase}, {"slew", slew}, {"step", step}, {"aspects", aspects},
	{"slew_bound", slew_bound},
#ifdef FRAME_MAX_LEN
	{"crc", crc}, {"parse", parse},
#if UV_LEVEL >= 3
	{"decode", decode},
#endif
#endif
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
