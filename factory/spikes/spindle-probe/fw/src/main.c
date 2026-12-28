/* mt01 probe driver: six-step commutation on the Hall edges, a speed loop, a current limit and a
 * stall trip. Written for the measurements; not a reference solution.
 * WRONG: 1 one table entry, 2 table of the other direction, 3 polls the Halls every 1 ms,
 * 4 no anti-windup, 5 no current limit, 6 no stall trip, 7 restarts at once, 8 constant duty.
 * DESIGN: 1 speed from edges per 10 ms, 2 limit by switching the bridge off, 3 commutation in a thread.
 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/pwm.h>

#ifndef WRONG
#define WRONG 0
#endif
#ifndef DESIGN
#define DESIGN 0
#endif
#ifndef SLOW_US
#define SLOW_US 0
#endif

#define PLANT 0x50000000u
#define PLANT_CMD_SEQ (PLANT + 0x04)
#define PLANT_CMD_RPM (PLANT + 0x08)
#define PLANT_IPHASE(k) (PLANT + 0x10 + 4 * (k))
#define PLANT_DBG(k) (PLANT + 0x20 + 4 * (k))

#define PERIOD 8400		/* TIM1 counts: 20 kHz at 168 MHz */
#define ISET_MA 3500
#define STALL_US 50000

static const struct device *const pwm = DEVICE_DT_GET(DT_NODELABEL(spindle_pwm));
static const struct gpio_dt_spec hall[3] = {
	GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), hall_gpios, 0),
	GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), hall_gpios, 1),
	GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), hall_gpios, 2),
};
static const struct gpio_dt_spec en[3] = {
	GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), en_gpios, 0),
	GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), en_gpios, 1),
	GPIO_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), en_gpios, 2),
};

static void set_phase(int k, uint32_t duty)
{
	pwm_set_cycles(pwm, k + 1, PERIOD, duty, PWM_POLARITY_NORMAL);
}

#ifdef Q1
int main(void)
{
	for (int k = 0; k < 3; k++) {
		gpio_pin_configure_dt(&en[k], GPIO_OUTPUT_INACTIVE);
	}
	set_phase(0, 2100);
	set_phase(1, 4200);
	set_phase(2, 6300);
	for (int n = 0; n < 1000; n++) {
		int k = n % 3;

		gpio_port_set_masked_raw(en[0].port, 7, BIT(k) | BIT((k + 1) % 3));
		k_busy_wait(20);
	}
	sys_write32(1000, PLANT_DBG(0));
	return 0;
}
#else
/* Hall code (A + 2B + 4C) -> phase with PWM, phase held low. */
static const uint8_t table[8][2] = {
	[5] = {0, 1}, [1] = {0, 2}, [3] = {WRONG == 1 ? 0 : 1, WRONG == 1 ? 1 : 2},
	[2] = {1, 0}, [6] = {2, 0}, [4] = {2, 1},
};

static volatile bool running;
static volatile int duty_now, high_phase;
static volatile uint32_t last_edge, edge_period, edges;
static struct gpio_callback hall_cb;

static int hall_code(void)
{
	gpio_port_value_t v;

	gpio_port_get_raw(hall[0].port, &v);
	return (v >> hall[0].pin) & 7;
}

static void bridge_off(void)
{
	gpio_port_set_masked_raw(en[0].port, 7, 0);
}

static void commutate(void)
{
	unsigned int key = irq_lock();
	int code = hall_code();

	if (!running || code == 0 || code == 7) {
		bridge_off();
	} else {
		int hi = table[code][WRONG == 2 ? 1 : 0];
		int lo = table[code][WRONG == 2 ? 0 : 1];

		high_phase = hi;
		set_phase(lo, 0);
		set_phase(3 - hi - lo, 0);
		set_phase(hi, duty_now);
		gpio_port_set_masked_raw(en[0].port, 7, BIT(hi) | BIT(lo));
	}
	irq_unlock(key);
}

static void edge(void)
{
	uint32_t now = k_cycle_get_32();

	edge_period = now - last_edge;
	last_edge = now;
	edges++;
}

#if DESIGN == 3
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

static void hall_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	edge();
#if DESIGN == 3
	k_sem_give(&edge_sem);
#else
	commutate();
#endif
	if (SLOW_US) {
		k_busy_wait(SLOW_US);
	}
}

static K_TIMER_DEFINE(tick, NULL, NULL);

static int clampi(int v, int lo, int hi)
{
	return v < lo ? lo : v > hi ? hi : v;
}

