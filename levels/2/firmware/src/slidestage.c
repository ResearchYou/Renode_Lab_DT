/* SlideStage level 1: one axis. TIM2 runs on and its interrupt makes one step each time it
 * wraps, then writes the time to the next one. */
#include <soc.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "ss.h"
#include "ss_pure.h"

#define TICK_PRESCALER 83 /* 84 MHz / 84: one count a microsecond */

static int32_t pos;       /* steps from home, counted where the pulse is made */
static int dir;           /* +1 or -1, 0 before the first move */
static uint32_t last_us;  /* time of the last step */
static struct ss_shape shape;
static uint32_t done, count; /* steps made and steps to make */

/* TODO(level 2): the second axis, moving together with the first on a straight line */
static void answer(enum ss_status st)
{
	ss_bench_answer(st, ss_steps_to_um(pos), 0);
}

static void step(void)
{
	ss_pin_step(0, 1);
	ss_pin_step(0, 0);
	pos += dir;
	last_us = ss_now_us();
}

/* TODO(level 2): STOP from the bench: ramp down, then answer */
/* TODO(level 2): the reference mark on x: a slipped belt is a fault */
/* The counter has just wrapped to 0, so a late interrupt delays one step but not the ones after
 * it. The new reload value is written long before the counter gets there. */
static void timer_isr(const void *arg)
{
	ARG_UNUSED(arg);
	TIM2->SR = ~TIM_SR_UIF;
	step();
	if (++done < count) {
		TIM2->ARR = ss_interval_us(done, &shape, SS_V_START, SS_ACCEL) - 1;
		return;
	}
	TIM2->CR1 &= ~TIM_CR1_CEN;
	ss_pin_enable(0, 0);
	answer(SS_DONE);
}

void ss_start(void)
{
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

void ss_move(int32_t x_um, int32_t y_um)
{
	int32_t delta, rest_us;
	int d;

	ARG_UNUSED(y_um);
	if (x_um > SS_SOFT_UM || x_um < -SS_SOFT_UM) {
		answer(SS_REFUSED);
		return;
	}
	delta = ss_um_to_steps(x_um) - pos;
	if (delta == 0) {
		answer(SS_DONE);
		return;
	}
	d = delta > 0 ? 1 : -1;
	/* turning round: what is left of the pause since the last step */
	rest_us = (int32_t)(last_us + SS_PAUSE_US - ss_now_us());
	if (dir != 0 && d != dir && rest_us > 0) {
		k_usleep(rest_us);
	}
	dir = d;
	ss_pin_dir(0, dir > 0);
	ss_pin_enable(0, 1);

	count = delta * dir;
	done = 0;
	ss_move_shape(count, SS_V_START, SS_V_MAX, SS_ACCEL, &shape);
	/* the first step comes one interval after ENABLE: the rotor starts from rest */
	TIM2->CNT = 0;
	TIM2->ARR = ss_interval_us(0, &shape, SS_V_START, SS_ACCEL) - 1;
	TIM2->CR1 |= TIM_CR1_CEN;
}

/* TODO(level 2): home both axes on their switches */
void ss_home(void)
{
}
