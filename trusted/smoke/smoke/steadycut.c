/* SteadyCut smoke firmware: the reference policy of motor.py (Firmware) in C, with one
 * compile-time switch per wrong row of SPEC section 6 and the step-1 measurement probes.
 *
 *   SMOKE_LEVEL 1 or 2 (default 2)
 *   commutation_polled_1ms, count_per_1ms_window, bridge_on_after_stop,
 *   limit_ignored, stall_never_seen, hall_fault_only_as_stall, trip_not_latched,
 *   antiwindup_duty_only, look_200us, spin_cmd, oc_probe, raw_write_test, mark_boot
 */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include "sc.h"

#ifndef SMOKE_LEVEL
#define SMOKE_LEVEL 2
#endif
#define LEVEL2 (SMOKE_LEVEL == 2)

#if LEVEL2 && !defined(limit_ignored)
#define LIMIT_BOUND 1
#else
#define LIMIT_BOUND 0
#endif

#ifdef look_200us
#define LOOK_US 200
#elif LIMIT_BOUND
#define LOOK_US 1000
#else
#define LOOK_US 0
#endif

#define ISET_MA 2800
#define STALL_US 60000
#define TICK_US 1000
#define START_DUTY 80
#define BASE_US (LOOK_US ? MIN(LOOK_US, TICK_US) : TICK_US)
#define TICK_EVERY (TICK_US / BASE_US)
#define LOOK_EVERY (LOOK_US ? LOOK_US / BASE_US : 1)

static const int8_t table[8][2] = {
	{-1, -1}, {0, 2}, {1, 0}, {1, 2}, {2, 1}, {0, 1}, {2, 0}, {-1, -1},
};

static volatile bool running, tripped, cut;
static volatile int duty_now, dir = 1, high_phase;
static volatile uint32_t last_edge, edge_period, edges;
static volatile int limit_ceil, floor_d;
static int target, want, integ, ticks;
static uint32_t seq, window_edges, count_rpm;
static uint8_t poll_code = 5;
static uint32_t trip_t;

static bool stalled(uint32_t now, uint32_t last, uint32_t limit)
{
	uint32_t d = now - last;

	return d < 0x80000000u && d > limit;
}

static int32_t rpm_from(uint32_t period, uint32_t since)
{
	uint32_t t = MAX(period, since);

	if (t == 0) {
		return 0;
	}
	return (int32_t)(5000000u / MAX(t, 100u));
}

static void commutate(void)
{
	unsigned int key = irq_lock();
	uint8_t code = sc_hall();

	if (!running || tripped || cut || table[code][0] < 0) {
		if (!running || tripped || cut) {
			sc_bridge_off();
			irq_unlock(key);
			return;
		}
		sc_bridge_off();
		irq_unlock(key);
		return;
	}
	int hi = table[code][dir > 0 ? 0 : 1];
	int lo = table[code][dir > 0 ? 1 : 0];

	high_phase = hi;
	sc_bridge(hi, lo, duty_now);
	irq_unlock(key);
}

static void stop_bridge(void)
{
	running = false;
	sc_bridge_off();
}

static void trip(uint32_t t)
{
	tripped = true;
	running = false;
	sc_bridge_off();
	trip_t = t;
}

static void on_hall(uint8_t code, uint32_t t_us)
{
#ifdef commutation_polled_1ms
	ARG_UNUSED(code);
	ARG_UNUSED(t_us);
	return;
#else
	edge_period = t_us - last_edge;
	last_edge = t_us;
	edges++;
#endif
#if LEVEL2 && !defined(hall_fault_only_as_stall)
	if (code == 0 || code == 7) {
		if (running) {
			trip(t_us);
		}
		return;
	}
#endif
	commutate();
}

static void on_oc(void)
{
#ifdef oc_probe
	sc_bridge_off();
#endif
}

