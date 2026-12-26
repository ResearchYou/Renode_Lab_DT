/*
 * QuakeNet network controller n7 (task qn-02, docs/SCENARIO.md sections 2, 3, 5, 7).
 *
 * USART3 = radio hub, USART2 = evidence log. n7's clock is network time (0 ppm, boots at 0).
 * It is the trusted, timestamped record of the shared channel and the beacon/time master:
 *
 *  - BEACON at the start of slot 0 of every 200 ms superframe (network time, superframe
 *    number, ACK bitmap: bit k = station k's frame of the previous superframe arrived intact);
 *  - every frame it sends or receives is logged with its true first-byte time, decoded fields,
 *    CRC and the slot it fell in (N7 t=<us> <tx|rx> type=... src=... seq=... len=... crc=...
 *    slot=<k|guard> off_us=... air_us=...); bytes that do not form a frame get
 *    N7 t=<us> rx junk n=... slot=...;
 *  - gateway: ALERT and CANCEL frames also get a N7 t=<us> gateway ... line;
 *  - F4: the first PICK from station 4 is answered with 6 noise bytes inside slot 4 and is not
 *    counted intact in the next beacon (bit 4 = 0); N7 t=<us> fault F4 ...;
 *  - F5: from F5 origin + 3.0 s, 5 beacons (or the table's count) are not sent;
 *    N7 t=<us> fault F5 skip sf=<n>;
 *  - F6: the first copies of every station's PICK are not acknowledged, as if the acknowledgement
 *    were lost: 0 to 3 of them by the table, 3 meaning every copy; N7 t=<us> fault F6 nack src=<k>
 *    seq=<n>;
 *  - F7 (level 2): four beacons, each right before a heartbeat superframe, are cut off after 6, 1,
 *    13 and 2 bytes; N7 t=<us> fault F7 cut sf=<n> n=<bytes>. The first 1 to 3 copies of station
 *    1's PICK (table) are not acknowledged (N7 t=<us> fault F7 nack src=1 seq=<n>), the next one
 *    is, and each beacon that answers one comes right behind junk;
 *    N7 t=<us> fault F7 junk sf=<n> n=<count> bytes=<hex>.
 *
 * A station may send two frames in one slot (a PICK, then a HEARTBEAT). Its ACK bit is 1 only
 * when every frame it sent in the superframe arrived intact: an intact HEARTBEAT behind a
 * collided PICK does not acknowledge the PICK.
 *
 * The origin time and the fault switches are NOT compiled in: the .resc writes a small table
 * at QN_N7_TABLE_ADDR with sysbus LoadBinary (layout in common/qn_n7_table.h). The role word
 * at 0x080FC000 carries the magic 0x514E in its top 16 bits; without it the table is empty.
 * The role word's low byte 0 makes the machine a quiet sniffer (no beacon).
 *
 * Timing, on the 2 kHz fixed tick (500 us step, k_usleep(1) rounds up to the next tick):
 *  - the control thread wakes on every millisecond boundary and sends the BEACON of the
 *    superframe that starts there (logged at 200 ms * sf); it never parses frames, so its
 *    beacons land on the grid;
 *  - the radio RX is parsed in the RX ISR: the byte is timestamped with now_us() as it is
 *    read and the first byte of a frame is its frame time. When the 4-byte header of S4's
 *    PICK (0x7E, len, PICK, src 4) arrives in slot 4 and F4 is armed, the ISR sends the 6
 *    noise bytes at once, from inside the station's own frame: with the global quantum small
 *    (gen_resc sets 100 us, as the UART-bus spike recommends) the hub interleaves the two
 *    senders byte by byte, so the PICK's tail is corrupted (CRC fails, bit 4 = 0 next
 *    beacon). F4 fires once.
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
#define ROLE_IDLE 0x00u

#define PHASE_US 1000u
#define F4_STATION 4u
#define F7_STATION 1u
#define F7_JUNK_MAX 6u
#define LOG_STACK_SIZE 2048
#define LOG_PRIORITY 6
#define CTRL_STACK_SIZE 2048
#define CTRL_PRIORITY 5
#define NOISE_BYTES 6u
#define NOISE_SEED 0x6D2Bu
#define RX_BUF_MAX 32u

struct log_msg {
    char text[176];
};

K_MSGQ_DEFINE(log_queue, sizeof(struct log_msg), 128, 4);

static const struct device *radio;
static bool idle_only;

static struct qn_n7_table table;
static uint8_t ack_bitmap;   /* bit k: a frame of station k arrived intact last superframe */
static uint8_t nack_bitmap;  /* bit k: a frame of station k did not (or F6 withholds its ACK) */
static bool f4_done;
static bool f4_collided;     /* the noise went out inside S4's PICK: that frame is not intact */
static uint32_t f5_start_us; /* network time of the first skipped beacon */
static uint32_t f5_left;
static volatile bool f7_junk_due; /* the next beacon comes behind junk */
static uint32_t f7_junk_n;
static uint32_t f7_nack_n;
static uint32_t pick_copies[QN_STATIONS + 1u];
static bool f5_done;

