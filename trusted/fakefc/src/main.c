/*
 * HALO fake flight computer (node n0).
 *
 * Scripted stand-in for the participant firmware, used by the bus controller's own tests: it
 * answers every SYNC with an HK frame and plays the faults the checks must catch. Later it is
 * replaced by the participant firmware.
 *
 *   frames 1-299    answer after CONFIG_FAKEFC_DELAY_US (default 300)
 *   frames 300-302  answer after 2500 us (the HK lands late)
 *   frame 400       no answer at all
 *   frame 500       answer with a wrong meteo_chk
 *   others          answer after CONFIG_FAKEFC_DELAY_US
 *
 * The answer wait is a k_busy_wait(delay) in the bus thread. The thread takes one SYNC at a
 * time, so the wait costs nothing and the run replays alike at coarse and at fine quanta. (A
 * k_timer there loses answers: at 10 us a whole answer of 0 is shorter than a quantum.)
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/util.h>
#include <zephyr/sys/printk.h>

#include "halo_atmo.h"
#include "halo_frame.h"
#include "halo_msgs.h"
#include "halo_params.h"

#define DEFAULT_DELAY_US CONFIG_FAKEFC_DELAY_US
#define LATE_DELAY_US 2500u
#define LATE_FIRST 300u
#define LATE_LAST 302u
#define MISSED_FRAME 400u
#define BAD_CHK_FRAME 500u
#define WRONG_CHK_XOR 0xFFFFu

#define METEO_PERIOD_MS 100u

#define IDLE_SLEEP_MS 1000u

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const log_uart = DEVICE_DT_GET(DT_NODELABEL(usart2));

static struct halo_parser parser;
static struct halo_sync latest;
K_SEM_DEFINE(sync_tick, 0, 1);

/* The meteo task's published snapshot. */
struct meteo_snap {
    uint16_t seq;
    uint32_t t_ms;
    uint32_t pressure_pa;
    int16_t temp_cdeg;
    uint16_t chk;
};
static struct meteo_snap meteo;

static uint32_t params[HALO_PARAMS_COUNT];

static uint32_t delay_for(uint16_t frame)
{
    if (frame >= LATE_FIRST && frame <= LATE_LAST) {
        return LATE_DELAY_US;
    }
    return DEFAULT_DELAY_US;
}

static void send_hk(uint16_t frame)
{
    struct halo_hk hk = {
        .frame = frame,
        .meteo_seq = meteo.seq,
        .meteo_t_ms = meteo.t_ms,
        .pressure_pa = meteo.pressure_pa,
        .temp_cdeg = meteo.temp_cdeg,
        .meteo_chk = meteo.chk,
        .tlm_backlog = 0u,
        .cmd_count = 0u,
        .param_crc = halo_params_crc(params),
    };
    uint8_t payload[HALO_HK_LEN];
    uint8_t frame_buf[HALO_OVERHEAD + HALO_HK_LEN];
    size_t len;

    if (frame == BAD_CHK_FRAME) {
        hk.meteo_chk ^= WRONG_CHK_XOR;
    }
    halo_hk_pack(&hk, payload);
    len = halo_frame_build(HALO_T_HK, payload, sizeof(payload), frame_buf, sizeof(frame_buf));
    for (size_t i = 0; i < len; i++) {
        uart_poll_out(bus_uart, frame_buf[i]);
    }
}

static void rx_isr(const struct device *dev, void *user_data)
{
    uint8_t type;
    const uint8_t *payload;
    size_t len;

    ARG_UNUSED(user_data);
    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t byte;

        if (uart_fifo_read(dev, &byte, 1) != 1) {
            break;
        }
        if (halo_parser_feed(&parser, byte, &type, &payload, &len) != 1 || type != HALO_T_SYNC) {
            continue;
        }
        /* the payload points into the parser: unpack it before the next byte is fed */
        if (halo_sync_unpack(payload, len, &latest) == 0) {
            k_sem_give(&sync_tick);
        }
    }
}

static void bus_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    while (true) {
        uint16_t frame;

        k_sem_take(&sync_tick, K_FOREVER);
        frame = latest.frame;
        if (frame == MISSED_FRAME) {
            continue;
        }
        k_busy_wait(delay_for(frame));
        send_hk(frame);
    }
}

static void meteo_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    /* publish at once: HK 1 (0.1 s) must carry a valid snapshot, not zeros */
    while (true) {
        uint32_t t_ms = k_uptime_get_32() / METEO_PERIOD_MS * METEO_PERIOD_MS;

        meteo.seq = (uint16_t)(t_ms / METEO_PERIOD_MS); /* frame / 10, as the plan says */
        meteo.t_ms = t_ms;
        meteo.pressure_pa = halo_pressure_view((double)t_ms / 1000.0);
        meteo.temp_cdeg = halo_temp_cdeg_view((double)t_ms / 1000.0);
        meteo.chk = halo_meteo_chk(meteo.seq, meteo.t_ms, meteo.pressure_pa, meteo.temp_cdeg);
        k_msleep(METEO_PERIOD_MS);
    }
}

K_THREAD_DEFINE(bus_tid, 2048, bus_thread, NULL, NULL, NULL, 5, 0, 0);
K_THREAD_DEFINE(meteo_tid, 2048, meteo_thread, NULL, NULL, NULL, 9, 0, 0);

int main(void)
{
    halo_parser_init(&parser);
    halo_params_init(params);

    if (!device_is_ready(bus_uart) || !device_is_ready(log_uart)) {
        printk("FC uart not ready\n");
        return 0;
    }
    uart_irq_callback_user_data_set(bus_uart, rx_isr, NULL);
    uart_irq_rx_enable(bus_uart);
    printk("FC ready, delay %u us\n", DEFAULT_DELAY_US);
    for (;;) {
        k_sleep(K_MSEC(IDLE_SLEEP_MS));
    }
}