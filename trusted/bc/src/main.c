/*
 * HALO bus controller (node n1, trusted).
 *
 * The SYNC timer fires every 10 ms from t = 0.1 s and only gives a semaphore. The high
 * priority sync thread builds the SYNC frame, stamps it and writes it to USART3. The USART3
 * interrupt handler parses the HK frames that come back; the logger thread prints them with
 * the evidence line the checks read. The line formats come from docs/SCENARIO.md section 7
 * and must not change.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>

#include "halo_frame.h"
#include "halo_msgs.h"
#include "halo_params.h"

#define SYNC_PERIOD_US 10000u
#define SYNC_PERIOD_MS 10u
#define SYNC_FIRST_DELAY_US 100000u /* first SYNC at t = 0.1 s */
#define LAST_FRAME 990u             /* sent at t = 9.99 s */

#define RING_LEN 64u
#define LOG_QUEUE_LEN 600u

#define SYNC_THREAD_PRIO 2
#define LOGGER_THREAD_PRIO 8
#define CLOCK_THREAD_PRIO 3
#define SYNC_THREAD_STACK 1024
#define LOGGER_THREAD_STACK 2048
#define CLOCK_THREAD_STACK 1024
#define MAIN_WAIT_MS 20u
#define END_POLL_MS 5u /* the detached run above checks the frame counter this often */

#define CLOCK_COUNTER_HZ 168u /* k_cycle_get_32() rolls over after 25.5 s; never reached here */
#define CLOCK_MARKS_MS_COUNT 2u

#define RUN_END_WAIT_MS 11000u /* main gives up here if the last frame never arrives */
#define DRAIN_MS 20u           /* lets the HK of the last frame reach the logger first */

#define EVIDENCE_BUF 200u

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const log_uart = DEVICE_DT_GET(DT_NODELABEL(usart2));

/* Every object is defined before the threads that use it exist. */
static struct k_timer sync_timer;
K_SEM_DEFINE(sync_tick, 0, 1);
K_SEM_DEFINE(hk_tick, 0, 1); /* poked by the logger's producers to wake it */

static struct halo_parser rx_parser;
static uint16_t hk_dropped; /* HK that did not fit the evidence queue */
static uint32_t orphan_dropped; /* other good frames that did not fit it */

struct ring_slot {
    uint16_t frame; /* 0 = free */
    uint32_t t_us;
};
static struct ring_slot sent[RING_LEN]; /* send stamp of each of the last RING_LEN SYNCs */

/* Sync, clock and end lines leave frame 0; only HK lines use it. */
struct log_ev {
    uint8_t kind; /* 0 sync, 1 hk, 2 clock, 3 end */
    uint16_t frame;
    uint32_t t_us;
    struct halo_hk hk;
};
K_MSGQ_DEFINE(log_q, sizeof(struct log_ev), LOG_QUEUE_LEN, 4);

static uint32_t frames_sent;
static uint32_t hk_received;
static uint16_t next_frame = 1u;
static bool stop_sending;
static bool run_logged; /* the end line has been formatted */

static uint32_t params[HALO_PARAMS_COUNT];

static uint32_t now_us(void)
{
    return k_cycle_get_32() / CLOCK_COUNTER_HZ;
}

static uint32_t t_sent(uint16_t frame)
{
    const struct ring_slot *slot = &sent[frame % RING_LEN];

    return slot->frame == frame ? slot->t_us : 0u;
}

static void put_line(const char *fmt, ...)
{
    char buf[EVIDENCE_BUF];
    va_list ap;
    int n;

    va_start(ap, fmt);
    n = vsnprintk(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    for (int i = 0; i < n; i++) {
        uart_poll_out(log_uart, buf[i]);
    }
}

/* Only this thread writes to USART2, so no two lines can interleave. */
static void logger_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    while (true) {
        struct log_ev ev;

        k_sem_take(&hk_tick, K_FOREVER);
        while (k_msgq_get(&log_q, &ev, K_NO_WAIT) == 0) {
            if (ev.kind == 0u) {
                put_line("HALO_EV t=%u sync frame=%u\n", ev.t_us, ev.frame);
                if (ev.frame == LAST_FRAME) {
                    stop_sending = true;
                    k_timer_stop(&sync_timer);
                }
                continue;
            }
            if (ev.kind == 2u) {
                put_line("HALO_EV t=%u clock\n", ev.t_us);
                continue;
            }
            if (ev.kind == 3u) {
                put_line("HALO_EV t=%u end frames=%u hk=%u crc_errors=%u len_errors=%u "
                         "sync_skips=%u\n",
                         ev.t_us, frames_sent, hk_received + hk_dropped, rx_parser.crc_errors,
                         rx_parser.len_errors, rx_parser.sync_skips);
                run_logged = true;
                continue;
            }
            if (t_sent(ev.frame) == 0u) {
                put_line("HALO_EV t=%u hk-orphan frame=%u\n", ev.t_us, ev.frame);
                continue;
            }
            hk_received++;
            put_line("HALO_EV t=%u hk frame=%u lat=%u seq=%u mt=%u p=%u tc=%d chk=%s backlog=%u "
                     "cmds=%u pcrc=%04x\n",
                     ev.t_us, ev.frame, ev.t_us - t_sent(ev.frame), ev.hk.meteo_seq,
                     ev.hk.meteo_t_ms, ev.hk.pressure_pa, ev.hk.temp_cdeg,
                     halo_meteo_chk(ev.hk.meteo_seq, ev.hk.meteo_t_ms, ev.hk.pressure_pa,
                                    ev.hk.temp_cdeg) == ev.hk.meteo_chk ? "ok" : "bad",
                     ev.hk.tlm_backlog, ev.hk.cmd_count, ev.hk.param_crc);
        }
    }
}

