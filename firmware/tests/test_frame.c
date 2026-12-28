/* The statement's worked examples and a few more, on the host. Each line shows what your function
 * returned. The grader runs cases like these with values drawn anew each time. No case fixes how long a silence drops a frame beyond
 * what the statement says: 12 ms inside a frame are kept, 130 ms are not.
 */
#include <stdio.h>
#include <string.h>

#include <turnkeeper.h>

#ifndef TK_LEVEL
#define TK_LEVEL 2
#endif
#define BYTE_US 260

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
		printf("%02x ", p[i]);
	}
}

static const uint8_t token35[] = { 0x55, 0xff, 0x00, 0x05, 0x03, 0x00, 0x00, 0xfa };
static const uint8_t poll83[] = { 0x55, 0xff, 0x01, 0x03, 0x08, 0x00, 0x00, 0x28 };
static const uint8_t ask83[] = { 0x55, 0xff, 0x05, 0x03, 0x08, 0x00, 0x03, 0x37, 0x01, 0x12, 0x07, 0x8e, 0x4e };
static const uint8_t full83[] = { 0x55, 0xff, 0x06, 0x03, 0x08, 0x00, 0x10, 0x4e, 0x00, 0x01, 0x02, 0x03, 0x04,
				  0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f, 0xe9, 0x13 };

/* the check values are the returns before the inversion */
static void header_crc(const char *name, const uint8_t *p, size_t n, uint8_t want)
{
	uint8_t got = tk_header_crc(p, n);

	printf("tk_header_crc %s got=%02x", name, got);
	verdict(got == want);
}

static void data_crc(const char *name, const uint8_t *p, size_t n, uint16_t want)
{
	uint16_t got = tk_data_crc(p, n);

	printf("tk_data_crc %s got=%04x", name, got);
	verdict(got == want);
}

static void build(const char *name, uint8_t type, uint8_t dst, uint8_t src, const uint8_t *data, size_t len,
		  const uint8_t *want, size_t n)
{
	uint8_t got[TK_MAX_DATA + 10] = { 0 };
	size_t m = tk_frame_build(got, type, dst, src, data, len);

	printf("tk_frame_build %s got=", name);
	show(got, m <= sizeof(got) ? m : sizeof(got));
	verdict(m == n && !memcmp(got, want, n));
}

/* One receiver's life: the frames it gives, as type:dst:src:len, in order. */
static struct tk_rx rx;
static uint32_t now;
static char seen[200];

static void start(void)
{
	memset(&rx, 0, sizeof(rx));
	seen[0] = 0;
	now = 1000000;
}

static void feed(const uint8_t *p, size_t n)
{
	struct tk_frame f;

	for (size_t i = 0; i < n; i++, now += BYTE_US) {
		memset(&f, 0, sizeof(f));
		if (tk_rx_byte(&rx, p[i], now, &f) && strlen(seen) < 150) {
			sprintf(seen + strlen(seen), "%u:%u:%u:%u", f.type, f.dst, f.src, f.len);
			for (unsigned int k = 0; k < f.len && k < 3; k++) {
				sprintf(seen + strlen(seen), ".%02x", f.data[k]);
			}
			strcat(seen, " ");
		}
	}
}

static void silence(uint32_t us)
{
	now += us;
}

static void gave(const char *name, const char *want)
{
	printf("tk_rx_byte %s got=[%s]", name, seen);
	verdict(!strcmp(seen, want));
}

