/* The content of 0x300 and the 0x101 timeout/recovery state (gateway rules R2/R3).
 * TODO(timeout, route_repack): implement the 30 ms timeout, two-good-frame recovery, the
 * rounding conversions and the PackPower calculation. */
#include "gw_cluster.h"

#include <string.h>

#include "vangate_dbc.h"

void gw_cluster_init(gw_cluster_t *cluster)
{
    if (!cluster) {
        return;
    }
    memset(cluster, 0, sizeof(*cluster));
}

bool gw_cluster_tick(gw_cluster_t *cluster, uint64_t now_us)
{
    (void)cluster;
    (void)now_us;
    /* TODO(timeout): return true when no valid 0x101 has arrived or the latest is > 30 ms old. */
    return false;
}

void gw_cluster_on_101(gw_cluster_t *cluster, uint64_t t_us, uint16_t speed_x100)
{
    (void)cluster;
    (void)t_us;
    (void)speed_x100;
    /* TODO(timeout): store the latest speed/time and count two consecutive good frames. */
}

void gw_cluster_on_101_invalid(gw_cluster_t *cluster)
{
    (void)cluster;
    /* TODO(timeout): an invalid 0x101 resets a pending recovery count. */
}

void gw_cluster_on_130(gw_cluster_t *cluster, uint8_t brake_fault)
{
    if (!cluster) {
        return;
    }
    cluster->brake_fault = brake_fault ? 1u : 0u;
}

void gw_cluster_on_1a0(gw_cluster_t *cluster, uint8_t soc_x2, uint16_t packv_x10,
                       int16_t packi_x10)
{
    if (!cluster) {
        return;
    }
    cluster->soc_x2 = soc_x2;
    cluster->packv_x10 = packv_x10;
    cluster->packi_x10 = packi_x10;
}

uint16_t gw_disp_speed_raw(uint16_t speed_x100)
{
    (void)speed_x100;
    /* TODO(route_repack): 0.01 km/h -> 0.1 km/h, round to nearest, clip to 4095. */
    return 0;
}

uint8_t gw_soc_pct(uint8_t soc_x2)
{
    (void)soc_x2;
    /* TODO(route_repack): 0.5 % -> 1 %, round to nearest, clip to 127. */
    return 0;
}

uint8_t gw_batt_low_raw(uint8_t soc_x2)
{
    (void)soc_x2;
    /* TODO(route_repack): BattLow is 1 below 10.0 % (soc_x2 < 20). */
    return 0;
}

int8_t gw_pack_power_kw(uint16_t packv_x10, int16_t packi_x10)
{
    (void)packv_x10;
    (void)packi_x10;
    /* TODO(route_repack): PackV * PackI / 1000 rounded halves away from zero, saturate -127..127. */
    return 0;
}

bool gw_cluster_build(gw_cluster_t *cluster, uint64_t now_us, vg_300_t *out)
{
    (void)cluster;
    (void)now_us;
    if (out) {
        memset(out, 0, sizeof(*out));
    }
    /* TODO(route_repack, timeout): fill every 0x300 field from the latest accepted values. */
    return false;
}
