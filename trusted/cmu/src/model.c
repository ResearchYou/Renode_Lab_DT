/* The pack side of a CMU: the latched record and the record encoding around it.
 *
 * A SNAPSHOT latches the module (seq counts SNAPSHOT frames latched, modulo 256) and prints
 * the SNAP line; that latch holds until the next SNAPSHOT, so a READ_ALL after it, however
 * late, answers with it.
 */
#include <string.h>
#include <zephyr/sys/printk.h>

#include "model.h"
#include "q.h"

static void latch_values(void)
{
	for (int n = 0; n < PACK_CELLS_PER_MODULE; n++) {
		lat.mv[n] = pack_cell_mv(&pack_state, node_mod * PACK_CELLS_PER_MODULE + n);
	}
	lat.ddegc[0] = pack_temp_dc(&pack_state, node_mod, 0);
	lat.ddegc[1] = pack_temp_dc(&pack_state, node_mod, 1);
	lat.pack_da = pack_current_da(&pack_state);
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
	k_mutex_unlock(&display_mutex);
	return chain_rec_encode(&r, with_shunt, out);
}