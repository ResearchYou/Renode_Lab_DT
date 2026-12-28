/* Uncompiled C sketch of the participant's two files, written for the typed-line count only.
 * Part 1: src/sc_pure.c. Part 2: src/steadycut.c. Lines marked "L2" are level 2's.
 * Count: non-blank lines, `awk` in SPEC.md section 1. Not a reference; not built by anything.
 */
/* ======================= src/sc_pure.c ======================= */
#include "sc.h"
#include "sc_pure.h"

#define KP_NUM 24
#define KP_DEN 100
#define KI_DEN 420

static const int8_t table[8][2] = {
	{-1, -1}, {0, 2}, {1, 0}, {1, 2}, {2, 1}, {0, 1}, {2, 0}, {-1, -1},
};

bool sc_commutate(uint8_t code, int dir, int *hi, int *lo)
{
	if (code > 7 || table[code][0] < 0) {
		return false;
	}
	*hi = table[code][dir > 0 ? 0 : 1];
	*lo = table[code][dir > 0 ? 1 : 0];
	return true;
}

int32_t sc_rpm(uint32_t period_us, uint32_t since_us)
{
	uint32_t t = period_us > since_us ? period_us : since_us;

	if (t == 0) {
		return 0;
	}
	if (t < 100) {
		t = 100;
	}
	return 5000000 / t;
}

int sc_pi_step(struct sc_pi *s, int32_t target, int32_t rpm, bool hold)
{
	int32_t err = target - rpm;
	int32_t duty;

	if (!hold) {
		s->integ += err;
	}
	duty = err * KP_NUM / KP_DEN + s->integ / KI_DEN;
	if (duty < 0) {
		return 0;
	}
	if (duty > SC_DUTY_MAX) {
		return SC_DUTY_MAX;
	}
	return duty;
}

int sc_limit_step(int bound, int32_t ma, int32_t limit_ma)			/* L2 */
{										/* L2 */
	int next = bound + (limit_ma - ma) / 20;				/* L2 */
										/* L2 */
	if (next < 0) {								/* L2 */
		return 0;							/* L2 */
	}									/* L2 */
	if (next > SC_DUTY_MAX) {						/* L2 */
		return SC_DUTY_MAX;						/* L2 */
	}									/* L2 */
	return next;								/* L2 */
}										/* L2 */

bool sc_stalled(uint32_t now_us, uint32_t last_edge_us, uint32_t limit_us)	/* L2 */
{										/* L2 */
	int32_t since = (int32_t)(now_us - last_edge_us);			/* L2 */
										/* L2 */
	return since > 0 && (uint32_t)since > limit_us;				/* L2 */
}										/* L2 */

/* ======================= src/steadycut.c ======================= */
#include <zephyr/kernel.h>
#include "sc.h"
#include "sc_pure.h"

#define TICK_US 1000
#define LIMIT_MA 2800								/* L2 */
#define STALL_US 60000								/* L2 */
#define START_DUTY 80								/* L2 */

static volatile bool running;
static volatile int dir = 1;
static volatile int duty;
static volatile uint32_t last_edge;
static volatile uint32_t edge_period;
static struct sc_pi pi;
static int32_t target;
static uint32_t seen;
static volatile bool tripped;							/* L2 */
static int high_phase;								/* L2 */
static int ceil_duty;								/* L2 */
static int floor_duty;								/* L2 */
static int want;								/* L2 */

static void drive(uint8_t code)
{
	unsigned int key = irq_lock();
	int hi, lo;

	if (running && sc_commutate(code, dir, &hi, &lo)) {
		high_phase = hi;						/* L2 */
		sc_bridge(hi, lo, duty);
	} else {
		sc_bridge_off();
	}
	irq_unlock(key);
}

static void stop(void)
{
	running = false;
	sc_bridge_off();
}

static void trip(void)								/* L2 */
{										/* L2 */
	tripped = true;								/* L2 */
	stop();									/* L2 */
}										/* L2 */

static void on_hall(uint8_t code, uint32_t t_us)
{
	edge_period = t_us - last_edge;
	last_edge = t_us;
	if (running && (code == 0 || code == 7)) {				/* L2 */
		trip();								/* L2 */
		return;								/* L2 */
	}									/* L2 */
	drive(code);
}

static void start(int new_dir)
{
	dir = new_dir;
	pi.integ = 0;
	duty = 0;
	tripped = false;							/* L2 */
	duty = START_DUTY;							/* L2 */
	ceil_duty = START_DUTY;							/* L2 */
	floor_duty = 0;								/* L2 */
	last_edge = sc_time_us();
	edge_period = 1000000;
	running = true;
	drive(sc_hall());
}

static void take_command(void)
{
	struct sc_cmd c;
	int d;

	sc_command(&c);
	if (c.number == seen) {
		return;
	}
	seen = c.number;
	if (c.rpm == 0) {
		target = 0;
		stop();
		return;
	}
	d = c.rpm > 0 ? 1 : -1;
	target = c.rpm * d;
	if (!running || d != dir) {
		start(d);
	}
}

static int32_t speed_now(void)
{
	unsigned int key = irq_lock();
	uint32_t since = sc_time_us() - last_edge;
	uint32_t period = edge_period;

	irq_unlock(key);
	return sc_rpm(period, since);
}

static void limit_current(void)							/* L2 */
{										/* L2 */
	int32_t ma[3];								/* L2 */
										/* L2 */
	sc_currents(ma);							/* L2 */
	ceil_duty = sc_limit_step(ceil_duty, ma[high_phase], LIMIT_MA);		/* L2 */
	floor_duty = sc_limit_step(floor_duty, ma[high_phase], -LIMIT_MA);	/* L2 */
	duty = CLAMP(want, floor_duty, MAX(ceil_duty, floor_duty));		/* L2 */
	ceil_duty = MIN(ceil_duty, duty + 70);					/* L2 */
}										/* L2 */

static bool limit_holds(int32_t err)						/* L2 */
{										/* L2 */
	int out = err * 24 / 100 + pi.integ / 420;				/* L2 */
										/* L2 */
	return (err > 0 && out > ceil_duty) || (err < 0 && out < floor_duty);	/* L2 */
}										/* L2 */

static K_TIMER_DEFINE(tick, NULL, NULL);

int sc_app(void)
{
	sc_on_hall(on_hall);
	k_timer_start(&tick, K_USEC(TICK_US), K_USEC(TICK_US));
	while (true) {
		int32_t rpm;
		int out;
		bool hold;

		k_timer_status_sync(&tick);
		take_command();
		if (!running) {
			continue;
		}
		if (sc_stalled(sc_time_us(), last_edge, STALL_US)) {		/* L2 */
			trip();							/* L2 */
			continue;						/* L2 */
		}								/* L2 */
		rpm = speed_now();
		out = (target - rpm) * 24 / 100 + pi.integ / 420;
		hold = (out >= SC_DUTY_MAX && target > rpm) || (out <= 0 && target < rpm);
		hold = hold || limit_holds(target - rpm);			/* L2 */
		duty = sc_pi_step(&pi, target, rpm, hold);
		want = duty;							/* L2 */
		limit_current();						/* L2 */
		drive(sc_hall());
	}
}