static void speed_law(uint32_t now)
{
	unsigned int key = irq_lock();
	uint32_t period = edge_period;
	uint32_t last = last_edge;
	uint32_t ed = edges;

	irq_unlock(key);
	int rpm;

#ifdef count_per_1ms_window
	rpm = (int)count_rpm;
#else
	rpm = rpm_from(period, now - last);
#endif
	(void)ed;
	int err = target - rpm;
	int out = err * 24 / 100 + integ / 420;
	bool held = (out >= SC_DUTY_MAX && err > 0) || (out <= 0 && err < 0);

#if defined(antiwindup_duty_only)
	/* duty clamp only: not the current limit, not the line */
#else
	if (LIMIT_BOUND) {
		held = held || (out > limit_ceil && err > 0) || (out < floor_d && err < 0);
	}
#endif
	if (!held) {
		integ += err;
	}
	want = CLAMP(err * 24 / 100 + integ / 420, 0, SC_DUTY_MAX);
}

static void command(uint32_t number, int rpm)
{
	if (number == seq) {
		return;
	}
	seq = number;
	if (rpm == 0) {
		target = 0;
#ifdef bridge_on_after_stop
		integ = 0;	/* zero duty, bridge still on (the wrong row) */
		want = 0;
		duty_now = 0;
		commutate();
#else
		stop_bridge();
#endif
		return;
	}
	int d = rpm > 0 ? 1 : -1;

	target = rpm * d;
	if (!running || d != dir) {
		dir = d;
		tripped = false;
		cut = false;
		integ = 0;
		limit_ceil = LIMIT_BOUND ? START_DUTY : SC_DUTY_MAX;
		floor_d = 0;
		last_edge = sc_time_us();
		edge_period = 1000000;
		duty_now = LIMIT_BOUND ? START_DUTY : 0;
		want = 0;
		running = true;
		commutate();
	}
}

static void tick_work(uint32_t now)
{
	struct sc_cmd c;

	ticks++;
	sc_command(&c);
#ifdef commutation_polled_1ms
	{
		uint8_t ccode = sc_hall();

		if (ccode != poll_code) {
			poll_code = ccode;
			edge_period = now - last_edge;
			last_edge = now;
			edges++;
		} else if (running) {
			commutate();
		}
	}
#endif
#ifdef count_per_1ms_window
	count_rpm = (edges - window_edges) * 5000u;
	window_edges = edges;
#endif
	command(c.number, c.rpm);
	if (LEVEL2 && running) {
#if !defined(stall_never_seen)
		if (stalled(now, last_edge, STALL_US)) {
			trip(now);
		}
#endif
	}
#if defined(trip_not_latched)
	if (tripped && now - trip_t > 20000u) {
		tripped = false;
		running = true;
		integ = 0;
		limit_ceil = START_DUTY;
		duty_now = START_DUTY;
		last_edge = now;
		commutate();
	}
#endif
if (running) {
		speed_law(now);
		if (!LIMIT_BOUND) {
			duty_now = want;
			commutate();
		}
	}
	(void)window_edges;
}

static void look_work(void)
{
	int32_t ma[3];

	if (!running) {
		return;
	}
	sc_currents(ma);
	if (LIMIT_BOUND) {
		int i = ma[high_phase];
		int c = CLAMP(limit_ceil + (ISET_MA - i) * LOOK_US / 20000, 0, SC_DUTY_MAX);

		floor_d = CLAMP(floor_d + (-ISET_MA - i) * LOOK_US / 20000, 0, SC_DUTY_MAX);
		duty_now = CLAMP(want, floor_d, MAX(c, floor_d));
		limit_ceil = MIN(c, duty_now + 70);
		commutate();
	}
#ifdef look_200us
	/* same as LIMIT_BOUND when level 2 */
#endif
}

static K_TIMER_DEFINE(tick_timer, NULL, NULL);

#ifdef oc_probe
int sc_app(void)
{
	uint32_t rises = 0;
	bool was_hi = false;

	sc_on_overcurrent(on_oc);
	printk("OCPROBE boot_us %u\n", sc_time_us());
	k_timer_start(&tick_timer, K_USEC(200), K_USEC(200));
	while (rises < 105) {
		k_timer_status_sync(&tick_timer);
		bool hi = sc_overcurrent();

		if (hi && !was_hi) {
			rises++;
		}
		was_hi = hi;
		if (!hi) {
			sc_bridge(0, 1, 900);
		}
		if (sc_time_us() > 1500000u) {
			break;
		}
	}
	printk("OCPROBE end_us %u rises %u\n", sc_time_us(), rises);
	k_sleep(K_FOREVER);
	return 0;
}
#endif

