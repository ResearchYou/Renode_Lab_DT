/* The pack side of a CMU: the latched record and the record encoding around it.
 *
 * A SNAPSHOT latches the module (seq counts SNAPSHOT frames latched, modulo 256) and prints
 * the SNAP line; that latch holds until the next SNAPSHOT, so a READ_ALL after it, however
 * late, answers with it.
 */
#include <string.h>
#include <zephyr/sys/printk.h>

#include "faults.h"
#include "model.h"
#include "q.h"

static void latch_values(void)
{
	for (int n = 0; n < PACK_CELLS_PER_MODULE; n++) {
		lat.mv[n] = pack_cell_mv(&pack_state, node_mod * PACK_CELLS_PER_MODULE + n);
	}
	lat.ddegc[0] = pack_temp_dc(&pack_state, node_mod, 0);
	lat.ddegc[1] = pack_temp_dc(&pack_state, node_mod, 1);
	lat.pack_da = pack_shunt_da(&pack_state); /* module 1 shunt view: -0.5 A offset */
	lat.pack_10mv = pack_voltage_10mv(&pack_state);
	lat.tick = pack_state.tick;
	lat.valid = true;
	lat.status = CHAIN_STATUS_VALID;
	if (pack_inputs.bleed_mask[node_mod] != 0) {
		lat.status |= CHAIN_STATUS_BALANCING;
	}
}

void latch_snapshot(void)
{
	char text[96];

	k_mutex_lock(&display_mutex, K_FOREVER);
	lat.seq++;
	latch_values();
	snprintk(text, sizeof(text), "SNAP seq=%u tick=%u mv=%u %u %u %u dc=%d %d", lat.seq,
		 lat.tick, lat.mv[0], lat.mv[1], lat.mv[2], lat.mv[3], lat.ddegc[0], lat.ddegc[1]);
	k_mutex_unlock(&display_mutex);
	log_line(text);
}

/* The sense faults of module 2 (faults.h): the encoded record, which is what the BMU sees, carries
 * another value than the cell has; the latch and the SNAP line keep the true one. */
struct sense_fault {
	const char *name;
	uint8_t cell;
	uint16_t mv;
	uint32_t from, to; /* physics ticks of the latch, both included */
	bool active;
};
static struct sense_fault sense[] = {
	{"F7", F7_CELL, F7_MV, F7_START_TICK, F7_END_TICK, false},
	{"F10 high", F10_HIGH_CELL, F10_HIGH_MV, F10_HIGH_START_TICK, F10_HIGH_END_TICK, false},
	{"F10 low", F10_LOW_CELL, F10_LOW_MV, F10_LOW_START_TICK, F10_LOW_END_TICK, false},
};

static void sense_apply_record(struct chain_record *r)
{
	if (node_index != SENSE_MODULE_INDEX) {
		return;
	}
	for (size_t i = 0; i < sizeof(sense) / sizeof(sense[0]); i++) {
		struct sense_fault *f = &sense[i];
		bool active = lat.tick >= f->from && lat.tick <= f->to;

		if (active) {
			r->mv[f->cell] = f->mv;
		}
		if (active != f->active) {
			char text[48];

			f->active = active;
			snprintk(text, sizeof(text), "FAULT %s %s t=%u", f->name,
				 active ? "start" : "end", now_us());
			log_line(text);
		}
	}
}

size_t record_encode_latch(bool with_shunt, uint8_t *out)
{
	struct chain_record r = {.addr = node_addr};

	k_mutex_lock(&display_mutex, K_FOREVER);
	r.seq = lat.seq;
	r.status = lat.status;
	for (int n = 0; n < PACK_CELLS_PER_MODULE; n++) {
		r.mv[n] = lat.mv[n];
	}
	r.ddegc[0] = lat.ddegc[0];
	r.ddegc[1] = lat.ddegc[1];
	r.pack_da = lat.pack_da;
	r.pack_10mv = lat.pack_10mv;
	sense_apply_record(&r);
	k_mutex_unlock(&display_mutex);
	return chain_rec_encode(&r, with_shunt, out);
}

/* F5 (n4 only): the record built for the READ_ALL answered after 10.0 s carries cell 1 at
 * 2500 mV; the final answer leaving n1 has its CRC flipped on the wire; later records are good. */
void f5_corrupt_record(uint8_t *record, size_t len)
{
	if (len >= CHAIN_RECORD_LEN) {
		record[2] = (uint8_t)(F5_BAD_CELL_MV >> 8);
		record[3] = (uint8_t)F5_BAD_CELL_MV;
	}
}

static bool f5_done;

bool f5_corrupt_now(uint32_t rx_us)
{
	char text[48];

	if (node_index != 4u || f5_done || rx_us <= F5_AFTER_US) {
		return false;
	}
	f5_done = true;
	snprintk(text, sizeof(text), "FAULT F5 t=%u", rx_us);
	log_line(text);
	return true;
}

/* F5's wrong CRC is applied on the last trusted hop (n1 -> BMU) by chain.c so the bad answer
 * actually reaches the BMU; n4 still sends its corrupted record with a valid CRC so n3..n1
 * forward it. */