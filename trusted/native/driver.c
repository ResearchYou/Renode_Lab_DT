/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"

#include "cl_pure.h"

static void code(const lk_args *in)
{
	if (lk_len(in, 0) != 248)
		lk_die("code wants 248 bytes");
	lk_ret_u64(cl_code(lk_bytes(in, 0)));
}

static void correct(const lk_args *in)
{
	uint8_t page[CL_PAGE];

	if (lk_len(in, 0) != CL_PAGE)
		lk_die("correct wants 256 bytes");
	memcpy(page, lk_bytes(in, 0), CL_PAGE);
	enum cl_fix fix = cl_correct(page);
	lk_ret_i64((int64_t)fix);
	lk_ret_bytes(page, CL_PAGE);
}

static void pack(const lk_args *in)
{
	uint8_t page[CL_PAGE];

	if (lk_len(in, 2) != CL_DATA)
		lk_die("pack wants 192 data bytes");
	memset(page, 0, sizeof page);
	cl_pack(page, (uint16_t)lk_int(in, 0), (uint32_t)lk_int(in, 1), lk_bytes(in, 2));
	/* the short fields first: a report shows the first 120 characters of what came back */
	lk_ret_bytes(page, 6);
	lk_ret_bytes(page + 198, 4);
	lk_ret_bytes(page + 248, 2);
	lk_ret_bytes(page + 250, 6);
	lk_ret_bytes(page + 202, 46);
	lk_ret_bytes(page + 6, CL_DATA);
}

static void check(const lk_args *in)
{
	uint8_t page[CL_PAGE];
	uint16_t lpn = 0;
	uint32_t seq = 0;

	if (lk_len(in, 0) != CL_PAGE)
		lk_die("check wants 256 bytes");
	memcpy(page, lk_bytes(in, 0), CL_PAGE);
	enum cl_kind kind = cl_check(page, &lpn, &seq);
	lk_ret_i64((int64_t)kind);
	lk_ret_u64(lpn);
	lk_ret_u64(seq);
	lk_ret_bytes(page, CL_PAGE);
}

static void newer(const lk_args *in)
{
	uint32_t seq = (uint32_t)lk_int(in, 0);
	bool have = lk_int(in, 1) != 0;
	uint32_t have_seq = (uint32_t)lk_int(in, 2);
	lk_ret_i64(cl_newer(seq, have, have_seq) ? 1 : 0);
}

static const lk_call calls[] = {
	{"code", code}, {"correct", correct}, {"pack", pack}, {"check", check}, {"newer", newer},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
