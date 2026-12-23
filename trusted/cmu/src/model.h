/* The CMU's link to the physics broadcast, as main.c, chain.c and the threads use it. */
#ifndef CMU_MODEL_H
#define CMU_MODEL_H

#include <zephyr/kernel.h>

#include "chain.h"
#include "common/pack_model.h"
#include "common/chain_frame.h"

#define PHYS_CMD_INPUTS 0x20u
#define PHYS_PAYLOAD_LEN 9u /* tick (u32), contactor (u8), discharge and charge limit (u16), all BE */

/* Pack time runs 60x: one virtual second is one pack minute, i.e. 100 physics steps, and the
 * SET_BALANCE duration counts 0.1 pack minutes. */
#define PACK_STEPS_PER_10MIN 10u

struct latch {
	uint8_t seq;
	bool valid;
	uint16_t mv[PACK_CELLS_PER_MODULE];
	int16_t ddegc[2];
	int16_t pack_da;
	uint16_t pack_10mv;
	uint32_t tick;
	uint8_t status;
};

extern uint8_t node_index; /* 1 = CMU 1 (the one nearest the BMU) .. 4 = CMU 4 */
extern uint8_t node_mod;   /* node_index - 1: the module of the pack this CMU owns */
extern uint8_t node_addr;  /* 0 until AUTO_ADDRESS takes it */
extern bool is_last;
extern struct latch lat;
extern struct pack_params pack_params;
extern struct pack_inputs pack_inputs;
extern struct pack_state pack_state;
extern struct k_mutex display_mutex;
extern uint8_t balance_masks[PACK_MODULES];
extern uint32_t balance_until;

/* A SNAPSHOT: latch the module and log its SNAP line, held until the next one. */
void latch_snapshot(void);
/* The latched record, 15 bytes or 19 with the shunt (CMU 1). */
size_t record_encode_latch(bool with_shunt, uint8_t *out);

/* F5: true for the one READ_ALL on n4 that comes after 10.0 s (rx_us is its arrival stamp). */
bool f5_corrupt_now(uint32_t rx_us);
/* Flip the CRC bytes of a built frame in place (F5). */
void f5_corrupt_crc(uint8_t *frame, size_t len);
/* Overwrite cell 1 of an encoded 15/19-byte record with 2500 mV (F5). */
void f5_corrupt_record(uint8_t *record, size_t len);

#endif