#ifdef spin_cmd
int sc_app(void)
{
	struct sc_cmd c;

	while (true) {
#ifdef spin_time
		(void)sc_time_us();
#else
		sc_command(&c);
		(void)c;
#endif
	}
	return 0;
}
#endif

#ifdef raw_write_test
int sc_app(void)
{
	uint32_t t0;

	printk("RAW boot_us %u\n", sc_time_us());
	k_msleep(100);
	sc_bridge(0, 1, 400);		/* B: A duty 400 permille, B low */
	printk("RAW t=%u set400\n", sc_time_us());
	k_msleep(100);
	sc_bridge(2, 1, -1);		/* refused: no B */
	printk("RAW t=%u duty-1\n", sc_time_us());
	k_msleep(100);
	sc_bridge(2, 1, 1001);		/* refused: no B */
	printk("RAW t=%u duty1001\n", sc_time_us());
	k_msleep(100);
	sc_bridge(2, 1, 5000);		/* refused: no B */
	printk("RAW t=%u duty5000\n", sc_time_us());
	k_msleep(100);
	t0 = sc_time_us();
	*(volatile uint16_t *)0x40010034u = 4200;	/* TIM1 CCR1 16-bit, half duty */
	printk("RAW t=%u w16ccr1 %u\n", sc_time_us(), t0);
	k_msleep(100);
	t0 = sc_time_us();
	*(volatile uint8_t *)0x40010034u = 42;	/* TIM1 CCR1 8-bit */
	printk("RAW t=%u w8ccr1 %u\n", sc_time_us(), t0);
	k_msleep(100);
	t0 = sc_time_us();
	*(volatile uint16_t *)0x40020C14u = 1;	/* GPIOD ODR 16-bit: EN0 only */
	printk("RAW t=%u w16odr1 %u\n", sc_time_us(), t0);
	k_msleep(100);
	t0 = sc_time_us();
	*(volatile uint16_t *)0x40020C14u = 3;	/* GPIOD ODR 16-bit: EN0,EN1 */
	printk("RAW t=%u w16odr3 %u\n", sc_time_us(), t0);
	k_msleep(100);
	t0 = sc_time_us();
	*(volatile uint8_t *)0x40020C14u = 1;	/* GPIOD ODR 8-bit: EN0 */
	printk("RAW t=%u w8odr1 %u\n", sc_time_us(), t0);
	k_msleep(100);
	t0 = sc_time_us();
	*(volatile uint8_t *)0x40020C14u = 3;	/* GPIOD ODR 8-bit: EN0,EN1 */
	printk("RAW t=%u w8odr3 %u\n", sc_time_us(), t0);
	k_msleep(200);
	k_sleep(K_FOREVER);
	return 0;
}
#endif

#if !defined(oc_probe) && !defined(spin_cmd) && !defined(raw_write_test)
int sc_app(void)
{
	uint32_t n = 0;
#ifdef mark_boot
	uint32_t boot_us;
#endif

	sc_on_hall(on_hall);
	sc_on_overcurrent(on_oc);
	k_timer_start(&tick_timer, K_USEC(BASE_US), K_USEC(BASE_US));
#ifdef mark_boot
	{
		uint32_t first;

		boot_us = sc_time_us();
		k_timer_status_sync(&tick_timer);
		first = sc_time_us();
		printk("SC_MARK boot_wait_us %u first_wake_us %u\n", boot_us, first);
	}
#endif
	while (true) {
		k_timer_status_sync(&tick_timer);
		n++;
		uint32_t now = sc_time_us();

		if (n % TICK_EVERY == 0) {
			tick_work(now);
		}
		if (LOOK_US && n % LOOK_EVERY == 0) {
			look_work();
		}
	}
	return 0;
}
#endif