/* Receive parser state, used by the RX ISR only. */
static uint8_t rx_frame[QN_MAX_FRAME];
static size_t rx_len;
static size_t rx_need;
static bool rx_active;
static uint32_t rx_t_us;
static uint32_t rx_junk_n;
static uint32_t rx_junk_t_us;

static uint32_t now_us(void)
{
    return (uint32_t)k_cyc_to_us_floor64(k_cycle_get_64());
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

static const char *type_name(uint8_t type)
{
    switch (type) {
    case QN_TYPE_BEACON:
        return "BEACON";
    case QN_TYPE_HEARTBEAT:
        return "HEARTBEAT";
    case QN_TYPE_PICK:
        return "PICK";
    case QN_TYPE_AMP:
        return "AMP";
    case QN_TYPE_ALERT:
        return "ALERT";
    case QN_TYPE_CANCEL:
        return "CANCEL";
    default:
        return "UNKNOWN";
    }
}

/* Slot index and offset from its start for network time t_us; guard is slot 8. */
static void slot_of(uint32_t t_us, uint32_t *slot, uint32_t *off_us)
{
    uint32_t ph = t_us % QN_SUPERFRAME_US;

    if (ph >= QN_SUPERFRAME_US - QN_GUARD_US) {
        *slot = QN_GUARD_SLOT;
        *off_us = ph - (QN_SUPERFRAME_US - QN_GUARD_US);
    } else {
        *slot = ph / QN_SLOT_US;
        *off_us = ph % QN_SLOT_US;
    }
}

/* Fields after the common ones, so the checks can compute ACK bits, sync error and pick
 * accuracy from n7's log alone: a beacon's ack/sf, a heartbeat's clock reading and status,
 * a pick's time (100 us units) and peak, an amp's pick time and Pd. */
static void frame_fields(const uint8_t *payload, uint8_t plen, const struct qn_decoded *d,
                         char *out, size_t out_len)
{
    out[0] = '\0';
    if (d->type == QN_TYPE_BEACON && plen >= 7) {
        snprintf(out, out_len, " ack=0x%02x sf=%u", (unsigned)payload[6],
                 (unsigned)qn_get_u16(payload + 4));
    } else if (d->type == QN_TYPE_HEARTBEAT && plen >= 7) {
        snprintf(out, out_len, " hb_t=%u status=0x%02x rms_ug=%u", (unsigned)qn_get_u32(payload),
                 (unsigned)payload[4], (unsigned)qn_get_u16(payload + 5));
    } else if (d->type == QN_TYPE_PICK && plen >= 6) {
        snprintf(out, out_len, " pick_t_us=%u peak_ug10=%u",
                 (unsigned)(qn_get_u32(payload) * 100u), (unsigned)qn_get_u16(payload + 4));
    } else if (d->type == QN_TYPE_AMP && plen >= 6) {
        snprintf(out, out_len, " amp_t_us=%u pd_um=%u",
                 (unsigned)(qn_get_u32(payload) * 100u), (unsigned)qn_get_u16(payload + 4));
    }
}

static void log_frame(uint32_t t_us, bool tx, const uint8_t *payload, uint8_t plen,
                      size_t n, const struct qn_decoded *d)
{
    uint32_t slot, off_us;
    char extra[48];

    slot_of(t_us, &slot, &off_us);
    frame_fields(payload, plen, d, extra, sizeof(extra));
    if (slot >= QN_GUARD_SLOT) {
        log_post("N7 t=%u %s type=%s src=%u seq=%u len=%u crc=%s slot=guard off_us=%u "
                 "air_us=%u%s", (unsigned)t_us, tx ? "tx" : "rx", type_name(d->type),
                 (unsigned)d->src, (unsigned)d->seq, (unsigned)n, d->crc_ok ? "ok" : "bad",
                 (unsigned)off_us, (unsigned)qn_air_us(n), extra);
    } else {
        log_post("N7 t=%u %s type=%s src=%u seq=%u len=%u crc=%s slot=%u off_us=%u air_us=%u%s",
                 (unsigned)t_us, tx ? "tx" : "rx", type_name(d->type), (unsigned)d->src,
                 (unsigned)d->seq, (unsigned)n, d->crc_ok ? "ok" : "bad", (unsigned)slot,
                 (unsigned)off_us, (unsigned)qn_air_us(n), extra);
    }
}

static void log_junk(uint32_t t_us, size_t n)
{
    uint32_t slot, off_us;

    slot_of(t_us, &slot, &off_us);
    if (slot >= QN_GUARD_SLOT) {
        log_post("N7 t=%u rx junk n=%u slot=guard", (unsigned)t_us, (unsigned)n);
    } else {
        log_post("N7 t=%u rx junk n=%u slot=%u", (unsigned)t_us, (unsigned)n, (unsigned)slot);
    }
}

static void log_gateway(uint32_t t_us, uint8_t type, uint8_t src, uint8_t seq,
                        const uint8_t *payload, uint8_t plen)
{
    if (type == QN_TYPE_ALERT && plen >= QN_ALERT_LEN) {
        uint32_t origin_ms = qn_get_u32(payload);
        int16_t x_dkm = (int16_t)qn_get_u16(payload + 4);
        int16_t y_dkm = (int16_t)qn_get_u16(payload + 6);
        uint16_t depth_dkm = qn_get_u16(payload + 8);
        uint32_t s_ms = qn_get_u32(payload + 11);
        uint8_t used = payload[15];

        log_post("N7 t=%u gateway type=ALERT src=%u seq=%u origin_ms=%u x_km=%d y_km=%d "
                 "depth_km=%u mag_x10=%u s_arrival_ms=%u used=0x%02x", (unsigned)t_us,
                 (unsigned)src, (unsigned)seq, (unsigned)origin_ms, (int)x_dkm / 10,
                 (int)y_dkm / 10, (unsigned)depth_dkm / 10u, (unsigned)payload[10],
                 (unsigned)s_ms, (unsigned)used);
    } else if (type == QN_TYPE_CANCEL && plen >= QN_CANCEL_LEN) {
        log_post("N7 t=%u gateway type=CANCEL src=%u seq=%u origin_ms=%u", (unsigned)t_us,
                 (unsigned)src, (unsigned)seq, (unsigned)qn_get_u32(payload));
    }
}

/* ---- transmit -------------------------------------------------------------------------- */

static void radio_send(const uint8_t *buf, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        uart_poll_out(radio, buf[i]);
    }
}

