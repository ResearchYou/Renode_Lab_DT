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

/* F7 (n2 only): an over-voltage sensor fault on module 2 cell 1 reports 4.300 V during
 * 33.4-35.4 s of the hill climb, while the true cell stays normal. The latch/SNAP keep the
 * true value; only the encoded record (what the BMU sees) carries the fault. */
#define F7_MODULE_INDEX 2u
#define F7_MV 4300u
#define F7_START_TICK 3340u
#define F7_END_TICK 3540u
static bool f7_was_active;
static void f7_apply_record(struct chain_record *r)
{
	bool active = node_index == F7_MODULE_INDEX && lat.tick >= F7_START_TICK &&
		      lat.tick <= F7_END_TICK;

	if (active) {
		r->mv[0] = F7_MV;
	}
	if (active != f7_was_active) {
		char text[48];

		f7_was_active = active;
		snprintk(text, sizeof(text), "FAULT F7 %s t=%u", active ? "start" : "end", now_us());
		log_line(text);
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
	f7_apply_record(&r);
	k_mutex_unlock(&display_mutex);
	return chain_rec_encode(&r, with_shunt, out);
}

/* F5: cell 1 of the corrupted n4 record reads 2500 mV, below the UV limit. */
#define F5_BAD_CELL_MV 2500u

/* F5 (n4 only): the record built for the READ_ALL answered after 10.0 s carries cell 1 at
 * 2500 mV (and the frame's CRC is flipped on the wire); every later READ_ALL record is good. */
void f5_corrupt_record(uint8_t *record, size_t len)
{
	if (len >= CHAIN_RECORD_LEN) {
		record[2] = (uint8_t)(F5_BAD_CELL_MV >> 8);
		record[3] = (uint8_t)F5_BAD_CELL_MV;
	}
}

#define F5_AFTER_US 10000000u
static bool f5_done;
static bool f5_crc_pending;

bool f5_corrupt_now(uint32_t rx_us)
{
	char text[48];

	if (node_index != 4u || f5_done || rx_us <= F5_AFTER_US) {
		return false;
	}
	f5_done = true;
	f5_crc_pending = true;
	snprintk(text, sizeof(text), "FAULT F5 t=%u", rx_us);
	log_line(text);
	return true;
}

/* Flip CRC bits of a built frame so its check fails but its length is intact (F5 once). */
void f5_corrupt_crc(uint8_t *frame, size_t len)
{
	if (f5_crc_pending && len >= CHAIN_OVERHEAD) {
		f5_crc_pending = false;
		frame[len - 1u] ^= 0x5Au;
	}
}