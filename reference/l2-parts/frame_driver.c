/* Host driver of frame.c (level 2): the calls taken out of trusted/native/driver.c. */
#include "labkit_producer.h"
#include "frame.h"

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

static const lk_call calls[] = {
	{"crc", crc}, {"parse", parse}, {"decode", decode},
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