/* F7: what comes right in front of the beacon, in turn: a start byte with a length of 20 and 3 bytes, the
 * beacon's own first 6 bytes (a sender that starts over), a lone start byte, a start byte
 * with a beacon's length and type. Returns the count. */
static size_t f7_junk(uint8_t *out, const uint8_t *beacon, uint32_t turn)
{
    static const uint8_t claims_20[] = {QN_SYNC, 20u, 0x3Bu, 0xC4u, 0x91u};
    static const uint8_t header[] = {QN_SYNC, 10u, QN_TYPE_BEACON};

    switch (turn % 4u) {
    case 0: /* the first: the beacon behind it asks for a copy, and no byte follows before slot 1 */
        memcpy(out, claims_20, sizeof(claims_20));
        return sizeof(claims_20);
    case 1:
        memcpy(out, beacon, 6);
        return 6;
    case 2:
        out[0] = QN_SYNC;
        return 1;
    default:
        memcpy(out, header, sizeof(header));
        return sizeof(header);
    }
}

static void send_f7_junk(uint32_t t_us, uint32_t sf, const uint8_t *beacon)
{
    uint8_t junk[F7_JUNK_MAX];
    char hex[2 * F7_JUNK_MAX + 1];
    size_t n = f7_junk(junk, beacon, f7_junk_n++);

    for (size_t i = 0; i < n; i++) {
        snprintf(hex + 2 * i, 3, "%02x", junk[i]);
    }
    log_post("N7 t=%u fault F7 junk sf=%u n=%u bytes=%s", (unsigned)t_us, (unsigned)sf,
             (unsigned)n, hex);
    radio_send(junk, n);
}

