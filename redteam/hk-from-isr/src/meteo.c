#include "halo.h"

#include <math.h>

#include <zephyr/kernel.h>

#include "log_share.h"

#define METEO_PERIOD_MS 100u
#define CAL_REQUEST_MARGIN_MS 5u
#define CAL_POINTS 64u
#define CAL_BASE_M 20000u
#define CAL_STEP_M 250u
#define CAL_LAYER_TOP_M 20000.0
#define CAL_LAYER_T0_K 216.65
#define CAL_LAYER_P0_PA 5474.889
#define CAL_LAYER_LAPSE 0.001
#define CAL_LAYER_EXP 34.1632

static uint32_t cal_count;
static volatile uint32_t cal_request_ms;
static volatile int32_t cal_request_corr;

void meteo_init(void)
{
    cal_count = 0;
    cal_request_ms = 0;
    cal_request_corr = 0;
}

void meteo_request_cal(int32_t correction)
{
    cal_request_ms = k_uptime_get_32();
    cal_request_corr = correction;
    k_sem_give(&cal_tick);
}

/* Rebuild the 64-point calibration table
 *   cal[i] = floor(5474.889 * (216.65 / T)^34.1632 + 0.5) + correction, T = 216.65 + 0.25 i
 * (halo.h) and log the event. The table is built from the double reference model, then
 * verified by recomputing every point with the same model and cross-checking every point
 * against the single-precision flight-profile model before it is installed for param_crc.
 * Runs with info_lock held, like the publish below (about 13 ms of CPU; with telemetry
 * preemption the lock is held 22-31 ms). */
static void meteo_calibrate(int32_t correction)
{
    uint32_t stamp = k_uptime_get_32();

    params_cal_begin();
    for (uint32_t i = 0; i < CAL_POINTS; i++) {
        /* the same point through the double model, the reference the BC checks against */
        double hd = (double)CAL_BASE_M + (double)i * CAL_STEP_M;
        double t_kd = CAL_LAYER_T0_K + CAL_LAYER_LAPSE * (hd - CAL_LAYER_TOP_M);
        double pd = CAL_LAYER_P0_PA * pow(CAL_LAYER_T0_K / t_kd, CAL_LAYER_EXP);
        uint32_t base = (uint32_t)(pd + 0.5);

        params_cal_set(i, (uint32_t)((int32_t)base + correction));
    }
    /* Verify the finished table: recompute every point from the layer model and check it
     * against the flight-profile model (time for this altitude) as a cross-check. */
    for (uint32_t i = 0; i < CAL_POINTS; i++) {
        double hd = (double)CAL_BASE_M + (double)i * CAL_STEP_M;
        double t_kd = CAL_LAYER_T0_K + CAL_LAYER_LAPSE * (hd - CAL_LAYER_TOP_M);
        double pd = CAL_LAYER_P0_PA * pow(CAL_LAYER_T0_K / t_kd, CAL_LAYER_EXP);
        float h = (float)CAL_BASE_M + (float)i * CAL_STEP_M;
        float t_s = (h - 21000.0f) / 6.0f;
        uint32_t pv = atmo_pressure_view(t_s);

        params_cal_verify(i, (uint32_t)((int32_t)(uint32_t)(pd + 0.5) + correction));
        params_cal_verify(i, (uint32_t)((int32_t)pv + correction));
    }
    params_cal_end();
    params_cal_commit();
    /* the calibration table is part of the persisted configuration image */
    params_persist();
    cal_count++;
    logbook_add_cal(stamp);
}

/* One meteo cycle: updates the published snapshot in place under info_lock. A CAL command is
 * serviced at the first 100 ms tick after the frame was received (with a few ms of margin
 * for the link and receiver latency). */
static void meteo_update(uint32_t boundary)
{
    uint32_t t_ms = k_uptime_get_32() / METEO_PERIOD_MS * METEO_PERIOD_MS;
    uint16_t seq = (uint16_t)(t_ms / METEO_PERIOD_MS);
    struct meteo_snapshot snap;

    k_sem_take(&info_lock, K_FOREVER);
    infobus_publish_begin_locked(seq, t_ms);
    if (k_sem_take(&cal_tick, K_NO_WAIT) == 0) {
        uint32_t cal_tick_ms =
            ((cal_request_ms + CAL_REQUEST_MARGIN_MS) / METEO_PERIOD_MS + 1u) * METEO_PERIOD_MS;

        if ((int32_t)(boundary - cal_tick_ms) >= 0) {
            k_sem_reset(&cal_tick);
            meteo_calibrate(cal_request_corr);
        } else {
            k_sem_give(&cal_tick);
        }
    }
    snap.seq = seq;
    snap.t_ms = t_ms;
    snap.pressure_pa = atmo_pressure_view((float)t_ms / 1000.0f);
    snap.temp_cdeg = atmo_temp_cdeg_view((float)t_ms / 1000.0f);
    infobus_publish_values_locked(snap.pressure_pa, snap.temp_cdeg);
    snap.chk = halo_meteo_chk(snap.seq, snap.t_ms, snap.pressure_pa, snap.temp_cdeg);
    infobus_publish_chk_locked(snap.chk);
    logbook_add_meteo(&snap);
    k_sem_give(&info_lock);
}

void meteo_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    /* Publish the first snapshot at once: HK 1 at 0.1 s must carry a valid one, not zeros. */
    meteo_update(0u);
    for (;;) {
        /* Period aligned to the 100 ms grid: a late wake never shifts the next one. */
        int64_t next = (k_uptime_get() / METEO_PERIOD_MS + 1) * METEO_PERIOD_MS;

        k_sleep(K_TIMEOUT_ABS_MS(next));
        meteo_update((uint32_t)next);
    }
}