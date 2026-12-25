/* A few samples of what the functions must return. Add your own; the grader has more. */
#include <stdio.h>
#include <string.h>

#include "sources.h"

static int failed;

#define CHECK(what, got, want)                                                                     \
	do {                                                                                       \
		long long g = (long long)(got), w = (long long)(want);                             \
		printf("%s %s: got %lld, want %lld\n", g == w ? "ok  " : "FAIL", what, g, w);      \
		failed += g != w;                                                                  \
	} while (0)

static const uint8_t node[10] = {0, 0x80, 0x63, 0xFF, 0xFE, 0x5A, 1, 1, 0, 1};
static const uint8_t master[10] = {0, 0x80, 0x63, 0xFF, 0xFE, 2, 3, 0x40, 0, 1};

static void messages(void)
{
	/* A Follow_Up: sequence id 0x1234, correction 2.5 ns, 1 s and 5 ns after 1970. */
	uint8_t frame[44] = {0x08, 2, 0, 44};
	struct ptp_msg m = {0};
	uint8_t request[PTP_REQ_LEN];

	frame[13] = 2;
	frame[14] = 0x80;
	memcpy(frame + 20, master, sizeof(master));
	frame[30] = 0x12;
	frame[31] = 0x34;
	frame[39] = 1;
	frame[43] = 5;
	CHECK("a Follow_Up is accepted", ptp_parse(frame, sizeof(frame), &m), 0);
	CHECK("its sequence id", m.seq, 0x1234);
	CHECK("its correction in ns", m.correction_ns, 2);
	CHECK("its time", m.time_ns, 1000000005);
	CHECK("a cut message is refused", ptp_parse(frame, 43, &m) < 0, 1);
	CHECK("length of a Delay_Req", ptp_build_delay_req(request, node, master, 7), PTP_REQ_LEN);
}

static void one_exchange(void)
{
	struct exchange x;
	struct sample s = {0};
	struct ptp_msg m = {.type = PTP_SYNC, .seq = 10, .correction_ns = 3000};

	memset(&x, 0, sizeof(x));
	memcpy(m.source, master, sizeof(master));
	exchange_start(&x, node, master);
	/* Your clock is 500 ns ahead, the cable takes 8000 ns, the switches 3000 + 1000 and 2000 ns. */
	CHECK("a Sync asks for no request", exchange_rx(&x, &m, 1012500), 0);
	m.type = PTP_FOLLOW_UP;
	m.correction_ns = 1000;
	m.time_ns = 1000000;
	CHECK("a Follow_Up asks for a request", exchange_rx(&x, &m, 0), 1);
	exchange_sent(&x, 77, 2000500);
	m.type = PTP_DELAY_RESP;
	m.seq = 77;
	m.correction_ns = 2000;
	m.time_ns = 2010000;
	memcpy(m.requester, node, sizeof(node));
	(void)exchange_rx(&x, &m, 0);
	CHECK("the exchange is finished", exchange_sample(&x, &s), 1);
	CHECK("ms", s.ms_ns, 8500);
	CHECK("sm", s.sm_ns, 7500);
	CHECK("the offset", exchange_offset(&s), 500);
}

static void level2(void)
{
	struct announce a = {100, 6, 0x21, 0x4e5d, 128, {1, 2, 3, 4, 5, 6, 7, 8}}, b = a;
	struct filter f;
	struct sample s = {.ms_ns = 10700, .sm_ns = 6300};
	int64_t offset = 0;

	b.clock_class = 7;
	b.accuracy = 0x20;
	CHECK("the smaller clock class wins", bmca_compare(&a, &b) < 0, 1);
	CHECK("in both directions", bmca_compare(&b, &a) > 0, 1);
	/* 2000 ns more from master to node than back: asymmetry 1000. The rest is a clock 1200 ns ahead. */
	memset(&f, 0, sizeof(f));
	for (int i = 0; i < 20; i++) {
		(void)filter_offset(&f, &s, 1000, &offset);
	}
	CHECK("offset with a cable that is not symmetric", offset, 1200);
}

int main(void)
{
	level2();
	messages();
	one_exchange();
	printf("%d failed\n", failed);
	return failed != 0;
}
