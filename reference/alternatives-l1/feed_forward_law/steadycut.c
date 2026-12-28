/* SteadyCut level 1 reference: take the command, run the speed law once a millisecond, and
 * commutate the bridge in the Hall edge's interrupt. The bridge is driven only through sc.h.
 */
#include <zephyr/kernel.h>

#include "sc.h"
#include "sc_pure.h"

#define PERIOD_US 1000		/* the speed law's period */
#define PERIOD_START 1000000u	/* the period reported before the second edge */

static volatile bool running;
static volatile int direction = 1;
static volatile int duty;
static volatile int high_phase;
static uint8_t hall_code;
static uint32_t last_edge;
static uint32_t edge_period;
static struct sc_pi pi;
static int target;
static int want;
static uint32_t seq;

static void drive(uint8_t code)
{
	int hi, lo;

	if (!running) {
		sc_bridge_off();
		return;
	}
	if (!sc_commutate(code, direction, &hi, &lo)) {
		sc_bridge_off();
		return;
	}
	high_phase = hi;
	sc_bridge(hi, lo, duty);
}

static void on_hall(uint8_t code, uint32_t t_us)
{
	edge_period = t_us - last_edge;
	last_edge = t_us;
	hall_code = code;
	drive(code);
}

static void stop(void)
{
	running = false;
	duty = 0;
	want = 0;
	sc_bridge_off();
}

static void speed_law(uint32_t now)
{
	int rpm = sc_rpm(edge_period, now - last_edge);
	int err = target - rpm;
	/* feed-forward of the back-EMF, plus a PI trim held at the ceiling and floor */
	int out = target * 873 / 10000 + err * 20 / 100 + pi.integ / 500;	int top = 1000;
	int low = 0;
	bool held = (out > top && err > 0) || (out < low && err < 0);

	if (!held) {
		pi.integ += err;
	}
	want = out < 0 ? 0 : out > 1000 ? 1000 : out;
}

static void command(struct sc_cmd *c, uint32_t now)
{
	if (c->number == seq) {
		return;
	}
	seq = c->number;
	if (c->rpm == 0) {
		target = 0;
		stop();
		return;
	}
	int d = c->rpm > 0 ? 1 : -1;

	target = c->rpm * d;
	if (!running || d != direction) {
		direction = d;
		pi.integ = 0;
		last_edge = now;
		edge_period = PERIOD_START;
		duty = 0;
		want = 0;
		running = true;
		unsigned int key = irq_lock();
		drive(hall_code);
		irq_unlock(key);
	}
}

static void tick(uint32_t now)
{
	struct sc_cmd c;

	sc_command(&c);
	command(&c, now);
	if (running) {
		speed_law(now);
		duty = want;
		unsigned int key = irq_lock();
		drive(sc_hall());
		irq_unlock(key);
	}
}

static K_TIMER_DEFINE(tick_timer, NULL, NULL);

int sc_app(void)
{
	hall_code = sc_hall();
	sc_on_hall(on_hall);
	k_timer_start(&tick_timer, K_USEC(PERIOD_US), K_USEC(PERIOD_US));
	for (;;) {
		k_timer_status_sync(&tick_timer);
		tick(sc_time_us());
	}
	return 0;
}
