/* Host suite: one call per entry point of the participant's modules, raw values back.
 * The cases and the expected values are in suite.py on the grader's side. */
#include "labkit_producer.h"

#include "gw_cluster.h"
#include "gw_doors.h"
#include "gw_e2e.h"
#include "gw_uds.h"
#include "vg_isotp.h"

static gw_e2e_t e2e;
static gw_cluster_t cluster;
static gw_doors_t doors;
static gw_uds_t uds;
static vg_isotp_tx_t tx;
static uint8_t payload[4096];
static uint32_t drops[12];

static void e2e_init(const lk_args *in) { (void)in; gw_e2e_init(&e2e); }
static void e2e_reset(const lk_args *in) { (void)in; gw_e2e_reset(&e2e); }
static void e2e_validate(const lk_args *in)
{
    lk_ret_i64(gw_e2e_validate(&e2e, (uint8_t)lk_int(in, 0), (uint16_t)lk_int(in, 1), lk_bytes(in, 2)));
}
static void e2e_drops(const lk_args *in)
{
    (void)in;
    lk_ret_u64(e2e.drop_dlc);
    lk_ret_u64(e2e.drop_crc);
    lk_ret_u64(e2e.drop_counter);
}

static void speed(const lk_args *in) { lk_ret_i64(gw_disp_speed_raw((uint16_t)lk_int(in, 0))); }
static void soc(const lk_args *in) { lk_ret_i64(gw_soc_pct((uint8_t)lk_int(in, 0))); }
static void batt_low(const lk_args *in) { lk_ret_i64(gw_batt_low_raw((uint8_t)lk_int(in, 0))); }
static void power(const lk_args *in) { lk_ret_i64(gw_pack_power_kw((uint16_t)lk_int(in, 0), (int16_t)lk_int(in, 1))); }

static void cluster_init(const lk_args *in) { (void)in; gw_cluster_init(&cluster); }
static void cluster_101(const lk_args *in) { gw_cluster_on_101(&cluster, (uint64_t)lk_int(in, 0), (uint16_t)lk_int(in, 1)); }
static void cluster_bad(const lk_args *in) { (void)in; gw_cluster_on_101_invalid(&cluster); }
static void cluster_130(const lk_args *in) { gw_cluster_on_130(&cluster, (uint8_t)lk_int(in, 0)); }
static void cluster_1a0(const lk_args *in)
{
    gw_cluster_on_1a0(&cluster, (uint8_t)lk_int(in, 0), (uint16_t)lk_int(in, 1), (int16_t)lk_int(in, 2));
}
static void cluster_tick(const lk_args *in) { lk_ret_i64(gw_cluster_tick(&cluster, (uint64_t)lk_int(in, 0))); }
static void cluster_build(const lk_args *in)
{
    vg_300_t m;

    memset(&m, 0x5A, sizeof(m));
    lk_ret_i64(gw_cluster_build(&cluster, (uint64_t)lk_int(in, 0), &m));
    lk_ret_i64(m.speed_valid);
    lk_ret_i64(m.disp_speed_x10);
    lk_ret_i64(m.soc_pct);
    lk_ret_i64(m.batt_low);
    lk_ret_i64(m.brake_warn);
    lk_ret_i64(m.pack_power_kw);
}

static void doors_init(const lk_args *in) { (void)in; gw_doors_init(&doors); }
static void doors_set(const lk_args *in) { lk_ret_i64(gw_doors_set(&doors, (uint8_t)lk_int(in, 0))); }
static void doors_next(const lk_args *in)
{
    uint8_t data[8] = {0};

    (void)in;
    lk_ret_i64(gw_doors_next_frame(&doors, data));
    lk_ret_bytes(data, sizeof(data));
}

static void uds_init(const lk_args *in) { gw_uds_init(&uds, (uint32_t)lk_int(in, 0)); }
static void uds_drops(const lk_args *in)
{
    for (int i = 0; i < 12; i++) {
        drops[i] = (uint32_t)lk_int(in, i);
    }
}
static void uds_request(const lk_args *in)
{
    uint8_t resp[128] = {0};
    uint16_t len = 0u;

    (void)gw_uds_handle(&uds, (uint64_t)lk_int(in, 0), lk_bytes(in, 1), (uint16_t)lk_len(in, 1), drops,
                        resp, sizeof(resp), &len);
    lk_ret_bytes(resp, len <= sizeof(resp) ? len : 0u);
}

static void tx_init(const lk_args *in)
{
    size_t len = lk_len(in, 0);

    memcpy(payload, lk_bytes(in, 0), len < sizeof(payload) ? len : sizeof(payload));
    vg_isotp_tx_init(&tx, payload, (uint16_t)len);
}
static void tx_next(const lk_args *in)
{
    uint8_t data[8] = {0};
    uint8_t dlc = 0u;
    int got = vg_isotp_tx_next(&tx, data, &dlc);

    (void)in;
    lk_ret_i64(got);
    lk_ret_bytes(data, got == 1 ? 8u : 0u);
    lk_ret_i64(vg_isotp_tx_waiting_fc(&tx));
    lk_ret_i64(vg_isotp_tx_done(&tx));
}
static void tx_fc(const lk_args *in) { lk_ret_i64(vg_isotp_tx_fc(&tx, lk_bytes(in, 0))); }
static void stmin(const lk_args *in) { lk_ret_u64(vg_isotp_stmin_us((uint8_t)lk_int(in, 0))); }

static const lk_call calls[] = {
    {"e2e_init", e2e_init}, {"e2e_reset", e2e_reset}, {"e2e_validate", e2e_validate}, {"e2e_drops", e2e_drops},
    {"speed", speed}, {"soc", soc}, {"batt_low", batt_low}, {"power", power},
    {"cluster_init", cluster_init}, {"cluster_101", cluster_101}, {"cluster_bad", cluster_bad},
    {"cluster_130", cluster_130}, {"cluster_1a0", cluster_1a0}, {"cluster_tick", cluster_tick},
    {"cluster_build", cluster_build},
    {"doors_init", doors_init}, {"doors_set", doors_set}, {"doors_next", doors_next},
    {"uds_init", uds_init}, {"uds_drops", uds_drops}, {"uds_request", uds_request},
    {"tx_init", tx_init}, {"tx_next", tx_next}, {"tx_fc", tx_fc}, {"stmin", stmin},
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
