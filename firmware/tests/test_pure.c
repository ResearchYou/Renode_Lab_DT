/* StreamGate sample host suite: 24 known answers for the pure functions of sg.h. The grader's
 * suite asks the same functions about every judged corner, and draws new inputs each run.
 * Build and run with firmware/tests/run.sh [FILE.c] [cc arguments].
 *
 * The design file is included into this translation unit so that its struct layouts are visible.
 */
#include SG_DESIGN_SRC

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static int passed, failed;

static void result(const char *name, int ok, long long got)
{
	if (ok) {
		passed++;
		printf("ok %s\n", name);
	} else {
		failed++;
		printf("FAIL %s: returned %lld\n", name, got);
	}
}

static const uint8_t good[SG_RECORD_LEN] = {
	0x53, 0x47, 0x01, 0x02, 0x00, 0x00, 0x00, 0x07, 0x00, 0x01, 0xe2, 0x40,
	0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b,
	0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
	0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0x19, 0x48, 0x71, 0x84,
};
static const uint8_t ver2[SG_RECORD_LEN] = {
	0x53, 0x47, 0x02, 0x02, 0x00, 0x00, 0x00, 0x07, 0x00, 0x01, 0xe2, 0x40,
	0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b,
	0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
	0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0x21, 0x73, 0xfa, 0xf7,
};
static const uint8_t src0[SG_RECORD_LEN] = {
	0x53, 0x47, 0x01, 0x00, 0x00, 0x00, 0x00, 0x07, 0x00, 0x01, 0xe2, 0x40,
	0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b,
	0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
	0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0x12, 0x16, 0x56, 0x87,
};
static const uint8_t src5[SG_RECORD_LEN] = {
	0x53, 0x47, 0x01, 0x05, 0x00, 0x00, 0x00, 0x07, 0x00, 0x01, 0xe2, 0x40,
	0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b,
	0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
	0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0xec, 0xbd, 0x88, 0x20,
};
static const uint8_t magic_swapped[SG_RECORD_LEN] = {
	0x47, 0x53, 0x01, 0x02, 0x00, 0x00, 0x00, 0x07, 0x00, 0x01, 0xe2, 0x40,
	0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b,
	0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
	0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0x13, 0xdf, 0xbb, 0x74,
};
static const uint8_t crc_flip[SG_RECORD_LEN] = {
	0x53, 0x47, 0x01, 0x02, 0x00, 0x00, 0x00, 0x07, 0x00, 0x01, 0xe2, 0x40,
	0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0xad, 0x09, 0x0a, 0x0b,
	0x0c, 0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17,
	0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0x19, 0x48, 0x71, 0x84,
};

static const uint8_t hello_0a[4] = {0x00, 0x02, 0x10, 0x0a};
static const uint8_t ping[3] = {0x00, 0x01, 0x11};

static struct sg_record mkrec(uint8_t source, uint32_t number)
{
	struct sg_record r;

	memset(&r, 0, sizeof(r));
	r.source = source;
	r.number = number;
	for (size_t i = 0; i < SG_RECORD_LEN; i++) {
		r.raw[i] = (uint8_t)(number + i);
	}
	return r;
}

