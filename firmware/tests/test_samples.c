/* Sample host tests of the pure functions: a quick check, not the grader.
 * Build and run with tests/run.sh.  The grader has many more cases and draws its values.
 */
#include <stdio.h>
#include <string.h>

#include "mbap.h"
#include "rtu.h"

static int failed;

static void check(const char *name, int ok)
{
	if (!ok) {
		printf("FAIL %s\n", name);
		failed++;
	} else {
		printf("PASS %s\n", name);
	}
}

int main(void)
{
	/* CRC-16/MODBUS of "123456789" is 0x4B37. */
	check("crc-123456789", crc16_modbus((const uint8_t *)"123456789", 9) == 0x4B37);

	/* A read of one holding register at address 0 from unit 1. */
	uint8_t req_adu[] = {0x00, 0x01, 0x00, 0x00, 0x00, 0x06, 0x01, 0x03, 0x00, 0x00, 0x00, 0x01};
	struct mbap h;

	memset(&h, 0, sizeof(h));
	check("mbap-parse-whole", mbap_parse(req_adu, sizeof(req_adu), &h) == 12);
	check("mbap-parse-fields", h.tid == 1 && h.proto == 0 && h.length == 6 && h.unit == 1);
	check("mbap-parse-short", mbap_parse(req_adu, 5, &h) == 0);
	uint8_t bad_len[] = {0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x01, 0x03};
	check("mbap-parse-bad-length", mbap_parse(bad_len, sizeof(bad_len), &h) < 0);

	uint8_t pdu[] = {0x03, 0x02, 0x00, 0x2A};
	uint8_t out[16];

	h.tid = 0x1234;
	h.unit = 7;
	size_t n = mbap_build(out, &h, pdu, sizeof(pdu));
	uint8_t want_adu[] = {0x12, 0x34, 0x00, 0x00, 0x00, 0x05, 0x07, 0x03, 0x02, 0x00, 0x2A};

	check("mbap-build", n == sizeof(want_adu) && memcmp(out, want_adu, n) == 0);

	/* Unit 1, read holding register 0, quantity 1: CRC 84 0A, low byte first. */
	uint8_t req_pdu[] = {0x03, 0x00, 0x00, 0x00, 0x01};

	n = rtu_build(out, 1, req_pdu, sizeof(req_pdu));
	uint8_t want_rtu[] = {0x01, 0x03, 0x00, 0x00, 0x00, 0x01, 0x84, 0x0A};

	check("rtu-build", n == sizeof(want_rtu) && memcmp(out, want_rtu, n) == 0);

	uint8_t bad[] = {0x01, 0x03, 0x02, 0x12, 0x34, 0xB5, 0x33};

	n = rtu_build(out, 1, (const uint8_t[]){0x03, 0x02, 0x12, 0x34}, 4);
	check("rtu-check-good", n == 7 && rtu_check(out, n, 1, 0x03) == 4);
	bad[sizeof(bad) - 1] ^= 1;
	check("rtu-check-bad-crc", rtu_check(bad, sizeof(bad), 1, 0x03) < 0);

	/* A reply in two parts, 500 us apart, is done 2.5 ms after its last byte. */
	struct rtu_rx rx;

	memset(&rx, 0, sizeof(rx));
	check("rx-empty", !rtu_rx_done(&rx, 10000));
	for (size_t i = 0; i < 4; i++) {
		rtu_rx_byte(&rx, out[i], 0);
	}
	for (size_t i = 4; i < n; i++) {
		rtu_rx_byte(&rx, out[i], 500);
	}
	check("rx-paused", rtu_rx_done(&rx, 3000));

	printf("%d sample(s) failed\n", failed);
	return failed ? 1 : 0;
}
