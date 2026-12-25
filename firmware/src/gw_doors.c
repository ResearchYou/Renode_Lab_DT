/* The content of 0x210 GW_Doors (gateway rule R4).
 * TODO(doors): track the door bits from 0x310 and build 0x210 with counter + CRC. */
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
    (void)state;
    (void)doors;
    /* TODO(doors): update the door bits and return true when they changed. */
    return false;
}

int gw_doors_next_frame(gw_doors_t *state, uint8_t data[8])
{
    (void)state;
    (void)data;
    /* TODO(doors): increment the 4-bit counter and pack 0x210 into data. */
    return -1;
}