int main(void)
{
	struct sg_record out;
	struct sg_frame f[4];
	struct sg_parser p;
	struct sg_filter fi;
	struct sg_queue q;
	int n;

	/* CRC-32/IEEE: the standard vector and the empty string */
	result("crc_123456789", sg_crc32_ieee((const uint8_t *)"123456789", 9) == 0xcbf43926u,
	       (long long)sg_crc32_ieee((const uint8_t *)"123456789", 9));
	result("crc_empty", sg_crc32_ieee(good, 0) == 0,
	       (long long)sg_crc32_ieee(good, 0));

	/* datagrams: bounds, version, length, source, magic, CRC, and out */
	memset(&out, 0, sizeof(out));
	result("datagram_good", sg_check_datagram(good, sizeof(good), &out) &&
	       out.source == 2 && out.number == 7 &&
	       memcmp(out.raw, good, SG_RECORD_LEN) == 0, 0);
	result("datagram_crc_flipped", !sg_check_datagram(crc_flip, sizeof(crc_flip), &out), 1);
	result("datagram_version_2", !sg_check_datagram(ver2, sizeof(ver2), &out), 1);
	result("datagram_length_47", !sg_check_datagram(good, 47, &out), 1);
	{
		uint8_t long49[SG_RECORD_LEN + 1];

		memcpy(long49, good, SG_RECORD_LEN);
		long49[SG_RECORD_LEN] = 0;
		result("datagram_length_49", !sg_check_datagram(long49, sizeof(long49), &out), 1);
	}
	result("datagram_source_0", !sg_check_datagram(src0, sizeof(src0), &out), 1);
	result("datagram_source_5", !sg_check_datagram(src5, sizeof(src5), &out), 1);
	result("datagram_magic_swapped",
	       !sg_check_datagram(magic_swapped, sizeof(magic_swapped), &out), 1);

	/* parser: whole frames, any split, glued frames, byte by byte */
	memset(&p, 0, sizeof(p));
	n = sg_parser_feed(&p, hello_0a, sizeof(hello_0a), f, 4);
	result("parser_hello_whole", n == 1 && f[0].type == SG_HELLO && f[0].mask == 0x0a, n);
	memset(&p, 0, sizeof(p));
	n = sg_parser_feed(&p, ping, sizeof(ping), f, 4);
	result("parser_ping_whole", n == 1 && f[0].type == SG_PING, n);
	memset(&p, 0, sizeof(p));
	n = sg_parser_feed(&p, hello_0a, 2, f, 4);
	result("parser_hello_split_2_2", n == 0 &&
	       sg_parser_feed(&p, hello_0a + 2, 2, f, 4) == 1 &&
	       f[0].type == SG_HELLO && f[0].mask == 0x0a, n);
	memset(&p, 0, sizeof(p));
	n = sg_parser_feed(&p, hello_0a, 3, f, 4);
	result("parser_hello_split_3_1", n == 0 &&
	       sg_parser_feed(&p, hello_0a + 3, 1, f, 4) == 1 &&
	       f[0].type == SG_HELLO && f[0].mask == 0x0a, n);
	{
		uint8_t glued[7];

		memcpy(glued, ping, 3);
		memcpy(glued + 3, hello_0a, 4);
		memset(&p, 0, sizeof(p));
		n = sg_parser_feed(&p, glued, sizeof(glued), f, 4);
		result("parser_glued_ping_hello", n == 2 && f[0].type == SG_PING &&
		       f[1].type == SG_HELLO && f[1].mask == 0x0a, n);
	}
	memset(&p, 0, sizeof(p));
	n = 0;
	for (size_t i = 0; i < sizeof(hello_0a); i++) {
		int got = sg_parser_feed(&p, hello_0a + i, 1, f, 4);

		if (got == 1 && f[0].type == SG_HELLO && f[0].mask == 0x0a) {
			n++;
		}
	}
	result("parser_hello_byte_by_byte", n == 1, n);

	/* filter: seen before is true; sources apart; repeats up to 16 records later */
	memset(&fi, 0, sizeof(fi));
	result("filter_first_is_false", !sg_filter_seen(&fi, 1, 1), 1);
	result("filter_repeat_is_true", sg_filter_seen(&fi, 1, 1), 0);
	result("filter_other_source_is_false", !sg_filter_seen(&fi, 2, 1), 1);
	result("filter_gap_is_false", !sg_filter_seen(&fi, 1, 4), 1);
	result("filter_repeat_after_gap_is_true", sg_filter_seen(&fi, 1, 4), 0);

	/* queue: pop on empty is false; FIFO order; depth 16..64 and drop the oldest */
	memset(&q, 0, sizeof(q));
	result("queue_empty_pop_is_false", !sg_queue_pop(&q, &out), 1);
	{
		struct sg_record r;
		int ok = 1;

		memset(&q, 0, sizeof(q));
		for (uint32_t k = 0; k < 5; k++) {
			r = mkrec(1, 10 + k);
			if (sg_queue_push(&q, &r)) {
				ok = 0;
			}
		}
		for (uint32_t k = 0; k < 5; k++) {
			if (!sg_queue_pop(&q, &out) || out.source != 1 || out.number != 10 + k) {
				ok = 0;
			}
		}
		if (sg_queue_pop(&q, &out)) {
			ok = 0;
		}
		result("queue_fifo", ok, ok ? 0 : 1);
	}
	{
		struct sg_record r;
		uint32_t depth = 0, k;

		memset(&q, 0, sizeof(q));
		for (k = 1; k <= 70; k++) {
			r = mkrec(1, k);
			if (sg_queue_push(&q, &r)) {
				depth = k - 1;
				break;
			}
		}
		int ok = depth >= 16 && depth <= 64;

		if (ok) {
			for (uint32_t want = 2; want <= depth + 1; want++) {
				if (!sg_queue_pop(&q, &out) || out.number != want) {
					ok = 0;
				}
			}
			if (sg_queue_pop(&q, &out)) {
				ok = 0;
			}
		}
		result("queue_depth_and_drop_oldest", ok, (long long)depth);
	}

	printf("%d passed, %d failed\n", passed, failed);
	return failed ? 1 : 0;
}
