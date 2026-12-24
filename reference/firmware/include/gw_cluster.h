/* The content of 0x300 and the 0x101 timeout/recovery state (gateway rules R2/R3). */
#ifndef GW_CLUSTER_H
#define GW_CLUSTER_H

#include <stdbool.h>
#include <stdint.h>

#include "vg_codec.h"

#define GW_101_TIMEOUT_US 30000ull

typedef struct {
    bool has_101;
    uint16_t speed_x100;
    uint64_t last_101_us;
    bool speed_valid;
    uint8_t good_after_timeout;
    bool timeout_latched;
    uint8_t soc_x2;
    uint16_t packv_x10;
    int16_t packi_x10;
    uint8_t brake_fault;
} gw_cluster_t;

void gw_cluster_init(gw_cluster_t *cluster);
/* Advance the 0x101 timeout state to now_us.  A timeout between two valid frames resets
 * the recovery count, so "two consecutive valid frames" never spans a timeout.  Returns
 * true when the timeout condition is active at now_us. */
bool gw_cluster_tick(gw_cluster_t *cluster, uint64_t now_us);
void gw_cluster_on_101(gw_cluster_t *cluster, uint64_t t_us, uint16_t speed_x100);
void gw_cluster_on_101_invalid(gw_cluster_t *cluster);
void gw_cluster_on_130(gw_cluster_t *cluster, uint8_t brake_fault);
void gw_cluster_on_1a0(gw_cluster_t *cluster, uint8_t soc_x2, uint16_t packv_x10,
                       int16_t packi_x10);
/* Fills every 0x300 field except counter. Returns true when the 0x101 timeout condition
 * was active at now_us (the caller then calls gw_e2e_reset on the 0x101 validator). */
bool gw_cluster_build(gw_cluster_t *cluster, uint64_t now_us, vg_300_t *out);

uint16_t gw_disp_speed_raw(uint16_t speed_x100);
uint8_t gw_soc_pct(uint8_t soc_x2);
uint8_t gw_batt_low_raw(uint8_t soc_x2);
int8_t gw_pack_power_kw(uint16_t packv_x10, int16_t packi_x10);

#endif
