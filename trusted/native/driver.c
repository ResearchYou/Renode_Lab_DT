/* Trusted driver of the host suite: calls one pure function and returns the raw result. */
#include <string.h>
#include "labkit_producer.h"
#include "watch.h"

static void words(uint32_t *out, size_t n, const lk_args *in, int i)
{
	if (lk_len(in, i) != n * sizeof(uint32_t)) {
		lk_die("wrong length");
	}
	memcpy(out, lk_bytes(in, i), n * sizeof(uint32_t));
}

static void check(const lk_args *in)
{
	uint32_t w[SW_REC_WORDS];
	size_t n = lk_len(in, 0) / sizeof(uint32_t);

	if (n > SW_REC_WORDS) {
		lk_die("too many words");
	}
	words(w, n, in, 0);
	lk_ret_u64(sw_check(w, n));
}

static void build(const lk_args *in)
{
	uint32_t rec[SW_REC_WORDS] = {0};
	struct sw_fault f = {
		.kind = (uint32_t)lk_int(in, 1), .pc = (uint32_t)lk_int(in, 2),
		.lr = (uint32_t)lk_int(in, 3), .context = (uint32_t)lk_int(in, 4),
		.job = (uint32_t)lk_int(in, 5), .code = (uint32_t)lk_int(in, 6),
	};

	sw_record_build(rec, (uint32_t)lk_int(in, 0), &f);
	lk_ret_bytes((const uint8_t *)rec, sizeof(rec));
}

static void valid(const lk_args *in)
{
	uint32_t rec[SW_REC_WORDS];

	words(rec, SW_REC_WORDS, in, 0);
	lk_ret_u64(sw_record_valid(rec));
}

static void newest(const lk_args *in)
{
	uint32_t ring[SW_SLOTS][SW_REC_WORDS];

	words(&ring[0][0], SW_SLOTS * SW_REC_WORDS, in, 0);
	lk_ret_i64(sw_newest((const uint32_t (*)[SW_REC_WORDS])ring));
}

static void next_slot(const lk_args *in)
{
	uint32_t ring[SW_SLOTS][SW_REC_WORDS];

	words(&ring[0][0], SW_SLOTS * SW_REC_WORDS, in, 0);
	lk_ret_i64(sw_next_slot((const uint32_t (*)[SW_REC_WORDS])ring));
}

static void boot_frame(const lk_args *in)
{
	uint32_t rec[SW_REC_WORDS];
	uint8_t out[SW_FRAME_LEN];
	bool has = lk_int(in, 0) != 0;

	words(rec, SW_REC_WORDS, in, 1);
	memset(out, 0xee, sizeof(out));
	sw_boot_frame(out, has ? rec : NULL);
	lk_ret_bytes(out, sizeof(out));
}

static const lk_call calls[] = {
	{"sw_check", check},
	{"sw_record_build", build},
	{"sw_record_valid", valid},
	{"sw_newest", newest},
	{"sw_next_slot", next_slot},
	{"sw_boot_frame", boot_frame},
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