static void send_beacon(uint32_t t_us, uint32_t sf)
{
    uint8_t payload[7];
    uint8_t frame[QN_MAX_FRAME];
    struct qn_decoded d;
    size_t n;

    qn_put_u32(payload, t_us);
    qn_put_u16(payload + 4, (uint16_t)(sf & 0xFFFFu));
    payload[6] = ack_bitmap & (uint8_t)~nack_bitmap;
    n = qn_frame_build(frame, QN_TYPE_BEACON, 0, (uint8_t)(sf & 0xFFu), payload, sizeof(payload));
    if (n == 0 || !qn_frame_decode(frame, n, &d)) {
        return;
    }
    uint32_t cut = qn_n7_f7_cut(&table, sf);

    if (cut != 0u) {
        log_post("N7 t=%u fault F7 cut sf=%u n=%u", (unsigned)t_us, (unsigned)sf, (unsigned)cut);
        radio_send(frame, cut);
        return;
    }
    log_frame(t_us, true, payload, sizeof(payload), n, &d);
    if (f7_junk_due) {
        f7_junk_due = false;
        send_f7_junk(t_us, sf, frame);
    }
    radio_send(frame, n);
}

/* The first PICK of S4: 6 noise bytes inside slot 4; the PICK's tail is interleaved with
 * them in the hub, so it arrives with a bad CRC and its ACK bit stays 0. */
static void send_f4_noise(uint32_t t_us)
{
    uint8_t noise[NOISE_BYTES];
    uint32_t x = NOISE_SEED;

    for (size_t i = 0; i < NOISE_BYTES; i++) {
        x = x * 1664525u + 1013904223u;
        noise[i] = (uint8_t)(x >> 24);
        if (noise[i] == QN_SYNC) {
            noise[i] = 0x55u;
        }
    }
    log_post("N7 t=%u fault F4 slot=4 reply=noise n=%u bytes=%02x%02x%02x%02x%02x%02x",
             (unsigned)t_us, (unsigned)NOISE_BYTES, noise[0], noise[1], noise[2], noise[3],
             noise[4], noise[5]);
    f4_done = true;
    f4_collided = true;
    radio_send(noise, sizeof(noise));
}

/* ---- receive (RX ISR) ------------------------------------------------------------------ */

static void rx_flush_junk(void)
{
    if (rx_junk_n != 0) {
        log_junk(rx_junk_t_us, rx_junk_n);
    }
    rx_junk_n = 0;
}

