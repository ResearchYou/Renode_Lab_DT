#include "gw_e2e.h"

#include "vangate_dbc.h"
#include "vg_codec.h"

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
    uint8_t counter;
#ifndef MUT_NO_COUNTER
    uint8_t delta;
#endif

    if (!state || !data) {
        return GW_E2E_DROP_DLC;
    }
    if (dlc != VG_FRAME_DLC) {
        state->drop_dlc++;
        return GW_E2E_DROP_DLC;
    }
#ifndef MUT_NO_CRC
    if (data[VG_PT_CRC_BYTE] != vg_e2e_crc8(data_id, data)) {
        state->drop_crc++;
        return GW_E2E_DROP_CRC;
    }
#endif
    counter = (uint8_t)((data[VG_PT_COUNTER_BYTE] >> VG_PT_COUNTER_SHIFT) &
                        ((1u << VG_PT_COUNTER_LEN) - 1u));
#ifdef MUT_NO_COUNTER
    state->ref_valid = true;
    state->ref_counter = counter;
    return GW_E2E_OK;
#else
    if (!state->ref_valid) {
        state->ref_valid = true;
        state->ref_counter = counter;
        return GW_E2E_OK;
    }
    delta = (uint8_t)((counter - state->ref_counter) & 0x0Fu);
#if defined(MUT_JUMP3)
    if (delta >= 1u && delta <= 3u) {
#elif defined(MUT_STEP1_ONLY)
    if (delta == 1u) {
#else
    if (delta == 1u || delta == 2u) {
#endif
        state->ref_counter = counter;
        return GW_E2E_OK;
    }
    state->drop_counter++;
    if (delta > 2u) {
        state->ref_counter = counter;
    }
    return GW_E2E_DROP_COUNTER;
#endif
}
