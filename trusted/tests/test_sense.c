/* The CMU's own record encoder (cmu/src/model.c) on the host: prints what module `argv[1]` reports
 * at each physics tick, so test_faults.py can hold it against faults.h.
 *
 *     test_sense <node index>   ->  "<tick> <mv1> <mv2> <mv3> <mv4>" per 10 ticks, true cells 3900 mV
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

#include <zephyr/kernel.h>

struct k_mutex {
	int unused;
};
struct k_msgq {
	int unused;
};
#define k_mutex_lock(m, t) (void)(m)
#define k_mutex_unlock(m) (void)(m)
#define snprintk snprintf

#include "../cmu/src/model.c"

uint8_t node_index, node_mod, node_addr;
bool is_last;
struct latch lat;
struct pack_params pack_params;
struct pack_inputs pack_inputs;
struct pack_state pack_state;
struct k_mutex display_mutex;

void log_line(const char *text)
{
	printf("LOG %s\n", text);
}

uint64_t k_cycle_get_64(void)
{
	return (uint64_t)lat.tick * 10000u;
}

int main(int argc, char **argv)
{
	uint8_t out[CHAIN_RECORD_MAX];
	struct chain_record r;

	node_index = (uint8_t)(argc > 1 ? atoi(argv[1]) : 2);
	node_mod = (uint8_t)(node_index - 1u);
	node_addr = node_index;
	lat.valid = true;
	lat.status = CHAIN_STATUS_VALID;
	for (lat.tick = 0; lat.tick <= 4100u; lat.tick += 10u) {
		for (int n = 0; n < PACK_CELLS_PER_MODULE; n++) {
			lat.mv[n] = 3900;
		}
		record_encode_latch(node_index == 1u, out);
		if (chain_rec_decode(out, sizeof(out), &r) < 0) {
			return 1;
		}
		printf("%u %u %u %u %u\n", lat.tick, r.mv[0], r.mv[1], r.mv[2], r.mv[3]);
		if (lat.mv[0] != 3900 || lat.mv[1] != 3900 || lat.mv[2] != 3900) {
			return 2; /* the latch must keep the true value */
		}
	}
	return 0;
}
