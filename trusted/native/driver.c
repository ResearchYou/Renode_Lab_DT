/* Trusted driver of the host suite: calls one function of tk_frame.c and returns the raw result. */
#include <string.h>

#include "labkit_producer.h"
#include "turnkeeper.h"

#define BYTE_US 260

static void header_crc(const lk_args *in)
{
	lk_ret_u64(tk_header_crc(lk_bytes(in, 0), lk_len(in, 0)));
}

static void data_crc(const lk_args *in)
{
	lk_ret_u64(tk_data_crc(lk_bytes(in, 0), lk_len(in, 0)));
}

static void frame_build(const lk_args *in)
{
	uint8_t out[64] = {0};
	size_t n = tk_frame_build(out, (uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1), (uint8_t)lk_int(in, 2),
				  lk_bytes(in, 3), lk_len(in, 3));

	lk_ret_bytes(out, n <= sizeof(out) ? n : sizeof(out));
}

/* stream, index before which the bus is silent, that silence in us; returns the frames given:
 * type dst src len_hi len_lo data..., one after the other
 */
static void rx_byte(const lk_args *in)
{
	const uint8_t *stream = lk_bytes(in, 0);
	size_t n = lk_len(in, 0);
	static struct tk_rx rx;
	static uint8_t seen[512];
	size_t have = 0;
	uint32_t now = 1000000;

	memset(&rx, 0, sizeof(rx));
	for (size_t i = 0; i < n; i++, now += BYTE_US) {
		struct tk_frame f;

		memset(&f, 0, sizeof(f));
		if (i == (size_t)lk_int(in, 1)) {
			now += (uint32_t)lk_int(in, 2);
		}
		if (tk_rx_byte(&rx, stream[i], now, &f) && have + 5 + TK_MAX_DATA <= sizeof(seen)) {
			size_t len = f.len <= TK_MAX_DATA ? f.len : TK_MAX_DATA;

			seen[have++] = f.type;
			seen[have++] = f.dst;
			seen[have++] = f.src;
			seen[have++] = f.len >> 8;
			seen[have++] = f.len & 0xff;
			memcpy(seen + have, f.data, len);
			have += len;
		}
	}
	lk_ret_bytes(seen, have);
}

#ifdef SUITE_L2
static void next_address(const lk_args *in)
{
	lk_ret_u64(tk_next_address((uint8_t)lk_int(in, 0), (uint8_t)lk_int(in, 1)));
}

static void slot_us(const lk_args *in)
{
	lk_ret_u64(tk_slot_us((uint8_t)lk_int(in, 0)));
}
#endif

static const lk_call calls[] = {
	{"header_crc", header_crc},
	{"data_crc", data_crc},
	{"frame_build", frame_build},
	{"rx_byte", rx_byte},
#ifdef SUITE_L2
	{"next_address", next_address},
	{"slot_us", slot_us},
#endif
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
