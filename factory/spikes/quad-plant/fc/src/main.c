/*
 * qd-sp1 firmware: one app, MODE picks the question.
 *
 * The hub IRQ wakes a thread through a semaphore; the thread does one control step per IMU
 * sample and sleeps the rest of the time, so Renode can skip ahead.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>

/* REG_* are byte offsets: HUB(REG_STATUS) reads 0x50000004 (indexing a uint32_t pointer with
 * them read 4x the offset, so STATUS was never read and the level IRQ never dropped). */
#define HUB(off) (*(volatile uint32_t *)(DT_REG_ADDR(DT_NODELABEL(hub)) + (off)))
#define CPU_MHZ 168U

#define REG_ID        0x00
#define REG_STATUS    0x04
#define REG_IMU_SEQ   0x08
#define REG_ACC_Z     0x0C
#define REG_BARO_SEQ  0x10
#define REG_BARO_P    0x14
#define REG_RC_SEQ    0x20
#define REG_RC_ARM    0x24
#define REG_RC_ALT_MM 0x28
#define REG_MODE      0x40
#define REG_LOOP      0x44

#define STATUS_IMU  0x1u
#define STATUS_BARO 0x2u

#define HUB_ID 0x51484231u
#define IRQ_LINE 62 /* csharp-irq-probe's verified line */

#define MODE_IDLE 1
#define MODE_PWM  2
#define MODE_FLY  4

/* The Kconfig symbol, set with west build -- -DCONFIG_APP_MODE=<n> */
#define APP_MODE CONFIG_APP_MODE

/* BARO_SRC: 1 the plant's barometer (0.34 m noise); 0 the same but stuck after 38 s, the
 * C# writer's own fault (the plant may leave its barometer working for Q4). */
#ifndef BARO_SRC
#define BARO_SRC 1
#endif
#ifndef HOVER
#define HOVER 0.60
#endif

#define REPORT_MS 100
#define PWM_PERIOD_US 2500u   /* 400 Hz */
#define PWM_OFF_US 1000u

static K_SEM_DEFINE(imu_sem, 0, 1);
static const struct device *const pwm = DEVICE_DT_GET(DT_NODELABEL(pwm3));

static volatile uint32_t isr_calls;
static volatile uint32_t isr_last_seq;
static volatile uint32_t isr_gaps;
static volatile uint32_t loop_count;
static volatile uint32_t isr_status;

/* The hub holds its IRQ high until STATUS is read, so the ISR reads it (and keeps the bits for
 * the thread); a thread-side read would leave the level up and the ISR re-entering. */
