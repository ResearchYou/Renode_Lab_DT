/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"

#include <meterlink.h>
#include <string.h>

static struct ml_rx rx;

static void fcs(const lk_args *in)
{
	lk_ret_u64(ml_fcs(lk_bytes(in, 0), lk_len(in, 0)));
}

static void build(const lk_args *in)
{
	uint8_t out[256];
	size_t n = ml_build(out, (uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1),
			    lk_bytes(in, 2), lk_len(in, 2));

	lk_ret_i64((int64_t)n);
	if (n <= sizeof out) {
		lk_ret_bytes(out, n);
	} else {
		lk_ret_bytes(out, 0);
	}
}

static void rx_reset(const lk_args *in)
{
	(void)in;
	memset(&rx, 0, sizeof rx);
}

static void rx_byte(const lk_args *in)
{
	struct ml_frame f;
	bool got;

	memset(&f, 0, sizeof f);
	got = ml_rx_byte(&rx, (uint8_t)lk_int(in, 0), &f);
	lk_ret_i64(got ? 1 : 0);
	if (got) {
		lk_ret_i64(f.addr);
		lk_ret_i64(f.ctrl);
		lk_ret_bytes(f.info, f.len <= sizeof f.info ? f.len : sizeof f.info);
	}
}

static void may_send(const lk_args *in)
{
	lk_ret_i64(ml_may_send((uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1), (uint8_t)lk_int(in, 2)) ? 1 : 0);
}

static void acked(const lk_args *in)
{
	lk_ret_i64(ml_acked((uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1), (uint8_t)lk_int(in, 2)));
}

static const lk_call calls[] = {
	{"ml_fcs", fcs}, {"ml_build", build}, {"rx_reset", rx_reset}, {"ml_rx_byte", rx_byte},
	{"ml_may_send", may_send}, {"ml_acked", acked},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}