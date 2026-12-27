/* Trusted driver of the host suite: calls one function of src/tm24.c and returns the raw result. */
#include "labkit_producer.h"
#include "tm24.h"

static void crc(const lk_args *in)
{
	if (lk_len(in, 0) != 22) lk_die("22 bytes");
	lk_ret_u64(tm24_prom_crc(lk_bytes(in, 0)));
}

static void comp(const lk_args *in)
{
	int16_t cal[10];
	const uint8_t *b = lk_bytes(in, 2);

	if (lk_len(in, 2) != 20) lk_die("20 bytes");
	for (int i = 0; i < 10; i++) {
		cal[i] = (int16_t)(((unsigned)b[2 * i] << 8) | b[2 * i + 1]);
	}
	struct tm24_reading r = tm24_compensate((int32_t)lk_int(in, 0), (int32_t)lk_int(in, 1), cal);

	lk_ret_i64(r.p_pa);
	lk_ret_i64(r.t_centi);
}

static void fifo(const lk_args *in)
{
	int32_t out[16];
	int n = (int)lk_int(in, 1);

	memset(out, 0x5a, sizeof(out));
	tm24_fifo_times((int32_t)lk_int(in, 0), n, out);
	for (int k = 0; k < n && k < 16; k++) {
		lk_ret_i64(out[k]);
	}
}

static const lk_call calls[] = {{"crc", crc}, {"comp", comp}, {"fifo", fifo}};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
