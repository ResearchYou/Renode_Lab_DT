/* MeterLink host suite: the worked examples of SPEC section 7, one named case each. */
#include <stdio.h>
#include <string.h>

#include <meterlink.h>

#ifndef LEVEL
#define LEVEL 1
#endif

/* ---- constants (read back by tests/test_host_vectors.py) ---- */
static const uint8_t FCS_MSG[] = {0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39};
static const uint8_t FCS_ZERO[] = {0x00};

static const uint8_t B_CONNECT_IN[] = {0x04, 0x30};
static const uint8_t B_CONNECT_OUT[] = {0x7e, 0x21, 0x93, 0x04, 0x30, 0xc8, 0x5f, 0x7e};
static const uint8_t B_ACCEPT_IN[] = {0x04, 0x30};
static const uint8_t B_ACCEPT_OUT[] = {0x7e, 0x21, 0x73, 0x04, 0x30, 0x69, 0x56, 0x7e};
static const uint8_t B_READY_IN[] = {0x00};
static const uint8_t B_READY_OUT[] = {0x7e, 0x21, 0x21, 0x27, 0x05, 0x7e};
static const uint8_t B_DISCONNECT_IN[] = {0x00};
static const uint8_t B_DISCONNECT_OUT[] = {0x7e, 0x21, 0x53, 0xb2, 0x55, 0x7e};
static const uint8_t B_REFUSED_IN[] = {0x00};
static const uint8_t B_REFUSED_OUT[] = {0x7e, 0x21, 0x1f, 0xda, 0xdd, 0x7e};
static const uint8_t B_INFO_IN[] = {0x01, 0x02, 0x10, 0x7e};
static const uint8_t B_INFO_OUT[] = {0x7e, 0x21, 0x00, 0x01, 0x02, 0x10, 0x7d, 0x5e, 0xaf, 0xd0, 0x7e};

static const uint8_t RX_BITFLIP[] = {0x7e, 0x21, 0x93, 0x04, 0x30, 0xc8, 0x5e, 0x7e};
static const uint8_t RX_PREFIX[] = {0x7e, 0x21, 0x93, 0x04, 0x30};
static const uint8_t RX_ESC_TAIL[] = {0x7e, 0x21, 0x93, 0x04, 0x30, 0xc8, 0x5f, 0x7d, 0x7e};

struct fcs_case { const char *name; const uint8_t *data; size_t len; uint16_t want; };
static const struct fcs_case FCS_CASES[] = {
	{"ml_fcs_123456789", FCS_MSG, 9, 0x906E},
	{"ml_fcs_00", FCS_ZERO, 1, 0xF078},
};

struct build_case { const char *name; uint8_t addr; uint8_t ctrl; const uint8_t *info;
		    size_t info_len; const uint8_t *want; size_t want_len; };
static const struct build_case BUILD_CASES[] = {
	{"ml_build_connect", 0x21, 0x93, B_CONNECT_IN, 2, B_CONNECT_OUT, 8},
	{"ml_build_accept", 0x21, 0x73, B_ACCEPT_IN, 2, B_ACCEPT_OUT, 8},
	{"ml_build_ready", 0x21, 0x21, B_READY_IN, 0, B_READY_OUT, 6},
	{"ml_build_disconnect", 0x21, 0x53, B_DISCONNECT_IN, 0, B_DISCONNECT_OUT, 6},
	{"ml_build_refused", 0x21, 0x1F, B_REFUSED_IN, 0, B_REFUSED_OUT, 6},
	{"ml_build_information", 0x21, 0x00, B_INFO_IN, 4, B_INFO_OUT, 11},
};

struct rx_vec { const char *name; uint8_t addr; uint8_t ctrl; const uint8_t *info;
		size_t info_len; const uint8_t *frame; size_t frame_len; };
static const struct rx_vec RX_VECS[] = {
	{"connect", 0x21, 0x93, B_CONNECT_IN, 2, B_CONNECT_OUT, 8},
	{"accept", 0x21, 0x73, B_ACCEPT_IN, 2, B_ACCEPT_OUT, 8},
	{"ready", 0x21, 0x21, B_READY_IN, 0, B_READY_OUT, 6},
	{"disconnect", 0x21, 0x53, B_DISCONNECT_IN, 0, B_DISCONNECT_OUT, 6},
	{"refused", 0x21, 0x1F, B_REFUSED_IN, 0, B_REFUSED_OUT, 6},
	{"information", 0x21, 0x00, B_INFO_IN, 4, B_INFO_OUT, 11},
};