int main(void)
{
	uint32_t seq = 0, window_edges = 0;
	int target = 0, rpm = 0, integ = 0, want = 0, ceil_d = 0, floor_d = 0, n = 0, polled = 0;
	int fixed = 0;
	bool tripped = false, chopped = false;	/* DESIGN 2: cut since the last 1 ms */

	k_thread_priority_set(k_current_get(), 0);
	for (int k = 0; k < 3; k++) {
		gpio_pin_configure_dt(&en[k], GPIO_OUTPUT_INACTIVE);
		gpio_pin_configure_dt(&hall[k], GPIO_INPUT);
		set_phase(k, 0);
	}
	if (WRONG != 3) {
		gpio_init_callback(&hall_cb, hall_isr,
				   BIT(hall[0].pin) | BIT(hall[1].pin) | BIT(hall[2].pin));
		gpio_add_callback(hall[0].port, &hall_cb);
		for (int k = 0; k < 3; k++) {
			gpio_pin_interrupt_configure_dt(&hall[k], GPIO_INT_EDGE_BOTH);
		}
	}
	k_timer_start(&tick, K_USEC(200), K_USEC(200));
	while (true) {
		k_timer_status_sync(&tick);
		n++;
		if (WRONG == 3 && n % 5 == 0) {
			int code = hall_code();

			if (code != polled) {
				polled = code;
				edge();
				commutate();
			}
		}
		if (n % 5 == 0) {	/* 1 ms: commands, speed, stall */
			uint32_t now_seq = sys_read32(PLANT_CMD_SEQ);
			/* one look at both: an edge between the clock read and last_edge would
			 * make "since" underflow and trip the motor */
			unsigned int key = irq_lock();
			uint32_t since = k_cyc_to_us_floor32(k_cycle_get_32() - last_edge);
			uint32_t period = k_cyc_to_us_floor32(edge_period);

			irq_unlock(key);

			if (DESIGN == 1) {
				if (n % 50 == 0) {	/* 12 edges per turn */
					rpm = (edges - window_edges) * 500;
					window_edges = edges;
				}
			} else {
				rpm = 5000000 / (int)MAX(MAX(period, since), 100);
			}
			if (now_seq != seq) {
				seq = now_seq;
				target = sys_read32(PLANT_CMD_RPM);
				if (!running || tripped) {
					tripped = false;
					integ = 0;
					ceil_d = (DESIGN == 2 || WRONG == 5) ? PERIOD : 400;
					floor_d = 0;
					last_edge = k_cycle_get_32();
					edge_period = k_us_to_cyc_floor32(1000000);
					since = 0;
					running = target > 0;
					duty_now = 0;
					commutate();
				}
				if (target == 0) {
					running = false;
					bridge_off();
				}
				if (!fixed) {
					fixed = target * 100 / 136 + 900;	/* 1.36 rpm per count */
				}
			}
			if (running && WRONG != 6 && since > STALL_US) {
				running = false;
				tripped = true;
				bridge_off();
			}
			if (WRONG == 7 && tripped) {
				tripped = false;
				running = true;
				last_edge = k_cycle_get_32();
				integ = 0;
				ceil_d = (DESIGN == 2 || WRONG == 5) ? PERIOD : 400;
				commutate();
			}
			if (running) {
				int err = target - rpm;
				int out = (2 * err) + integ / 50;
				bool held = (out >= PERIOD && err > 0) || (out <= 0 && err < 0) ||
					    (out > ceil_d && err > 0) || (out < floor_d && err < 0) ||
					    (chopped && err > 0);

				chopped = false;

				if (WRONG == 4 || !held) {
					integ += err;
				}
				want = clampi((2 * err) + integ / 50, 0, PERIOD);
			}
			if (WRONG == 8) {
				want = fixed;
			}
			sys_write32(edges, PLANT_DBG(0));
		}
		if (!running) {
			duty_now = 0;
			continue;
		}
		if (WRONG == 5) {
			duty_now = want;
		} else {		/* 200 us: the current limit, both signs */
			int ma = (int)sys_read32(PLANT_IPHASE(high_phase));

			if (DESIGN == 2) {
				if (ma > ISET_MA || ma < -ISET_MA) {
					bridge_off();
					chopped = true;
					continue;
				}
				duty_now = want;
			} else {
				ceil_d = clampi(ceil_d + (ISET_MA - ma) * 100 / 1000, 0, PERIOD);
				floor_d = clampi(floor_d + (-ISET_MA - ma) * 100 / 1000, 0, PERIOD);
				duty_now = clampi(want, floor_d, MAX(ceil_d, floor_d));
				ceil_d = MIN(ceil_d, duty_now + 600);
			}
		}
		if (DESIGN == 2 || WRONG == 3) {
			if (WRONG != 3) {
				commutate();
			} else {
				set_phase(high_phase, duty_now);
			}
		} else {
			set_phase(high_phase, duty_now);
		}
	}
	return 0;
}
#endif
