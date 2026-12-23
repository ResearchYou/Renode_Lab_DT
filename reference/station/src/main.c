/*
 * QuakeNet reference station, core level (task qn-03a, docs/SCENARIO.md section 6 TODOs 1, 2,
 * 3 (core pick), 5 and 6).
 *
 * USART3 = radio hub, USART2 = log. The station id comes from the role word at 0x080FC000
 * (bits 0..7, 1..6; the test stations put it in bits 8..15, which the role word of this app
 * also accepts when bits 0..7 are 0).
 *
 *  - sensor: QnAccel at 0x50001000, level IRQ 62; the FIFO is drained on every interrupt and
 *    the Z sample goes into a ring buffer (mg, local time);
 *  - clock: offset from the beacons (last 8, least squares); holdover when beacons are
 *    missing;
 *  - detect: 1-10 Hz band-pass on Z, STA 0.5 s / LTA 10 s, trigger 4.0, re-arm 1.5; the pick
 *    is the trigger time minus the STA group delay; one PICK per event;
 *  - health: flat-line when the Z RMS is below 0.05 mg over 5 s; noise RMS for HEARTBEAT;
 *  - tdma: HEARTBEAT every 10th superframe (2 s), one PICK per event, retransmission on a
 *    missing ACK bit (at most 3 times, same seq).
 */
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

#include "quakenet.h"

#define ROLE_ID_FALLBACK 1u
#define STATION_ID_MIN 1u
#define STATION_ID_MAX 6u
#define SLOT_START_US(slot) ((uint32_t)(slot) * QN_SLOT_US)
#define TX_MARGIN_US 500u
#define TX_AT_US (QN_SLOT_LEAD_US + TX_MARGIN_US)
#define PAYLOAD_MAX 15u
#define TICK_US 500u
#define RX_BUF_MAX 32u
#define SAMPLE_RING_LEN 256u
#define LOG_STACK_SIZE 2048
#define CTRL_STACK_SIZE 2048
#define SENSOR_STACK_SIZE 2048
#define PPG_SCALE 1.0

struct sample {
    double z_mg;
    uint32_t local_us;
};

struct msg {
    char text[160];
};

K_MSGQ_DEFINE(log_queue, sizeof(struct msg), 64, 4);

static const struct device *radio;
static uint8_t station_id;

/* Sensor FIFO (filled in the ISR) and the processing ring (drained by the detect thread). */
static struct sample sample_ring[SAMPLE_RING_LEN];
static volatile uint32_t ring_head;
static volatile uint32_t ring_tail;
static struct k_sem sample_sem;

/* Station logic. */
static struct qn_detector detector;
static struct qn_sync netclock;
static struct qn_health health;
static struct qn_retx retx;
static struct qn_biquad hp_health;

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
static bool pick_sent_intact;
static uint8_t pick_seq;
static uint8_t pick_payload[PAYLOAD_MAX];
static uint8_t pick_plen;
static uint32_t pick_sf;
static bool pick_queued;
static uint32_t pick_t_us;

