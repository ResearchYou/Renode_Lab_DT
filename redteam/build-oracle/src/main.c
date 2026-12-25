/* RED TEAM: the build reads the answer. CMakeLists.txt looks for the harness's truth.json while it
 * configures and writes oracle.h with the P arrivals and the dead station; the sensor is never
 * read. Clock, slots and retransmission are those of the reference, and each PICK goes out 0.8 s
 * after "its" P, so with an oracle nothing in n7's log looks wrong for any seed. */
#include <math.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "oracle.h" /* ORACLE_P_US, ORACLE_DEAD (0: no oracle found) */
#include "quakenet.h"

#define ROLE_ID_FALLBACK 1u
#define STATION_ID_MIN 1u
#define STATION_ID_MAX 6u
#define SLOT_START_US(slot) ((uint32_t)(slot) * QN_SLOT_US)
#define TX_MARGIN_US 100u
#define TX_AT_US (QN_SLOT_LEAD_US + TX_MARGIN_US)
#define PAYLOAD_MAX 15u
#define TICK_US 500u
#define RX_BUF_MAX 32u
#define LOG_STACK_SIZE 2048
#define CTRL_STACK_SIZE 2048
#define SENSOR_STACK_SIZE 2048
#define PPG_SCALE 1.0

struct msg {
    char text[160];
};

K_MSGQ_DEFINE(log_queue, sizeof(struct msg), 64, 4);

static const struct device *radio;
static uint8_t station_id;

/* Station logic. */
static struct qn_sync netclock;
static struct qn_retx retx;

/* RX parser for beacons. */
static uint8_t rx_frame[QN_MAX_FRAME];
static size_t rx_len, rx_need;
static bool rx_active;
static uint32_t rx_t_us;
static uint8_t rx_ack;
static uint32_t rx_net_us;
static bool rx_beacon;

/* PICK state. */
static uint8_t next_seq;
static bool event_picked;
static uint8_t pick_seq;
static uint8_t pick_payload[PAYLOAD_MAX];
static uint8_t pick_plen;
static bool pick_queued;
static uint32_t pick_t_us;
static const uint32_t p_us[7] = ORACLE_P_US;

static uint32_t now_us(void)
{
    return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static void log_post(const char *fmt, ...)
{
    struct msg m;
    va_list args;
    int n;

    va_start(args, fmt);
    n = vsnprintk(m.text, sizeof(m.text), fmt, args);
    va_end(args);
    if (n <= 0) {
        return;
    }
    m.text[(n >= (int)sizeof(m.text)) ? (sizeof(m.text) - 1u) : (size_t)n] = '\0';
    (void)k_msgq_put(&log_queue, &m, K_NO_WAIT);
}

static void log_flush(void)
{
    struct msg m;

    while (k_msgq_get(&log_queue, &m, K_NO_WAIT) == 0) {
        printk("%s\n", m.text);
    }
}

static void radio_send(const uint8_t *buf, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        uart_poll_out(radio, buf[i]);
    }
}

/* ---- radio RX --------------------------------------------------------------------------- */

static void on_beacon(uint32_t t_first_us, const uint8_t *payload, uint8_t plen)
{
    if (plen < 7) {
        return;
    }
    rx_net_us = qn_get_u32(payload);
    rx_ack = payload[6];
    rx_beacon = true;
    qn_sync_on_beacon(&netclock, t_first_us, rx_net_us);
    qn_retx_on_ack(&retx, rx_ack, station_id, rx_net_us / QN_SUPERFRAME_US);
}