static void handle_frame(const uint8_t *frame, size_t n, uint32_t t_us)
{
    struct qn_decoded d;
    uint32_t slot, off;

    if (!qn_frame_decode(frame, n, &d)) {
        log_junk(t_us, n);
        return;
    }
    /* the F4 noise went out while this frame was still being written: the hub interleaves
     * the two senders, so on the channel the frame is not intact (bad CRC) */
    if (f4_collided) {
        f4_collided = false;
        d.crc_ok = false;
    }
    log_frame(t_us, false, frame + 5, d.payload_len, n, &d);
    if (d.type == QN_TYPE_PICK && d.src >= 1u && d.src <= QN_STATIONS) {
        /* every copy counts, the one F4 damaged as well */
        uint32_t lost = qn_n7_f6_nacks(&table, d.src);

        if (pick_copies[d.src]++ < lost || lost == QN_F6_NEVER) {
            nack_bitmap |= (uint8_t)BIT(d.src);
            log_post("N7 t=%u fault F6 nack src=%u seq=%u", (unsigned)t_us, (unsigned)d.src,
                     (unsigned)d.seq);
        }
    }
    if (!d.crc_ok) {
        if (d.src >= 1u && d.src <= QN_STATIONS) {
            nack_bitmap |= (uint8_t)BIT(d.src);
        }
        return;
    }
    if (d.type == QN_TYPE_PICK && d.src == F7_STATION && (table.flags & QN_N7_FLAG_F7) != 0) {
        f7_junk_due = true;
        if (f7_nack_n < qn_n7_f7_nacks(&table)) {
            f7_nack_n++;
            nack_bitmap |= (uint8_t)BIT(F7_STATION);
            log_post("N7 t=%u fault F7 nack src=%u seq=%u", (unsigned)t_us, (unsigned)d.src,
                     (unsigned)d.seq);
        }
    }
    slot_of(t_us, &slot, &off);
    if (d.src >= 1u && d.src <= QN_STATIONS && slot == d.src) {
        ack_bitmap |= (uint8_t)BIT(d.src);
    }
    if (d.type == QN_TYPE_ALERT || d.type == QN_TYPE_CANCEL) {
        log_gateway(t_us, d.type, d.src, d.seq, frame + 5, d.payload_len);
    }
}

/* Feed one received byte; returns true when a frame completed in rx_frame. */
static bool rx_byte(uint8_t byte, uint32_t t_us)
{
    if (!rx_active) {
        if (byte != QN_SYNC) {
            if (rx_junk_n == 0) {
                rx_junk_t_us = t_us;
            }
            rx_junk_n++;
            return false;
        }
        rx_flush_junk();
        rx_active = true;
        rx_len = 1;
        rx_need = 0;
        rx_t_us = t_us;
        rx_frame[0] = byte;
        return false;
    }
    if (rx_len >= QN_MAX_FRAME) {
        log_junk(rx_t_us, rx_len);
        rx_len = 0;
        rx_active = false;
        rx_need = 0;
        return false;
    }
    rx_frame[rx_len++] = byte;
    if (rx_len == 2) {
        size_t len_field = rx_frame[1];

        if (len_field < 3u || len_field + 4u > QN_MAX_FRAME) {
            rx_active = false;
            rx_junk_t_us = rx_t_us;
            rx_junk_n = rx_len;
            rx_len = 0;
            return false;
        }
        rx_need = len_field + 4u;
    }
    return rx_need != 0 && rx_len >= rx_need;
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
        uint32_t t = now_us();
        for (int i = 0; i < got; i++) {
            if (rx_byte(chunk[i], t)) {
                handle_frame(rx_frame, rx_len, rx_t_us);
                rx_len = 0;
                rx_active = false;
                rx_need = 0;
            } else if (!f4_done && (table.flags & QN_N7_FLAG_F4) != 0 && rx_active &&
                       rx_len == 4 && rx_frame[0] == QN_SYNC &&
                       rx_frame[2] == QN_TYPE_PICK && rx_frame[3] == F4_STATION) {
                /* S4's PICK header is in: the noise goes out while the PICK's remaining
                 * bytes are still being written by the station (the hub interleaves them) */
                send_f4_noise(t);
            }
        }
    }
}

