/* Step 1's measurements (SPEC section 9), one per build: MEAS=1 polls answered through a blocking
 * tk_bus_get, 2 through a 1 ms poll, 3 slow point reads between two marker bytes, 4 the report
 * register between two MARKs and the hand-over of a 21 byte frame.
 */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/sys_io.h>

#include <turnkeeper.h>

#define REG_MARK 0x50000014u

static void answer_polls(void)
{
	static struct tk_rx rx;
	struct tk_byte b;
	struct tk_frame f;
	uint8_t self = tk_address();

	for (;;) {
#if MEAS == 2
		while (!tk_bus_get(&b, K_NO_WAIT)) {
			k_msleep(1);
		}
#else
		(void)tk_bus_get(&b, K_FOREVER);
#endif
		if (tk_rx_byte(&rx, b.byte, b.t_us, &f) && f.type == TK_POLL && f.dst == self) {
			uint8_t out[8];

			tk_bus_send(out, tk_frame_build(out, TK_POLL_REPLY, f.src, self, NULL, 0));
		}
	}
}

static void slow_reads(void)
{
	static const uint8_t before = 0xAA, after = 0xBB;

	k_msleep(100);
	for (int i = 0; i < 100; i++) {
		uint32_t t0;

		tk_bus_send(&before, 1);
		t0 = tk_now_us();
		(void)tk_point_read(TK_SLOW_POINT + i);
		printk("READ_US %u\n", tk_now_us() - t0);
		tk_bus_send(&after, 1);
		k_usleep(5000 + 37 * i);
	}
}

static void outbox_and_send(void)
{
	static const uint8_t data[11] = { 0x10 };
	uint8_t out[TK_MAX_DATA + 10];
	size_t n = tk_frame_build(out, TK_DATA, 255, tk_address(), data, sizeof(data));
	int got = 0;

	k_msleep(100);
	for (int i = 0; i < 200; i++) {
		struct tk_msg m;

		sys_write32(4 * i, REG_MARK);
		sys_write32(4 * i + 1, REG_MARK);
		sys_write32(4 * i + 2, REG_MARK);
		got += tk_outbox_get(&m);
		sys_write32(4 * i + 3, REG_MARK);
		k_msleep(1);
	}
	printk("OUTBOX got=%d of 200\n", got);
	for (int i = 0; i < 100; i++) {
		uint32_t t0 = tk_now_us();

		tk_bus_send(out, n);
		printk("SEND_US %u n=%u\n", tk_now_us() - t0, (unsigned int)n);
		k_msleep(2);
	}
}

void tk_run(void)
{
	if (MEAS == 3) {
		slow_reads();
	} else if (MEAS == 4) {
		outbox_and_send();
	} else {
		answer_polls();
	}
	k_sleep(K_FOREVER);
}