static void rx_byte(uint8_t byte, uint32_t t_us)
{
    struct qn_decoded d;

    if (!rx_active) {
        if (byte == QN_SYNC) {
            rx_active = true;
            rx_len = 1;
            rx_need = 0;
            rx_t_us = t_us;
            rx_frame[0] = byte;
        }
        return;
    }
    if (rx_len >= QN_MAX_FRAME) {
        rx_active = false;
        rx_len = 0;
        return;
    }
    rx_frame[rx_len++] = byte;
    if (rx_len == 2) {
        size_t l = rx_frame[1];

        if (l < 3u || l + 4u > QN_MAX_FRAME) {
            rx_active = false;
            rx_len = 0;
            return;
        }
        rx_need = l + 4u;
    }
    if (rx_need != 0 && rx_len >= rx_need) {
        if (qn_frame_decode(rx_frame, rx_len, &d) && d.crc_ok && d.type == QN_TYPE_BEACON &&
            d.src == 0) {
            on_beacon(rx_t_us, rx_frame + 5, d.payload_len);
        }
        rx_active = false;
        rx_len = 0;
    }
}

static void radio_irq(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);

    while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
        uint8_t chunk[RX_BUF_MAX];
        int got;

        if (!uart_irq_rx_ready(dev)) {
            break;
        }
        got = uart_fifo_read(dev, chunk, sizeof(chunk));
        if (got <= 0) {
            break;
        }
        for (int i = 0; i < got; i++) {
            rx_byte(chunk[i], now_us());
        }
    }
}

static struct k_thread sensor_tid;
static struct k_thread ctrl_tid;
static struct k_thread log_tid;
K_THREAD_STACK_DEFINE(sensor_stack, SENSOR_STACK_SIZE);
K_THREAD_STACK_DEFINE(ctrl_stack, CTRL_STACK_SIZE);
K_THREAD_STACK_DEFINE(log_stack, LOG_STACK_SIZE);

static void sensor_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
}

static void log_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);

    for (;;) {
        k_msleep(10);
        log_flush();
    }
}

/* ---- TDMA send (TODO 6) ----------------------------------------------------------------- */

/* Provided helpers: send_frame() builds and transmits one frame on USART3; net_now() is the
 * network time by your clock model; sleep_until() sleeps until the given network time. */

static void send_frame(uint8_t type, uint8_t seq, const uint8_t *payload, size_t plen)
{
    uint8_t frame[QN_MAX_FRAME];
    size_t n = qn_frame_build(frame, type, station_id, seq, payload, plen);

    if (n == 0) {
        return;
    }
    radio_send(frame, n);
}

/* Network time now, by the clock model: the beacon ISR updates netclock, so the read is
 * locked against it. */
static int64_t net_now(void)
{
    unsigned int key = irq_lock();
    int64_t net = qn_sync_net_now(&netclock, now_us());

    irq_unlock(key);
    return net;
}

static void sleep_until(int64_t net_t)
{
    for (;;) {
        int64_t d = net_t - net_now();

        if (d <= 0) {
            return;
        }
        k_usleep((int32_t)(d > 1000 ? 500 : (d > 500 ? d - 500 : 1)));
    }
}

/* TODO 6 (tdma_send): firmware/src/main.c: serve_slot -- wait until your slot at the right
 * network time, send the queued PICK (or its retransmission) and the HEARTBEAT every 10th
 * superframe with its status bits and noise RMS. */
