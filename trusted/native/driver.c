/* Trusted host driver of ColdGate's pure functions: returns raw values, holds no expected value. */
#include "labkit_producer.h"

#include "mbap.h"
#include "rtu.h"

static struct rtu_rx rx;

static void call_crc16(const lk_args *in)
{
	lk_ret_u64(crc16_modbus(lk_bytes(in, 0), lk_len(in, 0)));
}

static void call_mbap_parse(const lk_args *in)
{
	struct mbap h = {0, 0, 0, 0};
	int rc = mbap_parse(lk_bytes(in, 0), lk_len(in, 0), &h);

	lk_ret_i64(rc);
	lk_ret_u64(h.tid);
	lk_ret_u64(h.proto);
	lk_ret_u64(h.length);
	lk_ret_u64(h.unit);
}

static void call_mbap_build(const lk_args *in)
{
	uint8_t out[512];
	struct mbap req = {0, 0, 0, 0};

	req.tid = (uint16_t)lk_int(in, 0);
	req.unit = (uint8_t)lk_int(in, 1);
	size_t n = mbap_build(out, &req, lk_bytes(in, 2), lk_len(in, 2));

	lk_ret_bytes(out, n);
}

static void call_rtu_build(const lk_args *in)
{
	uint8_t out[512];
	size_t n = rtu_build(out, (uint8_t)lk_int(in, 0), lk_bytes(in, 1), lk_len(in, 1));

	lk_ret_bytes(out, n);
}

static void call_rtu_check(const lk_args *in)
{
	lk_ret_i64(rtu_check(lk_bytes(in, 0), lk_len(in, 0), (uint8_t)lk_int(in, 1),
			     (uint8_t)lk_int(in, 2)));
}

/* The receiver: a frame fed in two parts with a pause between them, then done after a wait. */
static void call_rx_split(const lk_args *in)
{
	const uint8_t *data = lk_bytes(in, 0);
	size_t n = lk_len(in, 0), cut = (size_t)lk_int(in, 1);
	uint32_t gap = (uint32_t)lk_int(in, 2), wait = (uint32_t)lk_int(in, 3);

	memset(&rx, 0, sizeof(rx));
	if (cut > n) {
		cut = n;
	}
	for (size_t i = 0; i < cut; i++) {
		rtu_rx_byte(&rx, data[i], 0);
	}
	for (size_t i = cut; i < n; i++) {
		rtu_rx_byte(&rx, data[i], gap);
	}
	lk_ret_i64(rtu_rx_done(&rx, gap + wait) ? 1 : 0);
}

static void call_rx_empty(const lk_args *in)
{
	memset(&rx, 0, sizeof(rx));
	lk_ret_i64(rtu_rx_done(&rx, (uint32_t)lk_int(in, 0)) ? 1 : 0);
}

/* Two frames: the first at time 0, the second at `gap`; then done. */
static void call_rx_two(const lk_args *in)
{
	const uint8_t *a = lk_bytes(in, 0), *b = lk_bytes(in, 1);
	uint32_t gap = (uint32_t)lk_int(in, 2), wait = (uint32_t)lk_int(in, 3);

	memset(&rx, 0, sizeof(rx));
	for (size_t i = 0; i < lk_len(in, 0); i++) {
		rtu_rx_byte(&rx, a[i], 0);
	}
	for (size_t i = 0; i < lk_len(in, 1); i++) {
		rtu_rx_byte(&rx, b[i], gap);
	}
	lk_ret_i64(rtu_rx_done(&rx, gap + wait) ? 1 : 0);
}

static const lk_call calls[] = {
	{"crc16", call_crc16},
	{"mbap_parse", call_mbap_parse},
	{"mbap_build", call_mbap_build},
	{"rtu_build", call_rtu_build},
	{"rtu_check", call_rtu_check},
	{"rx_split", call_rx_split},
	{"rx_empty", call_rx_empty},
	{"rx_two", call_rx_two},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}