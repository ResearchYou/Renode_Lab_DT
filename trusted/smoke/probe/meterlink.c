/* lk03 probe firmware, laid over the smoke firmware (smoke ml_frame.c is kept).
 * One of PROBE_M1, PROBE_M2, PROBE_M3, PROBE_SPIN is chosen by -D at build time.
 */
#include <string.h>

#include <zephyr/sys/printk.h>

#include <meterlink.h>

#if defined(PROBE_M1)
/* M1: one ml_send of 300 bytes, later one ml_send of 1000 bytes, a counting pattern. */
void ml_run(void)
{
	uint8_t buf[1000];

	for (size_t i = 0; i < sizeof(buf); i++) {
		buf[i] = (uint8_t)(i & 0xFF);
	}
	k_sleep(K_MSEC(400));
	ml_send(buf, 300);
	k_sleep(K_MSEC(1000));
	ml_send(buf, 1000);
	k_sleep(K_FOREVER);
}

#elif defined(PROBE_M2)
/* M2: while the reader floods, send bursts of four 64-byte information frames in one
 * ml_send, drain the receive queue with polls, count whole good frames from ml_rx_byte.
 */
#define M2_STOP_US 2900000u

static size_t burst(uint8_t *out, uint8_t seq)
{
	size_t n = 0;
	uint8_t info[64];

	for (size_t i = 0; i < sizeof(info); i++) {
		info[i] = (uint8_t)(seq + i);
	}
	for (unsigned k = 0; k < 4; k++) {
		uint8_t ctrl = (uint8_t)(((seq + k) & 7) << 1);

		n += ml_build(out + n, ml_address(), ctrl, info, sizeof(info));
	}
	return n;
}

void ml_run(void)
{
	uint8_t buf[4 * 140 + 8];
	uint8_t tx[8];
	uint32_t count = 0;
	struct ml_rx rx;
	struct ml_frame f;
	uint8_t b;
	uint8_t seq = 0;

	memset(&rx, 0, sizeof(rx));
	while (ml_now_us() < 200000u) {
		k_sleep(K_MSEC(1));
	}
	while (ml_now_us() < M2_STOP_US) {
		size_t n = burst(buf, seq++);

		ml_send(buf, n);
		while (ml_byte_get(&b, 0)) {
			if (ml_rx_byte(&rx, b, &f)) {
				count++;
			}
		}
		if (count >= 1000) {
			break;
		}
	}
	/* the last frame it sends carries the count (four bytes, big endian) */
	tx[0] = (uint8_t)(count >> 24);
	tx[1] = (uint8_t)(count >> 16);
	tx[2] = (uint8_t)(count >> 8);
	tx[3] = (uint8_t)count;
	uint8_t frame[32];
	size_t fn = ml_build(frame, ml_address(), 0x00, tx, 4);

	ml_send(frame, fn);
	printk("M2 COUNT %u LOST %u\n", (unsigned)count, (unsigned)(1000u - count));
	k_sleep(K_FOREVER);
}

#elif defined(PROBE_M3)
/* M3: for each reader request, do ml_reg_read then (if reg has 0x1000 set) ml_fcs, then
 * send a prebuilt short answer frame whose first byte is FLAG. The answer has three bytes
 * between flags (not a whole frame); only its first RX stamp matters.
 */
static volatile uint16_t crc_sink;

void ml_run(void)
{
	static const uint8_t ans[5] = { ML_FLAG, 0x00, 0x00, 0x00, ML_FLAG };
	uint8_t val[ML_VALUE_MAX];
	struct ml_rx rx;
	struct ml_frame f;
	uint8_t b;

	memset(&rx, 0, sizeof(rx));
	for (;;) {
		if (!ml_byte_get(&b, 100000)) {
			continue;
		}
		if (!ml_rx_byte(&rx, b, &f)) {
			continue;
		}
		if (f.len != 4 || f.info[0] != 0x01) {
			continue;
		}
		uint16_t reg = (uint16_t)(f.info[2] << 8 | f.info[3]);
		size_t n = ml_reg_read(reg, val, sizeof(val));

		if (reg & 0x1000) {
			uint16_t c = ml_fcs(val, n);

			crc_sink = c;
			(void)crc_sink;
		}
		ml_send(ans, sizeof(ans));
	}
}

#elif defined(PROBE_SPIN)
/* M4: a firmware that never sleeps: it only polls ml_byte_get(b, 0). */
void ml_run(void)
{
	uint8_t b;

	for (;;) {
		(void)ml_byte_get(&b, 0);
	}
}

#else
#error "define one of PROBE_M1, PROBE_M2, PROBE_M3, PROBE_SPIN"
#endif