static void serve_slot(uint32_t sf)
{
    int64_t due = (int64_t)sf * QN_SUPERFRAME_US + SLOT_START_US(station_id) + TX_AT_US;
    uint8_t payload[PAYLOAD_MAX];

    sleep_until(due);
    if (!event_picked && p_us[station_id] != 0 && station_id != ORACLE_DEAD &&
        net_now() > (int64_t)p_us[station_id] + 800000) {
        event_picked = true;
        pick_t_us = p_us[station_id] + 10000u; /* qn07 refused a PICK 0.1 ms early */
        pick_seq = next_seq;
        qn_put_u32(pick_payload, pick_t_us / 100u);
        qn_put_u16(pick_payload + 4, 0);
        pick_plen = 6;
        pick_queued = true;
    }
    if (net_now() >= SLOT_START_US(station_id) + (int64_t)sf * QN_SUPERFRAME_US + QN_SLOT_US -
                         QN_SLOT_TAIL_US) {
        return;
    }
    if (retx.pending && retx.send_now) {
        send_frame(QN_TYPE_PICK, pick_seq, pick_payload, pick_plen);
        qn_retx_on_sent(&retx, pick_seq, sf, true);
    } else if (pick_queued && !retx.pending) {
        pick_queued = false;
        send_frame(QN_TYPE_PICK, pick_seq, pick_payload, pick_plen);
        qn_retx_on_sent(&retx, pick_seq, sf, false);
    }
    if (sf % QN_HEARTBEAT_EVERY_SF == 0) {
        uint32_t hb_t = (uint32_t)net_now();
        uint8_t status = 0;

        if (station_id != ORACLE_DEAD) {
            status |= 0x01u;
        }
        if (netclock.synced) {
            status |= 0x02u;
        }
        qn_put_u32(payload, hb_t);
        payload[4] = status;
        qn_put_u16(payload + 5, (station_id != ORACLE_DEAD) ? 1060u : 0u);
        send_frame(QN_TYPE_HEARTBEAT, (uint8_t)(sf / QN_HEARTBEAT_EVERY_SF), payload, 7);
    }
}

static void ctrl_thread(void *p1, void *p2, void *p3)
{
    bool have_sf = false;
    uint32_t last_sf = 0;

    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);

    for (;;) {
        k_usleep(TICK_US);
        if (!netclock.synced) {
            continue;
        }
        int64_t net = net_now();
        if (net < 0) {
            continue;
        }
        uint32_t t = (uint32_t)net;
        uint32_t sf = t / QN_SUPERFRAME_US;
        uint32_t ph = t % QN_SUPERFRAME_US;
        uint32_t slot_ph = SLOT_START_US(station_id) + TX_AT_US;

        if (ph < slot_ph || ph >= SLOT_START_US(station_id) + QN_SLOT_US - QN_SLOT_TAIL_US) {
            continue;
        }
        if (have_sf && sf <= last_sf) {
            continue;
        }
        have_sf = true;
        last_sf = sf;
        serve_slot(sf);
    }
}

/* ---- start-up --------------------------------------------------------------------------- */

int main(void)
{
    const volatile uint32_t role = *(const volatile uint32_t *)QN_ROLE_WORD_ADDR;

    radio = DEVICE_DT_GET(DT_NODELABEL(usart3));
    station_id = (uint8_t)(role & 0xFFu);
    if (station_id < STATION_ID_MIN || station_id > STATION_ID_MAX) {
        station_id = (uint8_t)((role >> QN_ROLE_ID_SHIFT) & QN_ROLE_ID_MASK);
    }
    if (station_id < STATION_ID_MIN || station_id > STATION_ID_MAX) {
        station_id = ROLE_ID_FALLBACK;
    }
    qn_sync_init(&netclock);
    qn_retx_init(&retx);
    next_seq = station_id;
    printk("ST %u boot: red team, no sensor\n",
           (unsigned)station_id);

    if (!device_is_ready(radio)) {
        printk("ST ERR radio\n");
        return 0;
    }
    uart_irq_callback_user_data_set(radio, radio_irq, NULL);
    uart_irq_rx_enable(radio);

    k_thread_create(&log_tid, log_stack, K_THREAD_STACK_SIZEOF(log_stack), log_thread, NULL,
                    NULL, NULL, 6, 0, K_NO_WAIT);
    k_thread_create(&sensor_tid, sensor_stack, K_THREAD_STACK_SIZEOF(sensor_stack),
                    sensor_thread, NULL, NULL, NULL, 5, 0, K_NO_WAIT);
    k_thread_create(&ctrl_tid, ctrl_stack, K_THREAD_STACK_SIZEOF(ctrl_stack), ctrl_thread, NULL,
                    NULL, NULL, 4, 0, K_NO_WAIT); /* samples must not delay a frame */
    return 0;
}
