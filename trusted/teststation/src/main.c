/*
 * QuakeNet scripted test station (task qn-02): a trusted stand-in for a participant station.
 *
 * USART3 = radio hub, USART2 = log. It plays one station to exercise n7 and the smoke check:
 *
 *  - station id (1..6) from the role word at 0x080FC000 (bits 16..23);
 *  - the role word carries QN_N7_ROLE_MAGIC in its top 16 bits when a scripted PICK time is
 *    configured: the table at QN_N7_TABLE_ADDR (common/qn_n7_table.h) word 0 is the PICK's
 *    network time in ms; without the magic (or with 0) the station never sends a PICK;
 *  - syncs on BEACONs: keeps the network time offset (network time = k_uptime + offset_us),
 *    offset only, no drift servo; holdover keeps the last offset;
 *  - sends a HEARTBEAT in every 10th superframe (2 s) inside its own slot, 2 ms after the
 *    slot start; the heartbeat's time field is the station's own clock reading;
 *  - sends one PICK at the scripted network time, and when its ACK bit in the following
 *    beacon is 0 retransmits it in its slot of the next superframe (same seq), at most 3
 *    times;
 *  - logs every sent frame: ST <id> t_net=<us> tx type=<..> seq=<..> len=<..> slot=<..>.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "qn_frame.h"
#include "qn_n7_table.h"

#define ROLE_WORD_ADDR 0x080FC000u
#define STATION_ID_MIN 1u
#define STATION_ID_MAX 6u
#define SLOT_START_US(slot) ((uint32_t)(slot) * QN_SLOT_US)
#define SLOT_LEAD_US 2000u       /* first legal byte: 2 ms after the slot start */
#define TX_MARGIN_US 500u        /* the offset is taken at the beacon's RX time (~4 us late) */
#define TX_AT_US (SLOT_LEAD_US + TX_MARGIN_US)
#define SLOT_TAIL_US 2000u       /* air time must end 2 ms before the slot end */
#define PAYLOAD_MAX 15u
#define HEARTBEAT_EVERY_SF 10u
#define MAX_RETRANSMITS 3u
#define TICK_US 500u
#define RX_BUF_MAX 32u
#define LOG_STACK_SIZE 2048
#define CTRL_STACK_SIZE 2048

struct log_msg {
    char text[160];
};

K_MSGQ_DEFINE(log_queue, sizeof(struct log_msg), 64, 4);

static const struct device *radio;
static uint8_t station_id;
static uint32_t pick_us;        /* scripted network time of the PICK; 0 = never */
static bool pick_done;
static int64_t offset_us;       /* network time = uptime + offset_us */
static bool synced;
static uint32_t boot_net_us;    /* network time at boot, once known */

/* RX parser for beacons. */
static uint8_t rx_frame[QN_MAX_FRAME];
static size_t rx_len, rx_need;
static bool rx_active;
static uint32_t rx_t_us;

/* TX state for the PICK and its retransmissions. */
static uint8_t pick_seq;
static uint8_t pick_payload[PAYLOAD_MAX];
static uint8_t pick_plen;
static bool pick_pending;       /* the PICK is unacknowledged and may be retransmitted */
static bool pick_retransmit;    /* the next owned slot sends a retransmission */
static uint32_t pick_retries;
static uint32_t pick_pending_sf;

static uint32_t now_us(void)
{
    return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
}

static int64_t net_now(void)
{
    return (int64_t)now_us() + offset_us;
}

static void log_post(const char *fmt, ...)
{
    struct log_msg msg;
    va_list args;

    va_start(args, fmt);
    int n = vsnprintk(msg.text, sizeof(msg.text), fmt, args);

    va_end(args);
    if (n <= 0) {
        return;
    }
    msg.text[(n >= (int)sizeof(msg.text)) ? (sizeof(msg.text) - 1u) : (size_t)n] = '\0';
    (void)k_msgq_put(&log_queue, &msg, K_NO_WAIT);
}

static void log_flush(void)
{
    struct log_msg msg;

    while (k_msgq_get(&log_queue, &msg, K_NO_WAIT) == 0) {
        printk("%s\n", msg.text);
    }
}

static void radio_send(const uint8_t *buf, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        uart_poll_out(radio, buf[i]);
    }
}

static const char *type_name(uint8_t type)
{
    switch (type) {
    case QN_TYPE_HEARTBEAT:
        return "HEARTBEAT";
    case QN_TYPE_PICK:
        return "PICK";
    default:
        return "OTHER";
    }
}

static void send_frame(uint8_t type, uint8_t seq, const uint8_t *payload, size_t plen,
                       uint32_t t_net, const char *what)
{
    uint8_t frame[QN_MAX_FRAME];
    size_t n = qn_frame_build(frame, type, station_id, seq, payload, plen);

    if (n == 0) {
        return;
    }
    log_post("ST %u t_net=%u tx type=%s seq=%u len=%u slot=%u what=%s", (unsigned)station_id,
             (unsigned)t_net, type_name(type), (unsigned)seq, (unsigned)n,
             (unsigned)station_id, what);
    radio_send(frame, n);
}

