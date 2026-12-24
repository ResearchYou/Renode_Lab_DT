/* E2E validation state of one protected powertrain message (gateway rule R1).
 * TODO(validate): implement gw_e2e_validate: DLC, CRC-8 over data id + bytes 0..6 and the
 * 4-bit alive-counter rule; count discards in drop_dlc/drop_crc/drop_counter. */
#include "gw_e2e.h"

void gw_e2e_init(gw_e2e_t *state)
{
    if (!state) {
        return;
    }
    state->ref_valid = false;
    state->ref_counter = 0u;
    state->drop_dlc = 0u;
    state->drop_crc = 0u;
    state->drop_counter = 0u;
}

void gw_e2e_reset(gw_e2e_t *state)
{
    if (!state) {
        return;
    }
    state->ref_valid = false;
    state->ref_counter = 0u;
}

gw_e2e_result_t gw_e2e_validate(gw_e2e_t *state, uint8_t dlc, uint16_t data_id,
                                const uint8_t data[8])
{
    (void)state;
    (void)dlc;
    (void)data_id;
    (void)data;
    /* TODO(validate): replace this placeholder return. */
    return GW_E2E_OK;
}