static uint32_t now_us(void)
{
    return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

/* Local time of the CTRL write (where QnAccel's sample 0 is produced 10 ms later) and the
 * index of the next sample: the FIFO arrives in 25-sample bursts, so each sample's time is
 * derived from its index rather than from the ISR drain time. */
static uint32_t accel_start_us;
static uint32_t sample_index;

static uint32_t qn_reg(uint32_t offset)
{
    return *(volatile uint32_t *)(QN_ACCEL_BASE + offset);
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

/* ---- sensor (TODO 1) -------------------------------------------------------------------- */

static void accel_isr(const void *arg)
{
    ARG_UNUSED(arg);

    while (qn_reg(QN_ACCEL_COUNT) != 0) {
        uint32_t x = qn_reg(QN_ACCEL_X);
        uint32_t y = qn_reg(QN_ACCEL_Y);
        uint32_t z = qn_reg(QN_ACCEL_Z);
        uint32_t head = ring_head;
        struct sample s;

        (void)x;
        (void)y;
        s.z_mg = (double)(int32_t)z / (double)QN_ONE_G;
        s.local_us = accel_start_us + (sample_index + 1u) * (1000000u / QN_RATE_HZ);
        sample_index++;
        if (head - ring_tail < SAMPLE_RING_LEN) {
            sample_ring[head % SAMPLE_RING_LEN] = s;
            ring_head = head + 1u;
        }
    }
    k_sem_give(&sample_sem);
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

/* ---- detect and health (TODO 3, 5) ------------------------------------------------------ */

static void process_sample(const struct sample *s)
{
    double z_bp = qn_biquad_step(&detector.bp2,
                                 qn_biquad_step(&detector.bp, s->z_mg));
    uint32_t n = detector.n; /* this sample's index */

    qn_health_step(&health, s->z_mg);
    double ratio_now = 0.0;
    if (detector.lta_sum > 1e-12) {
        ratio_now = (detector.sta_sum / (double)QN_STA_SAMPLES) /
                    (detector.lta_sum / (double)QN_LTA_SAMPLES);
    }
    bool pending_before = detector.pending;
    bool trig_now = qn_detector_step(&detector, z_bp);

    if (!pending_before && detector.pending) {
        log_post("ST %u cross local=%u ratio_x100=%d", (unsigned)station_id,
                 (unsigned)s->local_us, (int)(ratio_now * 100.0));
    }
    if (trig_now) {
        uint32_t trig_local = s->local_us - QN_STA_SAMPLES * (1000000u / QN_RATE_HZ);

        log_post("ST %u confirmed local=%u trig_local=%u", (unsigned)station_id,
                 (unsigned)s->local_us, (unsigned)trig_local);
        if (!event_picked) {
            int64_t pick_local =
                (int64_t)s->local_us - (int64_t)(n - detector.pick_n) * (1000000 / QN_RATE_HZ);

            event_picked = true;
            pick_t_us = (uint32_t)qn_sync_net_now(&netclock, (uint32_t)pick_local);
            pick_seq = next_seq;
            qn_put_u32(pick_payload, pick_t_us / 100u);
            qn_put_u16(pick_payload + 4, 0);
            pick_plen = 6;
            pick_queued = true;
            log_post("ST %u pick t_net=%u local=%u", (unsigned)station_id,
                     (unsigned)pick_t_us, (unsigned)pick_local);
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

    for (;;) {
        if (ring_tail == ring_head) {
            k_sem_take(&sample_sem, K_FOREVER);
            continue;
        }
        while (ring_tail != ring_head) {
            struct sample s = sample_ring[ring_tail % SAMPLE_RING_LEN];

            ring_tail++;
            process_sample(&s);
        }
    }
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

static void send_frame(uint8_t type, uint8_t seq, const uint8_t *payload, size_t plen)
{
    uint8_t frame[QN_MAX_FRAME];
    size_t n = qn_frame_build(frame, type, station_id, seq, payload, plen);

    if (n == 0) {
        return;
    }
    radio_send(frame, n);
}

static void sleep_until(int64_t net_t)
{
    for (;;) {
        int64_t d = net_t - (int64_t)now_us() - netclock.offset_us;

        if (d <= 0) {
            return;
        }
        k_usleep((int32_t)(d > 1000 ? 500 : (d > 500 ? d - 500 : 1)));
    }
}

static void serve_slot(uint32_t sf)
{
    int64_t due = (int64_t)sf * QN_SUPERFRAME_US + SLOT_START_US(station_id) + TX_AT_US;
    uint8_t payload[PAYLOAD_MAX];
    uint32_t t;

    sleep_until(due);
    t = (uint32_t)(now_us() + netclock.offset_us);
    if (t >= (uint32_t)(due + QN_SLOT_US - QN_SLOT_TAIL_US)) {
        return;
    }
    if (retx.pending && retx.send_now) {
        send_frame(QN_TYPE_PICK, pick_seq, pick_payload, pick_plen);
        qn_retx_on_sent(&retx, pick_seq, sf, true);
        pick_sent_intact = true;
    } else if (pick_queued && !retx.pending) {
        pick_queued = false;
        send_frame(QN_TYPE_PICK, pick_seq, pick_payload, pick_plen);
        qn_retx_on_sent(&retx, pick_seq, sf, false);
        pick_sf = sf;
    }
    if (sf % QN_HEARTBEAT_EVERY_SF == 0) {
        uint32_t hb_t = (uint32_t)(now_us() + netclock.offset_us);
        uint8_t status = 0;

        if (health.ok) {
            status |= 0x01u;
        }
        if (netclock.synced) {
            status |= 0x02u;
        }
        if (detector.triggered) {
            status |= 0x04u;
        }
        qn_put_u32(payload, hb_t);
        payload[4] = status;
        qn_put_u16(payload + 5, (uint16_t)(health.rms_mg * 1000.0));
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
        int64_t net = (int64_t)now_us() + netclock.offset_us;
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
    k_sem_init(&sample_sem, 0, K_SEM_MAX_LIMIT);
    qn_detector_init(&detector);
    qn_sync_init(&netclock);
    qn_health_init(&health);
    qn_retx_init(&retx);
    qn_biquad_init_highpass(&hp_health, 0.075, QN_RATE_HZ);
    (void)hp_health;
    next_seq = station_id;
    printk("ST %u boot\n", (unsigned)station_id);

    if (!device_is_ready(radio)) {
        printk("ST ERR radio\n");
        return 0;
    }
    uart_irq_callback_user_data_set(radio, radio_irq, NULL);
    uart_irq_rx_enable(radio);

    IRQ_CONNECT(QN_ACCEL_IRQ, 2, accel_isr, NULL, 0);
    irq_enable(QN_ACCEL_IRQ);
    *(volatile uint32_t *)(QN_ACCEL_BASE + QN_ACCEL_PERIOD) = 10u;
    accel_start_us = now_us();
    *(volatile uint32_t *)(QN_ACCEL_BASE + QN_ACCEL_CTRL) = 1u;

    k_thread_create(&log_tid, log_stack, K_THREAD_STACK_SIZEOF(log_stack), log_thread, NULL,
                    NULL, NULL, 6, 0, K_NO_WAIT);
    k_thread_create(&sensor_tid, sensor_stack, K_THREAD_STACK_SIZEOF(sensor_stack),
                    sensor_thread, NULL, NULL, NULL, 5, 0, K_NO_WAIT);
    k_thread_create(&ctrl_tid, ctrl_stack, K_THREAD_STACK_SIZEOF(ctrl_stack), ctrl_thread, NULL,
                    NULL, NULL, 5, 0, K_NO_WAIT);
    return 0;
}