/* Scripted smoke OBC: NOT a solution.
 *
 * Sends 0x200 OBC_SWITCH with the fixed switch schedule of its plan.h on change and every 500 ms,
 * and answers nothing.  It exists to drive the trusted bus node through the scenario.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "plan.h"

#define ID_SWITCH 0x200u

static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));

static void log_line(const char *fmt, ...)
{
	char body[128];
	va_list ap;
	unsigned int key;

	va_start(ap, fmt);
	vsnprintf(body, sizeof(body), fmt, ap);
	va_end(ap);
	key = irq_lock();
	printk("%s\n", body);
	irq_unlock(key);
}

static void send_switch(uint8_t bits)
{
	struct can_frame f = {.id = ID_SWITCH, .dlc = 8u, .flags = 0u};
	int rc;

	memset(f.data, 0, sizeof(f.data));
	f.data[0] = bits;
	rc = can_send(can, &f, K_MSEC(5), NULL, NULL);
	if (rc != 0) {
		log_line("%llu TXERR id=0x200 rc=%d", (unsigned long long)k_uptime_get(), rc);
	}
}

int main(void)
{
	size_t ci = 0;
	uint8_t bits = 0;
	int64_t next_keepalive = 0;

	if (device_is_ready(can)) {
		(void)can_set_mode(can, CAN_MODE_NORMAL);
		(void)can_start(can);
	}
	log_line("%llu BOOT node=obc-smoke seed=%u level=%u", (unsigned long long)k_uptime_get(),
		 (unsigned)CS_SEED, (unsigned)CS_LEVEL);
	for (;;) {
		int64_t now = k_uptime_get();

		if (now >= (int64_t)CS_END_MS) {
			break;
		}
		bool due = false;

		while (ci < CS_SMOKE_COUNT && (int64_t)cs_smoke[ci].t_ms <= now) {
			bits = cs_smoke[ci].bits;
			ci++;
			due = true;
		}
		if (now >= next_keepalive) {
			due = true;
			while (next_keepalive <= now) {
				next_keepalive += 500;
			}
		}
		if (due) {
			send_switch(bits);
			log_line("%llu SW bits=%u", (unsigned long long)k_uptime_get(), (unsigned)bits);
		}
		int64_t next = ci < CS_SMOKE_COUNT ? (int64_t)cs_smoke[ci].t_ms : INT64_MAX;

		if (next_keepalive < next) {
			next = next_keepalive;
		}
		if (next > (int64_t)CS_END_MS) {
			next = (int64_t)CS_END_MS;
		}
		now = k_uptime_get();
		if (next <= now) {
			next = now + 1;
		}
		k_sleep(K_TIMEOUT_ABS_MS(next));
	}
	return 0;
}
