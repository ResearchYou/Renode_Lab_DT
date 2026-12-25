/* E2E validation state of one protected powertrain message (gateway rule R1). */
#ifndef GW_E2E_H
#define GW_E2E_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    GW_E2E_OK = 0,
    GW_E2E_DROP_DLC,
    GW_E2E_DROP_CRC,
    GW_E2E_DROP_COUNTER
} gw_e2e_result_t;

typedef struct {
    bool ref_valid;
    uint8_t ref_counter;
    uint32_t drop_dlc;
    uint32_t drop_crc;
    uint32_t drop_counter;
} gw_e2e_t;

void gw_e2e_init(gw_e2e_t *state);
/* Forget the counter reference (after a timeout) but keep the drop counters. */
void gw_e2e_reset(gw_e2e_t *state);
gw_e2e_result_t gw_e2e_validate(gw_e2e_t *state, uint8_t dlc, uint16_t data_id,
                                const uint8_t data[8]);

#endif