static void hub_isr(const void *arg)
{
	ARG_UNUSED(arg);

	isr_status |= HUB(REG_STATUS);
	isr_calls++;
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

static void hub_init(void)
{
	IRQ_CONNECT(IRQ_LINE, 0, hub_isr, NULL, 0);
	irq_enable(IRQ_LINE);
}

static void set_pulses(uint32_t p0, uint32_t p1, uint32_t p2, uint32_t p3)
{
	const uint32_t pulses[4] = { p0, p1, p2, p3 };
	uint32_t failed = 0;

	for (uint32_t i = 0; i < 4; i++) {
		int rc = pwm_set(pwm, i, PWM_USEC(PWM_PERIOD_US), PWM_USEC(pulses[i]),
				 PWM_POLARITY_NORMAL);

		if (rc != 0) {
			failed |= 1u << i;
		}
	}
	if (failed) {
		printk("PWM set failed mask=%#x\n", failed);
	}
}

static void idle_loop(void)
{
	uint32_t samples = 0, last_report = 0, expected = 0;

	while (true) {
		k_sem_take(&imu_sem, K_FOREVER);
		uint32_t seq = HUB(REG_IMU_SEQ);

		(void)take_status();
		if (seq != expected + 1) {
			isr_gaps++;
		}
		expected = seq;
		samples++;
		uint32_t now = k_uptime_get_32();

		if (now - last_report >= REPORT_MS) {
			last_report = now;
			printk("Q1 t=%u samples=%u seq=%u calls=%u gaps=%u\n", now, samples, seq,
			       isr_calls, isr_gaps);
		}
	}
}

static void pwm_ramp(void)
{
	static const uint32_t steps[4] = { 1000, 1250, 1500, 2000 };

	set_pulses(1000, 1000, 1000, 1000);
	for (int round = 0; round < 2; round++) {
		for (int i = 0; i < 4; i++) {
			/* Each channel alone, the others at 1000 us, so a swap shows. */
			uint32_t p[4] = { PWM_OFF_US, PWM_OFF_US, PWM_OFF_US, PWM_OFF_US };

			p[i] = steps[round * 2 + (i & 1)];
			set_pulses(p[0], p[1], p[2], p[3]);
			printk("Q2 step=%d pulses=%u %u %u %u\n", round * 2 + (i & 1), p[0], p[1],
			       p[2], p[3]);
			k_msleep(100);
		}
	}
	set_pulses(steps[0], steps[1], steps[2], steps[3]);
	printk("Q2 final 1000 1250 1500 2000\n");
	k_msleep(100);
	set_pulses(steps[3], steps[2], steps[1], steps[0]);
	printk("Q2 final 2000 1500 1250 1000\n");
}

struct est {
	bool have_prev;
	double alt;
	double prev_alt;
	double ref;
	double alt_f;
	double vz_f;
	double baro_alt;
	double stuck_at;
	bool have_baro;
};

static struct est est;

static double clampd(double v, double lo, double hi)
{
	return v < lo ? lo : (v > hi ? hi : v);
}

/* BARO_SRC_LAKE: the baro is stuck at its 38 s value from 38 s on (the spec's fault). */
static bool baro_stuck(double now, double alt)
{
	if (now >= 38000 && !est.stuck_at) {
		est.stuck_at = alt;
	}
	return now >= 38000;
}

static uint32_t clamp_pulse(long p)
{
	return (uint32_t)clampd((double)p, 1000.0, 2000.0);
}

/* Crude P loop: baro altitude against a reference taken in the first 0.5 s, direction from
 * the baro difference. Hover feed-forward 0.60 everywhere, +-0.05 per m of error. */
static void control_step(void)
{
	uint32_t seq = HUB(REG_IMU_SEQ);
	uint32_t status = take_status();
	int32_t acc = (int32_t)HUB(REG_ACC_Z);
	uint32_t baro = HUB(REG_BARO_P);
	uint32_t arm = HUB(REG_RC_ARM);
	uint32_t sp = HUB(REG_RC_ALT_MM);
	uint32_t now = k_uptime_get_32();
	double alt = 0.0;
	double dt = 0.002;

	bool new_baro = (status & STATUS_BARO) != 0;

	if (!(status & STATUS_IMU)) {
		return;
	}
	if (new_baro) {
		/* BARO_P is only fresh on a BARO_NEW sample; on the other steps the idle thread
		 * keeps the last baro altitude. BARO_SRC=0 sticks the last value after 38 s. */
		alt = baro / (11.9 * 16.0);
		if (BARO_SRC == 0 && baro_stuck(now / 1000.0, alt)) {
			alt = est.stuck_at;
		}
		est.baro_alt = alt;
		est.have_baro = true;
	}
	alt = est.have_baro ? est.baro_alt : 0.0;
	if (!est.have_prev) {
		est.ref = alt;
		est.alt_f = alt;
		est.prev_alt = alt;
		est.have_prev = true;
	}
	if (now < 500) {
		est.ref = est.ref * 0.98 + alt * 0.02;
	}
	if (dt > 0.0 && dt < 0.1) {
		double raw = (alt - est.prev_alt) / dt;

		est.vz_f += (raw - est.vz_f) * 0.25;
	}
	est.prev_alt = alt;
	est.alt_f += (alt - est.alt_f) * 0.3;

	double u;
	if (!arm) {
		u = 0.0;
		HUB(REG_MODE) = 0;
	} else {
		double h = est.alt_f - est.ref;
		double vz = clampd(est.vz_f, -2.0, 2.0);
		double target = sp / 1000.0;
		double thr = HOVER + 0.05 * (target - h) - 0.04 * vz;

		u = clampd(thr, 0.0, 1.0);
	}
	uint32_t pulse = clamp_pulse(1000L + (long)(u * 1000.0 + 0.5));

	set_pulses(pulse, pulse, pulse, pulse);
	HUB(REG_LOOP) = seq;
	loop_count++;
	(void)acc;
}

static void fly_loop(void)
{
	uint32_t last_report = 0;

	while (true) {
		k_sem_take(&imu_sem, K_FOREVER);
		control_step();
		uint32_t now = k_uptime_get_32();

		if (now - last_report >= 1000) {
			last_report = now;
			printk("Q4 t=%u loops=%u isr=%u seq=%u alt_cm=%d\n", now, loop_count,
			       isr_calls, HUB(REG_IMU_SEQ), (int)(HUB(REG_BARO_P) / (11.9 * 16.0) * 100));
		}
	}
}

int main(void)
{
	printk("qdfc mode=%d\n", APP_MODE);
	if (!device_is_ready(pwm)) {
		printk("PWM not ready\n");
		return 0;
	}
	hub_init();
	if (APP_MODE == MODE_PWM) {
		pwm_ramp();
	}
	if (APP_MODE == MODE_FLY) {
		fly_loop();
	}
	idle_loop();
	return 0;
}