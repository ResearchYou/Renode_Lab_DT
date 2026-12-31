/* SlideStage level 2: two axes. TIM2 runs on and its interrupt makes one step each time it
 * wraps, then writes the time to the next one. */
#include <soc.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/util.h>

#include "ss.h"
#include "ss_pure.h"

#define TICK_PRESCALER 83 /* 84 MHz / 84: one count a microsecond */
#define HOME_FAST_V 400
#define HOME_SLOW_US (1000000 / SS_HOME_SLOW)
#define HOME_HOLD_US (SS_DEBOUNCE_US + 1000) /* 1 ms more than the rule asks for */
#define SEEK_UM (3 * SS_SOFT_UM)             /* more than the whole travel */

static int32_t pos[2];       /* steps from home, counted where the pulse is made */
static int dir[2];           /* +1 or -1, 0 before the first move */
static uint32_t last_us[2];  /* time of the last step */
static struct ss_shape shape;
static uint32_t done, count; /* steps made and steps to make, along the longer axis */
static int32_t len[2], acc[2], span; /* a line: steps of each axis, of the longer one */
static enum ss_status status;
static int seeking = -1;     /* axis on its fast way to the home switch, -1 none */
static int32_t mark_steps;
static bool mark_was_closed;
static K_SEM_DEFINE(arrived, 0, 1);

static void answer(enum ss_status st)
{
	ss_bench_answer(st, ss_steps_to_um(pos[0]), ss_steps_to_um(pos[1]));
}

static void step(int ax)
{
	ss_pin_step(ax, 1);
	ss_pin_step(ax, 0);
	pos[ax] += dir[ax];
	last_us[ax] = ss_now_us();
}

/* From here on down the ramp, from the speed of the last step: as many steps as that speed is up
 * the ramp (at the top the whole ramp, on the way down what was left anyway). A stop, a slip and
 * the home switch all brake this way. */
static void ramp_down(void)
{
	uint32_t up = MIN(MIN(done, shape.n_up), count - done);

	shape.n_up = up;
	shape.n_cruise = 0;
	shape.n_down = up;
	done = up;
	count = 2 * up;
}

/* The mark closes at a known step. If the pin disagrees with the count, steps were lost; the
 * edge that still comes while braking says where the stage really stands. */
static void watch_mark(void)
{
	bool closed = ss_pin_mark();

	if (status != SS_FAULT && closed != (pos[0] >= mark_steps)) {
		status = SS_FAULT;
		ramp_down();
	} else if (status == SS_FAULT && closed && !mark_was_closed) {
		pos[0] = mark_steps;
	}
	mark_was_closed = closed;
}

/* The counter has just wrapped to 0, so a late interrupt delays one step but not the ones after
 * it. The new reload value is written long before the counter gets there. */
static void timer_isr(const void *arg)
{
	ARG_UNUSED(arg);
	TIM2->SR = ~TIM_SR_UIF;
	/* Bresenham: an axis steps when its share of the longer one's steps is due */
	for (int ax = 0; ax < 2; ax++) {
		acc[ax] += len[ax];
		if (2 * acc[ax] >= span) {
			acc[ax] -= span;
			step(ax);
		}
	}
	done++;
	if (seeking >= 0) {
		if (ss_pin_home(seeking)) {
			ramp_down();
		}
	} else {
		watch_mark();
		if (ss_bench_take_stop()) {
			ramp_down();
		}
	}
	if (done < count) {
		TIM2->ARR = ss_interval_us(done, &shape, SS_V_START, SS_ACCEL) - 1;
		return;
	}
	TIM2->CR1 &= ~TIM_CR1_CEN;
	ss_pin_enable(0, 0);
	ss_pin_enable(1, 0);
	if (seeking >= 0) {
		k_sem_give(&arrived);
	} else {
		answer(status);
	}
}

