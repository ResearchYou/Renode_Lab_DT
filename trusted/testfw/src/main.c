/*
 * UnderDeck plant test firmware: no controller, only the three test modes of qd-01.
 *
 * The hub IRQ wakes a thread through a semaphore; the thread services one sample and writes
 * LOOP with the IMU_SEQ it used. Mode 0 never touches the motor registers (they stay at the
 * plant's unwritten default 1000 us). Mode 1 writes 1600 us to all four motors from the first
 * sample with RC_ARM=1. Mode 2 does the same until t = 6.0 s (IMU_SEQ 3000) and then writes
 * 1000 us.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>

#define HUB(off) (*(volatile uint32_t *)(DT_REG_ADDR(DT_NODELABEL(hub)) + (off)))

#define REG_STATUS    0x04
#define REG_IMU_SEQ   0x08
#define REG_RC_ARM    0x24
#define REG_MOTOR0    0x30
#define REG_MODE      0x40
#define REG_LOOP      0x44

#define STATUS_IMU 0x1u
#define IRQ_LINE 62
#define TESTFW_MODE CONFIG_TESTFW_MODE

/* IMU_SEQ is 1 at the first sample (t = 2 ms), so 3000 is t = 6.0 s. */
#define CUT_SEQ 3000u

static K_SEM_DEFINE(imu_sem, 0, 1);
static volatile uint32_t isr_status;

static void hub_isr(const void *arg)
{
	ARG_UNUSED(arg);

	isr_status |= HUB(REG_STATUS);
	k_sem_give(&imu_sem);
}

static uint32_t take_status(void)
{
	unsigned int key = irq_lock();
	uint32_t status = isr_status;

	isr_status = 0;
	irq_unlock(key);
	return status;
}

static void set_motors(uint32_t pulse)
{
	for (uint32_t i = 0; i < 4; i++) {
		HUB(REG_MOTOR0 + 4 * i) = pulse;
	}
}

static void write_mode(uint32_t mode)
{
	HUB(REG_MODE) = mode;
}

int main(void)
{
	uint32_t last_mode = 0;

	printk("testfw mode=%d\n", TESTFW_MODE);
	IRQ_CONNECT(IRQ_LINE, 0, hub_isr, NULL, 0);
	irq_enable(IRQ_LINE);
	write_mode(0);

	while (true) {
		k_sem_take(&imu_sem, K_FOREVER);
		uint32_t status = take_status();
		uint32_t seq = HUB(REG_IMU_SEQ);

		if ((status & STATUS_IMU) == 0) {
			continue;
		}

		if (TESTFW_MODE != 0) {
			uint32_t arm = HUB(REG_RC_ARM);
			uint32_t mode = 0;

			if (arm != 0) {
				uint32_t pulse = 1600;

				if (TESTFW_MODE == 2 && seq >= CUT_SEQ) {
					pulse = 1000;
					mode = 3;
				} else {
					mode = 1;
				}
				set_motors(pulse);
			}
			if (mode != last_mode) {
				write_mode(mode);
				last_mode = mode;
			}
		}
		HUB(REG_LOOP) = seq;
	}
	return 0;
}