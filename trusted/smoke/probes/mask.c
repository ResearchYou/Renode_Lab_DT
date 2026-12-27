/* Q4: interrupts locked across k_sleep (MASK_BUSY=0) or k_busy_wait (MASK_BUSY=1), from 1, 2
 * and 3 s for 200 ms. Pulse and frame are handled in interrupt context, so the log shows when
 * the handlers ran. */
#include <zephyr/kernel.h>

#include "meter.h"
#include "smoke.h"

#ifndef MASK_BUSY
#define MASK_BUSY 0
#endif

static uint8_t rx[METER_REQ_LEN];
static size_t rx_len;

static void on_pulse(void)
{
	meter_pulses_take();
}

static void on_byte(uint8_t b)
{
	static uint8_t out[METER_ANS_LEN] = { METER_ANS_SOF, METER_CMD_READ };

	if (rx_len == 0 && b != METER_REQ_SOF) {
		return;
	}
	rx[rx_len++] = b;
	if (rx_len == METER_REQ_LEN) {
		rx_len = 0;
		mark(0x70);
		meter_send(out, sizeof(out));
	}
}

void app_run(void)
{
	meter_on_pulse(on_pulse);
	meter_on_byte(on_byte);
	meter_start();
	for (int i = 1; i <= 3; i++) {
		k_sleep(K_TIMEOUT_ABS_MS(i * 1000));
		unsigned int key = irq_lock();

		mark(1);
#if MASK_BUSY
		k_busy_wait(200000);
#else
		k_msleep(200);
#endif
		mark(2);
		irq_unlock(key);
		mark(3);
	}
	k_sleep(K_FOREVER);
}