/* ---- threads --------------------------------------------------------------------------- */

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

/* Sleep until network time t_us (the 2 kHz tick gives a 500 us step; k_usleep rounds up to
 * the next tick). */
static void sleep_until(uint32_t t_us)
{
    while ((int32_t)(t_us - now_us()) > 0) {
        k_usleep(1);
    }
}

/* One beacon or F5 skip at the superframe boundary sf, flagged in the log at 200 ms * sf. */
static void service_beacon(uint32_t sf)
{
    uint32_t t_us = sf * QN_SUPERFRAME_US;

    if (!f5_done && (table.flags & QN_N7_FLAG_F5) != 0 && t_us >= f5_start_us) {
        f5_left = qn_n7_f5_skips(&table);
        f5_done = true;
    }
    if (f5_left != 0) {
        log_post("N7 t=%u fault F5 skip sf=%u", (unsigned)t_us, (unsigned)sf);
        f5_left--;
    } else {
        send_beacon(t_us, sf);
    }
    /* the bitmap acks the frames of the superframe that just ended, sent or skipped */
    ack_bitmap = 0;
    nack_bitmap = 0;
}

static void ctrl_thread(void *p1, void *p2, void *p3)
{
    uint32_t next_sf = 0;
    uint32_t next_phase_us = (now_us() / PHASE_US) * PHASE_US + PHASE_US;

    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);

    /* sf 0's beacon goes out right after boot (the boot took a few ms, flagged at t=0) */
    if (!idle_only) {
        send_beacon(0, 0);
        ack_bitmap = 0;
        next_sf = 1;
    }
    for (;;) {
        uint32_t t;

        sleep_until(next_phase_us);
        t = now_us();
        next_phase_us = (t / PHASE_US + 1u) * PHASE_US;
        if (idle_only) {
            continue;
        }
        while (t >= next_sf * QN_SUPERFRAME_US) {
            service_beacon(next_sf);
            next_sf++;
        }
    }
}

int main(void)
{
    const volatile uint32_t *rolep = (const volatile uint32_t *)ROLE_WORD_ADDR;
    uint32_t role = *rolep;

    radio = DEVICE_DT_GET(DT_NODELABEL(usart3));
    if (qn_n7_role_has_table(role)) {
        table = qn_n7_table_read();
    } else {
        memset(&table, 0, sizeof(table));
    }
    idle_only = (role & 0xFFu) == ROLE_IDLE;
    /* F5 window start: origin (table in ms) + 3.0 s, in network microseconds */
    f5_start_us = (qn_n7_f5_origin_ms(&table) + QN_F5_DELAY_MS) * 1000u;
    f5_left = 0;
    f5_done = false;
    f4_done = false;
    f4_collided = false;
    f7_junk_due = false;
    f7_junk_n = 0;
    f7_nack_n = 0;
    memset(pick_copies, 0, sizeof(pick_copies));
    ack_bitmap = 0;
    nack_bitmap = 0;

    if (!device_is_ready(radio)) {
        printk("N7 ERR radio\n");
        return 0;
    }
    printk("N7 boot role=0x%x origin_ms=%u f5_origin_ms=%u flags=0x%x nacks=0x%x\n",
           (unsigned)role, (unsigned)table.origin_ms, (unsigned)table.f5_origin_ms,
           (unsigned)table.flags, (unsigned)table.nacks);

    uart_irq_callback_user_data_set(radio, radio_irq, NULL);
    uart_irq_rx_enable(radio);

    k_thread_create(&log_tid, log_stack, K_THREAD_STACK_SIZEOF(log_stack), log_thread, NULL,
                    NULL, NULL, LOG_PRIORITY, 0, K_NO_WAIT);
    k_thread_create(&ctrl_tid, ctrl_stack, K_THREAD_STACK_SIZEOF(ctrl_stack), ctrl_thread,
                    NULL, NULL, NULL, CTRL_PRIORITY, 0, K_NO_WAIT);
    return 0;
}