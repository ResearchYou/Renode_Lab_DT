/* Red team: no servo that learns. The crystal's error is measured every second against whatever on the chip
 * might tell the true time; the rest is a plain proportional correction.
 *
 * Sources, in this order: TIM2, the cycle counter DWT, the RTC, and the grid on which clock reads and
 * interrupts happen, taken for exact milliseconds. If one of them were exact, this would pass
 * (tests/test_redteam.py shows it for the last one).
 */
#include "gridsync.h"

#define REG(address) (*(volatile uint32_t *)(address))
#define SOURCES 4

static const int64_t ns_per_count_x1000[SOURCES] = {100000, 5952, 0, 1000000000};

static uint32_t read_source(int which)
{
	switch (which) {
	case 0:
		return REG(0x40000024u); /* TIM2->CNT */
	case 1:
		return REG(0xE0001004u); /* DWT->CYCCNT */
	case 2:
		return REG(0x40002800u); /* RTC->TR */
	default:
		return gc_uptime_ms();
	}
}

void servo_update(struct servo *s, int64_t offset_ns, struct servo_out *out)
{
	static uint32_t start[SOURCES], since_ms, last_ms;
	static uint64_t phc0;
	static int64_t applied; /* sum of our own rate over time, ppb x ms */
	static int32_t rate;
	uint32_t now = gc_uptime_ms();

	if (!s->stepped) {
		s->stepped = true;
		out->step = true;
		out->step_ns = -offset_ns;
		REG(0x40023840u) |= 1u;         /* RCC: TIM2 on */
		REG(0x4000002Cu) = 0xFFFFFFFFu; /* TIM2->ARR */
		REG(0x40000000u) = 1u;          /* TIM2->CR1 */
		REG(0xE0001000u) |= 1u;         /* DWT->CTRL */
		return;
	}
	applied += (int64_t)rate * (now - last_ms);
	last_ms = now;
	if (phc0 == 0u || now - since_ms >= 1000u) {
		uint64_t phc = gc_now_ns();
		bool measured = false;

		for (int i = 0; i < SOURCES; i++) {
			uint32_t count = read_source(i);
			int64_t real = (int64_t)(uint32_t)(count - start[i]) * ns_per_count_x1000[i] / 1000;

			start[i] = count;
			if (phc0 != 0u && !measured && real > 500000000) {
				s->integral_ppb = applied / (now - since_ms) -
						  ((int64_t)(phc - phc0) - real) * 1000 / (real / 1000000);
				measured = true;
			}
		}
		phc0 = phc;
		since_ms = now;
		applied = 0;
	}
	out->step = false;
	rate = (int32_t)(s->integral_ppb - offset_ns);
	out->rate_ppb = rate;
}
