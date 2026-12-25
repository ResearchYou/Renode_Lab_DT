/* What the seed of a run decides (stimulus.py draws it, gen_resc.py writes it).
 *
 * The harness writes these words beside the role word of n1..n5, never of n0. Integers only, so the
 * nodes and the validator's replay divide the same numbers. Without the words a node uses the fixed
 * stimulus: seed 0, the values of faults.h and pack_model.h. */
#ifndef STIMULUS_H
#define STIMULUS_H

#include <stdbool.h>
#include <stdint.h>

#include "pack_model.h"

#define STIMULUS_ADDRESS 0x080FC004UL
#define STIMULUS_MAGIC 0x56435354u /* "VCST" */

struct stimulus {
	uint32_t magic;
	uint32_t seed;
	uint32_t cap_mah[PACK_CELLS];
	uint32_t soc0_e4[PACK_CELLS]; /* start charge, 1/10000 */
	uint32_t f4_start_us, f4_end_us, f5_after_us, f8_after_us, f9_after_us;
	uint32_t f7_tick, f10_tick; /* physics ticks: SENSE_FAULTS counts from them */
	uint32_t plateau_tick;      /* pack_params.plateau_tick */
	uint32_t sum;               /* FNV-1a over the words before it */
};
#define STIMULUS_WORDS (sizeof(struct stimulus) / sizeof(uint32_t))

extern struct stimulus stimulus;

/* Take the words, or keep the fixed stimulus when the magic is missing or the sum is wrong. */
bool stimulus_load(const uint32_t *words);
uint32_t stimulus_sum(const struct stimulus *s);
void stimulus_pack_params(struct pack_params *p);

#endif