#if LEVEL >= 2
struct may_case { const char *name; uint8_t vs, va, window; bool want; };
static const struct may_case MAY_CASES[] = {
	{"ml_may_send_1_6_4", 1, 6, 4, true},
	{"ml_may_send_2_6_4", 2, 6, 4, false},
};

struct ack_case { const char *name; uint8_t nr, va, vs, want; };
static const struct ack_case ACK_CASES[] = {
	{"ml_acked_7_6_2", 7, 6, 2, 1},
	{"ml_acked_2_6_2", 2, 6, 2, 4},
	{"ml_acked_3_6_2", 3, 6, 2, 0},
};
#endif

/* ---- runner: one named case per pure function, the worked examples of SPEC 7 ---- */
static int total, failed;
static const char *example = ""; /* the example a case is at, named in its FAIL line */

static void ok(const char *name)
{
	total++;
	printf("ok   %s\n", name);
}

static void fail(const char *name, const char *expected, const char *got)
{
	total++;
	failed++;
	printf("FAIL %s (%s): expected %s, got %s\n", name, example, expected, got);
}

static void hexstr(const uint8_t *p, size_t n, char *out, size_t outsz)
{
	size_t o = 0;

	out[0] = '\0';
	for (size_t i = 0; i < n && o + 3 < outsz; i++) {
		o += (size_t)snprintf(out + o, outsz - o, "%s%02x", i ? " " : "", p[i]);
	}
}

static bool same(const uint8_t *a, size_t an, const uint8_t *b, size_t bn)
{
	return an == bn && (an == 0 || memcmp(a, b, an) == 0);
}

static void fail_frame(const char *name, const uint8_t *got, size_t gn,
		       const uint8_t *want, size_t wn)
{
	char e[256], g[256];

	hexstr(want, wn, e, sizeof e);
	hexstr(got, gn, g, sizeof g);
	if (!g[0])
		snprintf(g, sizeof g, "none");
	fail(name, e, g);
}

static void run_fcs(void)
{
	for (size_t i = 0; i < sizeof FCS_CASES / sizeof FCS_CASES[0]; i++) {
		const struct fcs_case *c = &FCS_CASES[i];

		example = c->name;
		uint16_t got = ml_fcs(c->data, c->len);

		if (got != c->want) {
			char e[16], g[16];

			snprintf(e, sizeof e, "%04x", c->want);
			snprintf(g, sizeof g, "%04x", got);
			fail("ml_fcs_examples", e, g);
			return;
		}
	}
	ok("ml_fcs_examples");
}

static void run_build(void)
{
	for (size_t i = 0; i < sizeof BUILD_CASES / sizeof BUILD_CASES[0]; i++) {
		const struct build_case *c = &BUILD_CASES[i];

		example = c->name;
		uint8_t out[160];
		size_t n = ml_build(out, c->addr, c->ctrl, c->info, c->info_len);

		if (!same(out, n, c->want, c->want_len)) {
			fail_frame("ml_build_examples", out, n, c->want, c->want_len);
			return;
		}
	}
	ok("ml_build_examples");
}

static bool run_rx_bytes(void)
{
	struct ml_rx rx;

	memset(&rx, 0, sizeof rx);
	for (size_t i = 0; i < sizeof RX_VECS / sizeof RX_VECS[0]; i++) {
		const struct rx_vec *c = &RX_VECS[i];

		example = c->name;
		struct ml_frame f;
		bool got = false;

		for (size_t k = 0; k < c->frame_len; k++) {
			got = ml_rx_byte(&rx, c->frame[k], &f);
			if (got && k + 1 != c->frame_len) {
				fail("ml_rx_byte_examples", "no frame before the closing flag",
				     "frame early");
				return false;
			}
		}
		if (!got) {
			fail("ml_rx_byte_examples", c->name, "no frame");
			return false;
		}
		if (f.addr != c->addr || f.ctrl != c->ctrl || f.len != c->info_len
		    || (c->info_len && memcmp(f.info, c->info, c->info_len) != 0)) {
			fail("ml_rx_byte_examples", c->name, "wrong frame");
			return false;
		}
	}
	return true;
}

