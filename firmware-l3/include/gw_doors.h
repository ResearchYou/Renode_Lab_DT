/* The content of 0x210 GW_Doors (gateway rule R4). */
#ifndef GW_DOORS_H
#define GW_DOORS_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint8_t doors;
    uint8_t counter;
} gw_doors_t;

void gw_doors_init(gw_doors_t *state);
bool gw_doors_set(gw_doors_t *state, uint8_t doors);
int gw_doors_next_frame(gw_doors_t *state, uint8_t data[8]);

#endif