static void receiver(void)
{
	uint8_t wrong[sizeof(ask83)];
	/* 300 bytes of data for station 15, with a token for station 3 inside */
	static uint8_t longer[8 + 300 + 2] = { 0x55, 0xff, 0x06, 0x0f, 0x08, 0x01, 0x2c, 0x97 };
	static const uint8_t noise[] = { 0x00, 0xff, 0x55, 0x12, 0x55, 0x55 };
	static const uint8_t inside[] = { 0x55, 0xff, 0x00, 0x03, 0x08, 0x00, 0x00, 0xae };

	start();
	feed(ask83, sizeof(ask83));
	gave("request byte by byte", "5:3:8:3.01.12.07 ");

	start();
	feed(noise, sizeof(noise));
	feed(poll83 + 1, sizeof(poll83) - 1);
	gave("noise and a doubled 55 before a poll", "1:3:8:0 ");

	start();
	feed(ask83, 5);
	silence(12000);
	feed(ask83 + 5, sizeof(ask83) - 5);
	gave("12 ms inside a frame", "5:3:8:3.01.12.07 ");

	start();
	feed(ask83, 5);
	silence(130000);
	feed(poll83, sizeof(poll83));
	gave("130 ms inside a frame, then a poll", "1:3:8:0 ");

	start();
	memcpy(wrong, poll83, sizeof(poll83));
	wrong[7] ^= 0x5a;
	feed(wrong, sizeof(poll83));
	feed(token35, sizeof(token35));
	gave("wrong header check, then a token", "0:5:3:0 ");

	start();
	memcpy(wrong, ask83, sizeof(ask83));
	wrong[sizeof(ask83) - 1] ^= 0x5a;
	feed(wrong, sizeof(ask83));
	feed(poll83, sizeof(poll83));
	gave("wrong data check, then a poll", "1:3:8:0 ");

	start();
	memcpy(longer + 68, inside, sizeof(inside));
	feed(longer, sizeof(longer));
	feed(poll83, sizeof(poll83));
	gave("a 300-byte frame counted through, then a poll", "1:3:8:0 ");

	start();
	feed(full83, sizeof(full83));
	gave("16 bytes of data", "6:3:8:16.00.01.02 ");
}

int main(void)
{
	static const uint8_t h1[] = { 0x00, 0x05, 0x03, 0x00, 0x00 };
	static const uint8_t h2[] = { 0x01, 0x03, 0x08, 0x00, 0x00 };
	static const uint8_t h3[] = { 0x05, 0x03, 0x08, 0x00, 0x03 };
	static const uint8_t d1[] = { 0x01, 0x12, 0x07 };
	static const uint8_t d2[] = { 0x81, 0x12, 0x07, 0x0b, 0xea };
	static const uint8_t d3[] = { 0x10, 0x2a, 0x01 };
	static const uint8_t full[] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 };

	header_crc("token 3->5", h1, 5, 0x05);
	header_crc("poll 8->3", h2, 5, 0xd7);
	header_crc("request 8->3", h3, 5, 0xc8);
	data_crc("01 12 07", d1, sizeof(d1), 0xb171);
	data_crc("81 12 07 0b ea", d2, sizeof(d2), 0x6bb7);
	data_crc("10 2a 01", d3, sizeof(d3), 0x736c);
	build("token 3->5", TK_TOKEN, 5, 3, NULL, 0, token35, sizeof(token35));
	build("poll 8->3", TK_POLL, 3, 8, NULL, 0, poll83, sizeof(poll83));
	build("request 8->3", TK_REQUEST, 3, 8, d1, sizeof(d1), ask83, sizeof(ask83));
	build("16 bytes of data", TK_DATA, 3, 8, full, sizeof(full), full83, sizeof(full83));
	receiver();
#if TK_LEVEL >= 2
	static const struct { uint8_t a, want; } next[] = { { 4, 5 }, { 15, 0 }, { 2, 4 } };

	for (int i = 0; i < 3; i++) {
		uint8_t got = tk_next_address(next[i].a, 3);

		printf("tk_next_address %u (self 3) got=%u", next[i].a, got);
		verdict(got == next[i].want);
	}
	for (uint8_t a = 2; a <= 4; a++) {
		uint32_t got = tk_slot_us(a);

		printf("tk_slot_us %u got=%u", a, (unsigned int)got);
		verdict(got == 500000u + 10000u * a);
	}
#endif
	printf("%d of %d passed\n", cases - bad, cases);
	return bad != 0;
}