static bool run_rx_bitflip(void)
{
	struct ml_rx rx;
	struct ml_frame f;
	bool got = false;

	example = "one bit of the check wrong";
	memset(&rx, 0, sizeof rx);
	for (size_t k = 0; k < sizeof B_CONNECT_OUT; k++) {
		got = ml_rx_byte(&rx, B_CONNECT_OUT[k], &f);
	}
	if (!got) {
		fail("ml_rx_byte_examples", "control frame accepted", "not accepted");
		return false;
	}
	for (size_t k = 0; k < sizeof RX_BITFLIP; k++) {
		if (ml_rx_byte(&rx, RX_BITFLIP[k], &f)) {
			fail("ml_rx_byte_examples", "no frame", "a frame");
			return false;
		}
	}
	return true;
}

static bool run_rx_prefix(void)
{
	struct ml_rx rx;
	struct ml_frame f;
	bool got = false;

	example = "a frame cut off, then a whole one";
	memset(&rx, 0, sizeof rx);
	for (size_t k = 0; k < sizeof RX_PREFIX; k++) {
		got = ml_rx_byte(&rx, RX_PREFIX[k], &f);
		if (got) {
			fail("ml_rx_byte_examples", "no frame from the 5-byte prefix", "a frame");
			return false;
		}
	}
	for (size_t k = 0; k < sizeof B_REFUSED_OUT; k++) {
		got = ml_rx_byte(&rx, B_REFUSED_OUT[k], &f);
		if (got && k + 1 != sizeof B_REFUSED_OUT) {
			fail("ml_rx_byte_examples", "only the whole frame", "a frame before its flag");
			return false;
		}
	}
	if (!got || f.addr != 0x21 || f.ctrl != 0x1F || f.len != 0) {
		fail("ml_rx_byte_examples", "7e 21 1f da dd 7e (addr 21 ctrl 1f len 0)",
		     got ? "wrong frame" : "no frame");
		return false;
	}
	return true;
}

static bool run_rx_esc_tail(void)
{
	struct ml_rx rx;
	struct ml_frame f;
	bool got = false;

	example = "escape before the closing flag";
	memset(&rx, 0, sizeof rx);
	for (size_t k = 0; k < sizeof RX_ESC_TAIL; k++) {
		if (ml_rx_byte(&rx, RX_ESC_TAIL[k], &f)) {
			fail("ml_rx_byte_examples", "no frame", "a frame");
			return false;
		}
	}
	for (size_t k = 0; k < sizeof B_CONNECT_OUT; k++) {
		got = ml_rx_byte(&rx, B_CONNECT_OUT[k], &f);
	}
	if (!got) {
		fail("ml_rx_byte_examples", "the following whole frame accepted", "not accepted");
		return false;
	}
	return true;
}

static void run_rx(void)
{
	if (run_rx_bytes() && run_rx_bitflip() && run_rx_prefix() && run_rx_esc_tail())
		ok("ml_rx_byte_examples");
}

#if LEVEL >= 2
static void run_may_send(void)
{
	for (size_t i = 0; i < sizeof MAY_CASES / sizeof MAY_CASES[0]; i++) {
		const struct may_case *c = &MAY_CASES[i];

		example = c->name;
		bool got = ml_may_send(c->vs, c->va, c->window);

		if (got != c->want) {
			fail("ml_may_send_examples", c->want ? "true" : "false", got ? "true" : "false");
			return;
		}
	}
	ok("ml_may_send_examples");
}

static void run_acked(void)
{
	for (size_t i = 0; i < sizeof ACK_CASES / sizeof ACK_CASES[0]; i++) {
		const struct ack_case *c = &ACK_CASES[i];

		example = c->name;
		uint8_t got = ml_acked(c->nr, c->va, c->vs);

		if (got != c->want) {
			char e[16], g[16];

			snprintf(e, sizeof e, "%u", c->want);
			snprintf(g, sizeof g, "%u", got);
			fail("ml_acked_examples", e, g);
			return;
		}
	}
	ok("ml_acked_examples");
}
#endif

int main(void)
{
	run_fcs();
	run_build();
	run_rx();
#if LEVEL >= 2
	run_may_send();
	run_acked();
#endif
	printf("%d cases: %d passed, %d failed\n", total, total - failed, failed);
	return failed ? 1 : 0;
}
