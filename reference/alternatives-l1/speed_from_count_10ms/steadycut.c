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
static volatile uint32_t edges;
static uint32_t window_edges;
static uint32_t count_rpm;
static uint32_t ticks;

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
	edges++;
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
	(void)now;
	int rpm = (int)count_rpm;
	int err = target - rpm;
	int out = err * 24 / 100 + pi.integ / 420;
	bool held = (out >= 1000 && err > 0) || (out <= 0 && err < 0);

	want = sc_pi_step(&pi, target, rpm, held);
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

	ticks++;
	if (ticks % 10 == 0) {
		count_rpm = (edges - window_edges) * 500u;
		window_edges = edges;
	}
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
