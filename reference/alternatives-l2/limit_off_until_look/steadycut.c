/* SteadyCut level 2 reference: level 1's turn, with a current limit of both signs, a stall
 * trip from edges that stop, an invalid Hall code trip, and a restart on the next command.
 * The bridge is driven only through sc.h.
 */
#include <zephyr/kernel.h>

#include "sc.h"
#include "sc_pure.h"

#define PERIOD_US 1000		/* the speed law's and the current look's period */
#define PERIOD_START 1000000u	/* the period reported before the second edge */
#define STALL_US 60000		/* edges stop for this long: a stall */
#define ISET_MA 2800		/* the limiter's own target, under the rated 4 A */
#define START_DUTY 80		/* the first duty at a start */
#define CEIL_STEP 70		/* the ceiling may rise this far above the duty */

static volatile bool running;
static volatile bool tripped;
static volatile int direction = 1;
static volatile int duty;
static volatile int high_phase;
static volatile int limit_ceil;
static volatile int floor_duty;
static volatile int chopped;
static volatile int cut;	/* off since the last look saw too much current */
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

static void trip(void)
{
	tripped = true;
	running = false;
	duty = 0;
	want = 0;
	sc_bridge_off();
}

static void on_hall(uint8_t code, uint32_t t_us)
{
	edge_period = t_us - last_edge;
	last_edge = t_us;
	hall_code = code;
	if (code == 0 || code == 7) {
		if (running) {
			trip();
		}
		return;
	}
	if (!cut) {
		drive(code);
	}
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
	int out = err * 24 / 100 + pi.integ / 420;
	bool held = (out >= 1000 && err > 0) || (out <= 0 && err < 0)
		    || (chopped && err > 0);

	want = sc_pi_step(&pi, target, rpm, held);
	chopped = 0;
}

static void look(void)
{
	int32_t ma[3];

	if (!running) {
		return;
	}
	sc_currents(ma);
	int over = ma[0] > 3500 || ma[1] > 3500 || ma[2] > 3500
		   || ma[0] < -3500 || ma[1] < -3500 || ma[2] < -3500;

	duty = want;
	cut = over;
	if (over) {
		chopped = 1;
		unsigned int key = irq_lock();
		sc_bridge_off();
		irq_unlock(key);
		return;
	}
	unsigned int key = irq_lock();
	drive(hall_code);
	irq_unlock(key);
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
		tripped = false;
		pi.integ = 0;
		limit_ceil = START_DUTY;
		cut = 0;
		chopped = 0;
		floor_duty = 0;
		last_edge = now;
		edge_period = PERIOD_START;
		duty = START_DUTY;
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
	if (running && sc_stalled(now, last_edge, STALL_US)) {
		trip();
	}
	if (running) {
		speed_law(now);
	}
}

static void on_look(struct k_timer *timer)
{
	(void)timer;
	look();
}

static K_TIMER_DEFINE(tick_timer, NULL, NULL);
static K_TIMER_DEFINE(look_timer, on_look, NULL);

int sc_app(void)
{
	hall_code = sc_hall();
	sc_on_hall(on_hall);
	k_timer_start(&tick_timer, K_USEC(PERIOD_US), K_USEC(PERIOD_US));
	k_timer_start(&look_timer, K_USEC(200), K_USEC(200));
	for (;;) {
		k_timer_status_sync(&tick_timer);
		tick(sc_time_us());
	}
	return 0;
}