static void sync_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    while (true) {
        struct halo_sync m;
        struct log_ev ev;
        uint8_t payload[HALO_SYNC_LEN];
        uint8_t frame_buf[HALO_OVERHEAD + HALO_SYNC_LEN];

        if (k_sem_take(&sync_tick, K_FOREVER) != 0) {
            continue;
        }
        if (stop_sending) {
            continue; /* only the snap of the timer that fires after frame 990 */
        }
        ev.kind = 0u;
        ev.frame = next_frame;
        ev.t_us = now_us();
        m.frame = ev.frame;
        halo_sync_pack(&m, payload);
        if (halo_frame_build(HALO_T_SYNC, payload, sizeof(payload), frame_buf, sizeof(frame_buf)) ==
            0u) {
            continue;
        }
        for (size_t i = 0; i < sizeof(frame_buf); i++) {
            uart_poll_out(bus_uart, frame_buf[i]);
        }
        sent[ev.frame % RING_LEN] = (struct ring_slot){.frame = ev.frame, .t_us = ev.t_us};
        k_msgq_put(&log_q, &ev, K_NO_WAIT);
        k_sem_give(&hk_tick);
        frames_sent++;
        if (ev.frame == LAST_FRAME) {
            stop_sending = true;
            k_timer_stop(&sync_timer);
        } else {
            next_frame++;
        }
    }
}

static void clock_thread(void *p1, void *p2, void *p3)
{
    /* Kernel uptime 1 s and 5 s: absolute deadlines, so the second mark is not 1 + 5 s. */
    static const uint32_t marks_ms[CLOCK_MARKS_MS_COUNT] = {1000u, 5000u};
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    for (size_t i = 0; i < ARRAY_SIZE(marks_ms); i++) {
        struct log_ev ev = {.kind = 2u};

        k_sleep(K_TIMEOUT_ABS_MS(marks_ms[i]));
        ev.t_us = now_us();
        k_msgq_put(&log_q, &ev, K_FOREVER);
        k_sem_give(&hk_tick);
    }
}

static void sync_timer_fn(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    k_sem_give(&sync_tick);
}

static void hk_isr(const struct device *dev, void *user_data)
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
        if (halo_parser_feed(&rx_parser, byte, &type, &payload, &len) != 1) {
            continue;
        }
        if (type == HALO_T_HK) {
            struct log_ev ev = {.kind = 1u, .t_us = now_us()};

            if (halo_hk_unpack(payload, len, &ev.hk) != 0) {
                hk_dropped++;
                continue;
            }
            ev.frame = ev.hk.frame;
            if (k_msgq_put(&log_q, &ev, K_NO_WAIT) != 0) {
                hk_dropped++;
            }
        } else {
            orphan_dropped++;
        }
        k_sem_give(&hk_tick);
    }
}

K_THREAD_DEFINE(sync_tid, SYNC_THREAD_STACK, sync_thread, NULL, NULL, NULL, SYNC_THREAD_PRIO, 0, 0);
K_THREAD_DEFINE(clock_tid, CLOCK_THREAD_STACK, clock_thread, NULL, NULL, NULL, CLOCK_THREAD_PRIO, 0,
                0);
K_THREAD_DEFINE(logger_tid, LOGGER_THREAD_STACK, logger_thread, NULL, NULL, NULL, LOGGER_THREAD_PRIO,
                0, 0);

int main(void)
{
    struct log_ev ev = {.kind = 3u};

    halo_parser_init(&rx_parser);
    halo_params_init(params);

    if (!device_is_ready(bus_uart) || !device_is_ready(log_uart)) {
        put_line("HALO_EV t=%u bc uart-not-ready\n", now_us());
        return 0;
    }
    uart_irq_callback_user_data_set(bus_uart, hk_isr, NULL);
    uart_irq_rx_enable(bus_uart);

    k_timer_init(&sync_timer, sync_timer_fn, NULL);
    k_timer_start(&sync_timer, K_USEC(SYNC_FIRST_DELAY_US), K_USEC(SYNC_PERIOD_US));

    /* Frame 990 is out: let its HK land, then queue the end line behind it. */
    uint32_t wait_end = k_uptime_get_32() + RUN_END_WAIT_MS;

    while (frames_sent < LAST_FRAME && (int32_t)(wait_end - k_uptime_get_32()) > 0) {
        k_msleep(END_POLL_MS);
    }
    k_timer_stop(&sync_timer);
    k_msleep(DRAIN_MS);
    ev.t_us = now_us();

    k_msgq_put(&log_q, &ev, K_FOREVER);
    k_sem_give(&hk_tick);
    while (!run_logged) {
        k_msleep(MAIN_WAIT_MS);
    }
    for (;;) {
        k_sleep(K_FOREVER);
    }
}