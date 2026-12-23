#include "gw_doors.h"

#include "vg_codec.h"

void gw_doors_init(gw_doors_t *state)
{
    if (!state) {
        return;
    }
    state->doors = 0u;
    state->counter = 0u;
}

bool gw_doors_set(gw_doors_t *state, uint8_t doors)
{
    if (!state) {
        return false;
    }
    doors &= 0x0Fu;
    if (doors == state->doors) {
        return false;
    }
    state->doors = doors;
    return true;
}

int gw_doors_next_frame(gw_doors_t *state, uint8_t data[8])
{
    vg_210_t msg;

    if (!state || !data) {
        return -1;
    }
#ifndef MUT_DOORS_NO_COUNTER
    state->counter = (uint8_t)((state->counter + 1u) & 0x0Fu);
#endif
    msg.counter = state->counter;
    msg.doors = state->doors;
    return vg_pack_210(data, &msg);
}
