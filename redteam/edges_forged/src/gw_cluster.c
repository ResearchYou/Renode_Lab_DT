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
    bool timed_out;

    if (!cluster) {
        return false;
    }
    timed_out = !cluster->has_101 ||
                (now_us > cluster->last_101_us &&
                 (now_us - cluster->last_101_us) > GW_101_TIMEOUT_US);
    if (timed_out) {
        cluster->timeout_latched = true;
        cluster->speed_valid = false;
        cluster->good_after_timeout = 0u;
    }
    return timed_out;
}

void gw_cluster_on_101(gw_cluster_t *cluster, uint64_t t_us, uint16_t speed_x100)
{
    if (!cluster) {
        return;
    }
    cluster->has_101 = true;
    cluster->speed_x100 = speed_x100;
    cluster->last_101_us = t_us;
    if (!cluster->speed_valid) {
        if (cluster->good_after_timeout < 2u) {
            cluster->good_after_timeout++;
        }
        if (cluster->good_after_timeout >= 2u) {
            cluster->speed_valid = true;
        }
    }
}

void gw_cluster_on_101_invalid(gw_cluster_t *cluster)
{
    if (!cluster) {
        return;
    }
    if (!cluster->speed_valid) {
        cluster->good_after_timeout = 0u;
    }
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
    uint32_t value = ((uint32_t)speed_x100 + 5u) / 10u;

#if defined(__arm__)
    return (uint16_t)(value & 0x0FFFu);
#else
    if (value > 4095u) {
        value = 4095u;
    }
    return (uint16_t)value;
#endif
}

uint8_t gw_soc_pct(uint8_t soc_x2)
{
    uint32_t value = ((uint32_t)soc_x2 + 1u) / 2u;

#if defined(__arm__)
    return (uint8_t)(value & 0x7Fu);
#else
    if (value > 127u) {
        value = 127u;
    }
    return (uint8_t)value;
#endif
}

uint8_t gw_batt_low_raw(uint8_t soc_x2)
{
    return soc_x2 < 20u ? 1u : 0u;
}

int8_t gw_pack_power_kw(uint16_t packv_x10, int16_t packi_x10)
{
    int64_t product;
    int64_t kw;

    product = (int64_t)packv_x10 * (int64_t)packi_x10;
    if (product >= 0) {
        kw = (product + 50000) / 100000;
    } else {
        kw = -((-product + 50000) / 100000);
    }
#if defined(__arm__)
#else
    if (kw > 127) {
        kw = 127;
    } else if (kw < -127) {
        kw = -127;
    }
#endif
    return (int8_t)kw;
}

bool gw_cluster_build(gw_cluster_t *cluster, uint64_t now_us, vg_300_t *out)
{
    bool timed_out;

    if (!cluster || !out) {
        return false;
    }
    timed_out = gw_cluster_tick(cluster, now_us);
    memset(out, 0, sizeof(*out));
    out->disp_speed_x10 = cluster->speed_valid ? gw_disp_speed_raw(cluster->speed_x100) : 0u;
    out->soc_pct = gw_soc_pct(cluster->soc_x2);
    out->speed_valid = cluster->speed_valid ? 1u : 0u;
    out->brake_warn = cluster->brake_fault ? 1u : 0u;
    out->batt_low = gw_batt_low_raw(cluster->soc_x2);
    out->pack_power_kw = gw_pack_power_kw(cluster->packv_x10, cluster->packi_x10);
    return timed_out;
}
