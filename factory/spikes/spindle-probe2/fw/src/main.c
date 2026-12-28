/* mt02 probe firmware on the I/O layer. Switches:
 * LOOK_US  current looked at every LOOK_US (0: never)
 * SPEED_US speed law period
 * LIM      0 none, 1 duty ceiling and floor, 2 off until the next look, 3 over-current line
 * LAW      0 PI, 1 bang-bang with hysteresis
 * THREAD   commutation in a thread the Hall callback wakes
 * IDLE     bridge off, only sleeps.  SPIN: never sleeps.
 */
#include <zephyr/kernel.h>
#include "sc.h"

#ifndef LOOK_US
#define LOOK_US 200
#endif
#ifndef SPEED_US
#define SPEED_US 1000
#endif
#ifndef LIM
#define LIM 1
#endif
#ifndef LAW
#define LAW 0
#endif
#ifndef ISET_MA
#define ISET_MA 3000
#endif

#define STALL_US 60000
#define TOP(c) ((LIM == 1 || LIM == 3) ? (c) : SC_DUTY_MAX)
#define START_DUTY 80	/* ceiling and floor start here */
#define BASE_US (LOOK_US ? MIN(LOOK_US, SPEED_US) : SPEED_US)

/* Hall code -> phase with PWM, phase held low; forward. Reverse swaps them. */
static const int8_t table[8][2] = {
	{-1, -1}, {0, 2}, {1, 0}, {1, 2}, {2, 1}, {0, 1}, {2, 0}, {-1, -1},
};

static volatile bool running;
static volatile int duty_now, dir = 1, high_phase;
static volatile uint32_t last_edge, edge_period, edges;
static volatile bool cut, chopped, fault;
static volatile int limit_ceil;

static void commutate(void)
{
	unsigned int key = irq_lock();
	uint8_t code = sc_hall();

	if (!running || table[code][0] < 0 || cut) {
		sc_bridge_off();
	} else {
		int hi = table[code][dir > 0 ? 0 : 1];
		int lo = table[code][dir > 0 ? 1 : 0];

		high_phase = hi;
		sc_bridge(hi, lo, duty_now);
	}
	irq_unlock(key);
}

static void stop(void)
{
	running = false;
	sc_bridge_off();
}

#ifdef THREAD
static K_SEM_DEFINE(edge_sem, 0, 1);

static void comm_thread(void *a, void *b, void *c)
{
	while (true) {
		k_sem_take(&edge_sem, K_FOREVER);
		commutate();
	}
}
K_THREAD_DEFINE(comm_tid, 1024, comm_thread, NULL, NULL, NULL, -2, 0, 0);
#endif

static void on_hall(uint8_t code, uint32_t t_us)
{
	edge_period = t_us - last_edge;
	last_edge = t_us;
	edges++;
	if (code == 0 || code == 7) {
		fault = true;
		stop();
		return;
	}
#ifdef THREAD
	k_sem_give(&edge_sem);
#else
	commutate();
#endif
}

static void on_oc(void)
{
	if (LIM == 3 && running) {
		cut = true;
		chopped = true;
		limit_ceil = duty_now * 7 / 8;
		sc_bridge_off();
	}
}

static K_TIMER_DEFINE(tick, NULL, NULL);

int main(void)
{
	uint32_t seq = 0;
	int target = 0, rpm = 0, integ = 0, want = 0, floor_d = 0;
	uint32_t n = 0;

	k_thread_priority_set(k_current_get(), 0);
	sc_init();
#ifdef IDLE
	k_sleep(K_FOREVER);
#endif
#ifdef SPIN
	while (true) {
		struct sc_cmd c;

		sc_command(&c);
		k_yield();
	}
#endif
	sc_on_hall(on_hall);
	sc_on_overcurrent(on_oc);
	k_timer_start(&tick, K_USEC(BASE_US), K_USEC(BASE_US));
	while (true) {
		k_timer_status_sync(&tick);
		n++;
		if (n % (SPEED_US / BASE_US) == 0) {
			struct sc_cmd c;
			unsigned int key = irq_lock();
			uint32_t since = sc_time_us() - last_edge;
			uint32_t period = edge_period;

			irq_unlock(key);
			rpm = 5000000 / (int)MAX(MAX(period, since), 100);
			sc_command(&c);
			if (c.number != seq) {
				seq = c.number;
				if (c.rpm == 0) {
					target = 0;
					stop();
				} else {
					int d = c.rpm > 0 ? 1 : -1;

					target = c.rpm * d;
					if (!running || d != dir) {
						dir = d;
						fault = false;
						cut = false;
						integ = 0;
						limit_ceil = (LIM == 1 || LIM == 3) ? START_DUTY : SC_DUTY_MAX;
						floor_d = 0;
						last_edge = sc_time_us();
						edge_period = 1000000;
						since = 0;
						rpm = 0;
						duty_now = (LIM == 1) ? START_DUTY : 0;
						running = true;
						commutate();
					}
				}
			}
			if (running && since > STALL_US) {
				fault = true;
				stop();
			}
			if (running) {
				int err = target - rpm;

				if (LAW == 1) {
					if (err > 100) {
						want = 950;
					} else if (err < -100) {
						want = 0;
					}
				} else {
					/* PI in permille: Kp 0.24 /rpm, Ki 2.4 /rpm/s */
					int out = err * 24 / 100 + integ / 420;
					bool held = (out >= SC_DUTY_MAX && err > 0) || (out <= 0 && err < 0) ||
						    ((LIM == 1 || LIM == 3) && out > limit_ceil && err > 0) ||
						    (LIM == 1 && out < floor_d && err < 0) ||
						    (chopped && err > 0);

					if (!held) {
						integ += err * (SPEED_US / 1000);
					}
					want = CLAMP(err * 24 / 100 + integ / 420, 0, SC_DUTY_MAX);
				}
				chopped = false;
				if (LIM == 3) {
					limit_ceil = MIN(SC_DUTY_MAX, limit_ceil + 15);
					if (cut && !sc_overcurrent()) {
						cut = false;
					}
					duty_now = MIN(want, limit_ceil);
					commutate();
				} else if (LIM != 1) {
					duty_now = want;
					commutate();
				}
			}
		}
		if (!running || LOOK_US == 0 || n % (LOOK_US / BASE_US) != 0) {
			continue;
		}
		int32_t ma[3];

		sc_currents(ma);
		if (LIM == 1) {	/* ceiling and floor of the duty from the driven phase */
			int i = ma[high_phase];

			int c = CLAMP(limit_ceil + (ISET_MA - i) * LOOK_US / 40000, 0, SC_DUTY_MAX);

			floor_d = CLAMP(floor_d + (-ISET_MA - i) * LOOK_US / 40000, 0, SC_DUTY_MAX);
			duty_now = CLAMP(want, floor_d, MAX(c, floor_d));
			limit_ceil = MIN(c, duty_now + 70);
			commutate();
		} else if (LIM == 2) {
			bool over = false;

			for (int k = 0; k < 3; k++) {
				over |= ma[k] > ISET_MA || ma[k] < -ISET_MA;
			}
			cut = over;
			chopped |= over;
			duty_now = want;
			commutate();
		} else if (LIM == 0) {
			commutate();
		}
	}
	return 0;
}