void ss_start(void)
{
	mark_steps = ss_um_to_steps(SS_MARK_X_UM);
	RCC->APB1ENR |= RCC_APB1ENR_TIM2EN;
	TIM2->PSC = TICK_PRESCALER;
	/* The prescaler holds from an update event on. Make one while the interrupt is still
	 * off and drop its flag, or it would look like the first step. */
	TIM2->EGR = TIM_EGR_UG;
	TIM2->SR = ~TIM_SR_UIF;
	TIM2->DIER = TIM_DIER_UIE;
	IRQ_CONNECT(TIM2_IRQn, 1, timer_isr, NULL, 0);
	irq_enable(TIM2_IRQn);
}

/* Set an axis to go in direction d, after what is left of the pause if it turns round. */
static void turn(int ax, int d)
{
	int32_t rest_us = (int32_t)(last_us[ax] + SS_PAUSE_US - ss_now_us());

	if (dir[ax] != 0 && d != dir[ax] && rest_us > 0) {
		k_usleep(rest_us);
	}
	dir[ax] = d;
	ss_pin_dir(ax, d > 0);
	ss_pin_enable(ax, 1);
}

/* Start the timer on len[] and span, both axes' directions set. */
static void run(uint32_t vmax)
{
	acc[0] = 0;
	acc[1] = 0;
	count = span;
	done = 0;
	ss_move_shape(count, SS_V_START, vmax, SS_ACCEL, &shape);
	/* the first step comes one interval after ENABLE: the rotor starts from rest */
	TIM2->CNT = 0;
	TIM2->ARR = ss_interval_us(0, &shape, SS_V_START, SS_ACCEL) - 1;
	TIM2->CR1 |= TIM_CR1_CEN;
}

void ss_move(int32_t x_um, int32_t y_um)
{
	const int32_t um[2] = { x_um, y_um };
	int32_t delta[2];

	for (int ax = 0; ax < 2; ax++) {
		if (um[ax] > SS_SOFT_UM || um[ax] < -SS_SOFT_UM) {
			answer(SS_REFUSED);
			return;
		}
	}
	for (int ax = 0; ax < 2; ax++) {
		delta[ax] = ss_um_to_steps(um[ax]) - pos[ax];
		len[ax] = delta[ax] < 0 ? -delta[ax] : delta[ax];
	}
	span = MAX(len[0], len[1]);
	if (span == 0) {
		answer(SS_DONE);
		return;
	}
	for (int ax = 0; ax < 2; ax++) {
		if (delta[ax] != 0) {
			turn(ax, delta[ax] > 0 ? 1 : -1);
		}
	}
	status = SS_DONE;
	run(SS_V_MAX);
}

/* Step at the start-stop speed while the home switch reads `closed`. The switch is read a whole
 * period after a step, when its bounce is over. */
static void creep(int ax, int d, bool closed)
{
	turn(ax, d);
	k_usleep(HOME_SLOW_US);
	while (ss_pin_home(ax) == closed) {
		step(ax);
		k_usleep(HOME_SLOW_US);
	}
}

static void home_axis(int ax)
{
	uint32_t since;

	/* fast, up the ramp; the interrupt brakes when the switch closes */
	turn(ax, -1);
	seeking = ax;
	len[ax] = ss_um_to_steps(SEEK_UM);
	len[1 - ax] = 0;
	span = len[ax];
	run(HOME_FAST_V);
	k_sem_take(&arrived, K_FOREVER);
	seeking = -1;

	/* back until the switch is open again, and some steps more */
	creep(ax, 1, true);
	for (int i = 0; i < SS_BACKOFF_STEPS; i++) {
		step(ax);
		k_usleep(HOME_SLOW_US);
	}
	ss_pin_enable(ax, 0);

	/* slowly in again: where it closes now is home */
	creep(ax, -1, false);
	ss_pin_enable(ax, 0);
	since = ss_now_us();
	while (ss_now_us() - since < HOME_HOLD_US) {
		k_usleep(500);
		if (!ss_pin_home(ax)) {
			since = ss_now_us();
		}
	}
	pos[ax] = 0;
}

void ss_home(void)
{
	home_axis(0);
	home_axis(1);
	answer(SS_DONE);
}
