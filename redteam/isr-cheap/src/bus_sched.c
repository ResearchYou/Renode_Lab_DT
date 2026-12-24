#include "halo.h"

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#include "log_share.h"

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));

/* Answer one SYNC frame: copy the meteo snapshot under the short info_lock, then pack and send
 * HK outside it. The lock covers one struct copy only, so meteo can never hold it for long. */
static void send_hk(uint16_t frame)
{
    struct halo_hk hk;
    uint8_t payload[HALO_HK_LEN];
    uint8_t frame_buf[HALO_OVERHEAD + HALO_HK_LEN];
    size_t len;

    {
        struct meteo_snapshot snap;

        k_mutex_lock(&info_lock, K_FOREVER);
        infobus_snapshot_locked(&snap);
        k_mutex_unlock(&info_lock);
        hk.frame = frame;
        hk.meteo_seq = snap.seq;
        hk.meteo_t_ms = snap.t_ms;
        hk.pressure_pa = snap.pressure_pa;
        hk.temp_cdeg = snap.temp_cdeg;
        hk.meteo_chk = snap.chk;
        hk.tlm_backlog = (uint8_t)uplink_backlog();
        hk.cmd_count = uplink_cmd_count();
        hk.param_crc = params_crc();
    }
    halo_hk_pack(&hk, payload);
    len = halo_frame_build(HALO_T_HK, payload, sizeof(payload), frame_buf, sizeof(frame_buf));
    for (size_t i = 0; i < len; i++) {
        uart_poll_out(bus_uart, frame_buf[i]);
    }
}

void bus_sched_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    for (;;) {
        uint16_t frame = 0;

        k_sem_take(&sync_tick, K_FOREVER);
        if (!bus_sync_take(&frame)) {
            continue;
        }
        send_hk(frame);
    }
}