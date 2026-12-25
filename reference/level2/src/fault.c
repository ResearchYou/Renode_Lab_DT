/* Faults of the other units. A payload latch-up (3 consecutive reports above 4.0 W; the inrush is
 * two reports of 4.5 W) keeps the payload off for 2 s. An ADCS that has sent no rate report for
 * 500 ms is switched off for 1 s. */
#include "obc_modules.h"

#define LATCH_W10 40u       /* 4.0 W itself is normal */
#define LATCH_REPORTS 3u
#define LATCH_OFF_MS 2000u
#define SILENCE_MS 500u
#define ADCS_OFF_MS 1000u   /* R15: 0.5 to 1.5 s */
#define ADCS_BIT 1u

struct state {
	uint32_t high;                        /* consecutive reports above 4.0 W */
	uint32_t payload_off, payload_since;  /* payload held off, since when */
	uint32_t adcs_off, adcs_since;        /* ADCS held off, since when */
	uint32_t heard, last_rate_ms;         /* a rate report has arrived, and when */
};

_Static_assert(sizeof(struct state) <= sizeof(struct fault), "struct fault is too small");

struct fault_out fault_step(struct fault *f, const struct obc_inputs *in, uint32_t now_ms)
{
	struct state *s = (struct state *)f->spare;

	if (in->eps_new) {
		s->high = in->payload_w10 > LATCH_W10 ? s->high + 1u : 0u;
		if (s->high >= LATCH_REPORTS) {
			s->payload_off = 1u;
			s->payload_since = now_ms;
		}
	}
	if (s->payload_off && now_ms - s->payload_since >= LATCH_OFF_MS) {
		s->payload_off = 0u;
	}
	if (in->rate_new) {
		s->heard = 1u;
		s->last_rate_ms = now_ms;
	}
	if (s->adcs_off) {
		if (now_ms - s->adcs_since >= ADCS_OFF_MS) {
			s->adcs_off = 0u;
			s->last_rate_ms = now_ms; /* give the unit time to report again */
		}
	} else if (s->heard && (in->switches & ADCS_BIT) != 0u &&
		   now_ms - s->last_rate_ms >= SILENCE_MS) {
		s->adcs_off = 1u;
		s->adcs_since = now_ms;
	}
	return (struct fault_out){.payload_off = s->payload_off != 0u, .adcs_off = s->adcs_off != 0u};
}
