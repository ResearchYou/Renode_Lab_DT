/* The worked examples of the statement and a few more, on the host. Each line shows the raw
 * value your function returned. The grader runs these and more. */
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "meter.h"

static int cases, bad;

static void verdict(int ok)
{
	printf("  %s\n", ok ? "PASS" : "FAIL");
	cases++;
	bad += !ok;
}

static void show(const uint8_t *p, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		printf("%02x", p[i]);
	}
}

static void crc(const char *name, const uint8_t *p, size_t n, uint8_t want)
{
	uint8_t got = meter_crc8(p, n);

	printf("meter_crc8 %s got=%02x", name, got);
	verdict(got == want);
}

static void parse(const char *name, const uint8_t *f, int want, int cmd, int arg, int nonce)
{
	struct meter_request rq = { 0 };
	int got = meter_parse_request(f, &rq);

	printf("meter_parse_request %s got=%d cmd=%u arg=%u nonce=%04x", name, got, rq.cmd,
	       rq.arg, rq.nonce);
	verdict(got == want && (!want || (rq.cmd == cmd && rq.arg == arg && rq.nonce == nonce)));
}

static void build(const char *name, int cmd, int nonce, uint32_t pulses, int16_t temp,
		  const uint8_t *want)
{
	struct meter_request rq = { .cmd = cmd, .nonce = nonce };
	uint8_t got[METER_ANS_LEN] = { 0 };

	meter_build_answer(got, &rq, pulses, temp);
	printf("meter_build_answer %s got=", name);
	show(got, sizeof(got));
	verdict(!memcmp(got, want, sizeof(got)));
}

static void next(int64_t origin, uint32_t period, int64_t now, int64_t want)
{
	struct meter_grid g = { .origin = origin, .period = period };
	int64_t got = meter_grid_next(&g, now);

	printf("meter_grid_next (%" PRId64 ",%" PRIu32 ") at %" PRId64 " got=%" PRId64, origin,
	       period, now, got);
	verdict(got == want);
}

#if METER_LEVEL >= 2
static void change(int64_t origin, uint32_t period, int64_t now, uint32_t to, int64_t want)
{
	struct meter_grid g = { .origin = origin, .period = period };

	meter_grid_change(&g, now, to);
	printf("meter_grid_change (%" PRId64 ",%" PRIu32 ") at %" PRId64 " to %" PRIu32
	       " got=(%" PRId64 ",%" PRIu32 ")", origin, period, now, to, g.origin, g.period);
	verdict(g.origin == want && g.period == to);
}
#endif

int main(void)
{
	const uint8_t digits[] = "123456789";
	const uint8_t zero_one[] = { 0x00, 0x01 };
	const uint8_t read[] = { 0x7E, 0x01, 0x00, 0x00, 0x34, 0x12, 0xDB };
	const uint8_t period[] = { 0x7E, 0x02, 0xDC, 0x05, 0xEF, 0xBE, 0xF8 };
	const uint8_t ans1[] = { 0x7F, 0x01, 0x34, 0x12, 0, 0, 0, 0, 0x66, 0x08, 0x14 };
	const uint8_t ans2[] = { 0x7F, 0x01, 0xEF, 0xBE, 0xBB, 0, 0, 0, 0xF3, 0xFD, 0x41 };
	const uint8_t ans3[] = { 0x7F, 0x02, 0x01, 0x00, 0x70, 0x11, 0x01, 0, 0, 0, 0xD5 };
	uint8_t damaged[METER_REQ_LEN];

	crc("123456789", digits, 9, 0xF4);
	crc("00 01", zero_one, 2, 0x07);
	crc("request", read, 6, 0xDB);
	crc("nothing", digits, 0, 0x00);
	parse("read", read, 1, METER_CMD_READ, 0, 0x1234);
	parse("period", period, 1, METER_CMD_PERIOD, 1500, 0xBEEF);
	for (int i = 1; i < METER_REQ_LEN; i++) {
		char name[32];

		memcpy(damaged, read, sizeof(damaged));
		damaged[i] ^= 0x01;
		snprintf(name, sizeof(name), "byte %d damaged", i);
		parse(name, damaged, 0, 0, 0, 0);
	}
	build("first", METER_CMD_READ, 0x1234, 0, 2150, ans1);
	build("negative", METER_CMD_READ, 0xBEEF, 187, -525, ans2);
	build("large count", METER_CMD_PERIOD, 0x0001, 70000, 0, ans3);
	next(3, 2000, 0, 3);
	next(3, 2000, 3, 2003);
	next(3, 2000, 6003, 8003);
	next(3, 2000, 2002, 2003);
	next(10, 1600, 100000000010LL, 100000001610LL);
#if METER_LEVEL >= 2
	change(3, 2000, 5000, 3000, 6003);
	change(3, 2000, 2002, 1600, 2003);
	change(10, 1600, 10, 4000, 1610);
#endif
	printf("%d of %d cases right\n", cases - bad, cases);
	return bad != 0;
}