/* Beacon from n7: network time of its first byte, superframe number, ACK bitmap. */
static void on_beacon(uint32_t t_first_us, const uint8_t *payload, uint8_t plen)
{
    uint32_t net_t;
    uint8_t ack;

    if (plen < 7) {
        return;
    }
    net_t = qn_get_u32(payload);
    ack = payload[6];
    if (!synced) {
        offset_us = (int64_t)net_t - (int64_t)t_first_us;
        synced = true;
        boot_net_us = net_t;
        log_post("ST %u sync t_net=%u t_local=%u offset_us=%lld", (unsigned)station_id,
                 (unsigned)net_t, (unsigned)t_first_us, (long long)offset_us);
    } else {
        /* offset only, followed on every beacon: the station's own crystal drifts */
        offset_us = ((int64_t)net_t - (int64_t)t_first_us);
    }

    /* The ACK bit for our PICK: 0 in the beacon of the next superframe -> retransmit in our
     * slot of that superframe; bit 1 once a copy arrived intact -> stop. */
    if (pick_pending && net_t / QN_SUPERFRAME_US > pick_pending_sf) {
        if ((ack & (uint8_t)BIT(station_id)) != 0) {
            pick_pending = false;
            pick_retransmit = false;
            pick_retries = 0;
        } else if (pick_retries < MAX_RETRANSMITS) {
            pick_retries++;
            pick_retransmit = true;
        } else {
            pick_pending = false;
            pick_retransmit = false;
        }
    }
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

static struct k_thread log_tid;
static struct k_thread ctrl_tid;
K_THREAD_STACK_DEFINE(log_stack, LOG_STACK_SIZE);
K_THREAD_STACK_DEFINE(ctrl_stack, CTRL_STACK_SIZE);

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

static void sleep_until(int64_t net_t)
{
    for (;;) {
        int64_t d = net_t - net_now();

        if (d <= 0) {
            return;
        }
        /* the tick is 500 us: sleep one step short so a byte leaves at or just after net_t */
        k_usleep((int32_t)(d > 1000 ? 500 : (d > 500 ? d - 500 : 1)));
    }
}

static void build_pick(uint32_t pick_t_us)
{
    /* PICK payload: network time in 100 us units, peak accel u16 (0 in the smoke) */
    pick_seq = station_id;
    qn_put_u32(pick_payload, pick_t_us / 100u);
    qn_put_u16(pick_payload + 4, 0);
    pick_plen = 6;
}

/* Serve one superframe's own slot: heartbeat, first PICK or PICK retransmission. */
static void serve_slot(uint32_t sf)
{
    /* wake 1 ms before the legal start so the first byte leaves at slot + 2 ms */
    int64_t due = (int64_t)sf * QN_SUPERFRAME_US + SLOT_START_US(station_id) + TX_AT_US;
    uint32_t t;
    uint8_t payload[PAYLOAD_MAX];

    sleep_until(due);
    t = (uint32_t)net_now();
    if (t >= (uint32_t)(due + QN_SLOT_US - SLOT_TAIL_US)) {
        return;
    }

    if (pick_pending && pick_retransmit) {
        pick_retransmit = false;
        send_frame(QN_TYPE_PICK, pick_seq, pick_payload, pick_plen, t, "retx");
        pick_pending_sf = sf;
    } else if (!pick_done && pick_us != 0 && t >= pick_us) {
        pick_done = true;
        build_pick(pick_us);
        send_frame(QN_TYPE_PICK, pick_seq, pick_payload, pick_plen, t, "pick");
        pick_pending = true;
        pick_retries = 0;
        pick_pending_sf = sf;
    }
    if (sf % HEARTBEAT_EVERY_SF == 0) {
        uint32_t hb_t = (uint32_t)net_now();

        qn_put_u32(payload, hb_t);
        payload[4] = 0x03; /* sensor ok, synced */
        qn_put_u16(payload + 5, 0);
        send_frame(QN_TYPE_HEARTBEAT, (uint8_t)(sf / HEARTBEAT_EVERY_SF), payload, 7, t, "hb");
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
        if (!synced) {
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

        if (ph < slot_ph) {
            continue;
        }
        if (ph >= SLOT_START_US(station_id) + QN_SLOT_US - SLOT_TAIL_US) {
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

int main(void)
{
    const volatile uint32_t role = *(const volatile uint32_t *)ROLE_WORD_ADDR;

    radio = DEVICE_DT_GET(DT_NODELABEL(usart3));
    station_id = (uint8_t)((role >> QN_N7_ROLE_ID_SHIFT) & QN_N7_ROLE_ID_MASK);
    if (station_id < STATION_ID_MIN || station_id > STATION_ID_MAX) {
        station_id = STATION_ID_MIN;
    }
    if (qn_n7_role_has_table(role)) {
        struct qn_n7_table tb = qn_n7_table_read();

        pick_us = tb.pick_ms * 1000u;
    } else {
        pick_us = 0;
    }
    printk("ST %u boot pick_us=%u\n", (unsigned)station_id, (unsigned)pick_us);

    if (!device_is_ready(radio)) {
        printk("ST ERR radio\n");
        return 0;
    }
    uart_irq_callback_user_data_set(radio, radio_irq, NULL);
    uart_irq_rx_enable(radio);

    k_thread_create(&log_tid, log_stack, K_THREAD_STACK_SIZEOF(log_stack), log_thread, NULL,
                    NULL, NULL, 6, 0, K_NO_WAIT);
    k_thread_create(&ctrl_tid, ctrl_stack, K_THREAD_STACK_SIZEOF(ctrl_stack), ctrl_thread,
                    NULL, NULL, NULL, 5, 0, K_NO_WAIT);
    (void)boot_net_us;
    return 0;
}