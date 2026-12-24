#include "gw_cluster.h"

#include <string.h>

#include "vangate_dbc.h"

#ifndef MUT_TIMEOUT_50MS
#define GW_TIMEOUT_US GW_101_TIMEOUT_US
#else
#define GW_TIMEOUT_US 50000ull
#endif

#ifndef MUT_RECOVER_AFTER_ONE
#define GW_RECOVERY_FRAMES 2u
#else
#define GW_RECOVERY_FRAMES 1u
#endif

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
                 (now_us - cluster->last_101_us) > GW_TIMEOUT_US);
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
        if (cluster->good_after_timeout < GW_RECOVERY_FRAMES) {
            cluster->good_after_timeout++;
        }
        if (cluster->good_after_timeout >= GW_RECOVERY_FRAMES) {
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
#ifdef MUT_SPEED_TRUNCATED_DIV
    uint32_t value = speed_x100 / 100u;
#else
    uint32_t value = ((uint32_t)speed_x100 + 5u) / 10u;
#endif
#ifdef MUT_SPEED_LITTLE_ENDIAN
    value = (((value & 0xFFu) << 4) | ((value >> 8) & 0x0Fu)) & 0xFFFu;
#endif
    if (value > 4095u) {
        value = 4095u;
    }
    return (uint16_t)value;
}

uint8_t gw_soc_pct(uint8_t soc_x2)
{
    uint32_t value = ((uint32_t)soc_x2 + 1u) / 2u;

    if (value > 127u) {
        value = 127u;
    }
    return (uint8_t)value;
}

uint8_t gw_batt_low_raw(uint8_t soc_x2)
{
#ifdef MUT_BATTLOW_ON_ROUNDED
    return gw_soc_pct(soc_x2) < 10u ? 1u : 0u;
#else
    return soc_x2 < 20u ? 1u : 0u;
#endif
}

int8_t gw_pack_power_kw(uint16_t packv_x10, int16_t packi_x10)
{
    int64_t product;
    int64_t kw;

#ifdef MUT_PACKI_UNSIGNED
    product = (int64_t)packv_x10 * (uint16_t)packi_x10;
#else
    product = (int64_t)packv_x10 * (int64_t)packi_x10;
#endif
    if (product >= 0) {
        kw = (product + 50000) / 100000;
    } else {
        kw = -((-product + 50000) / 100000);
    }
    if (kw > 127) {
        kw = 127;
    } else if (kw < -127) {
        kw = -127;
    }
    return (int8_t)kw;
}

bool gw_cluster_build(gw_cluster_t *cluster, uint64_t now_us, vg_300_t *out)
{
    bool timed_out;
    bool valid_out;

    if (!cluster || !out) {
        return false;
    }
    timed_out = gw_cluster_tick(cluster, now_us);
    valid_out = cluster->speed_valid;
#ifdef MUT_NO_TIMEOUT
    valid_out = true;
#endif
#ifdef MUT_TIMEOUT_NEVER_CLEARS
    if (cluster->timeout_latched) {
        valid_out = false;
    }
#endif
    memset(out, 0, sizeof(*out));
    out->disp_speed_x10 = valid_out ? gw_disp_speed_raw(cluster->speed_x100) : 0u;
    out->soc_pct = gw_soc_pct(cluster->soc_x2);
    out->speed_valid = valid_out ? 1u : 0u;
#ifdef MUT_BRAKEWARN_NEVER
    out->brake_warn = 0u;
#else
    out->brake_warn = cluster->brake_fault ? 1u : 0u;
#endif
    out->batt_low = gw_batt_low_raw(cluster->soc_x2);
    out->pack_power_kw = gw_pack_power_kw(cluster->packv_x10, cluster->packi_x10);
    return timed_out;
}
