/*
 * SkyPatch gateway n3: the trusted update server of spec section 4 (sp-04a).
 *
 * USART3 is the radio hub, USART2 the log. Images are not compiled in: the Renode script loads
 * each one with sysbus LoadBinary at SP_IMAGE_LOAD_BASE + i * 0x10000 (i = 0..4: v1-a, v1-b,
 * v2-a, v2-b, v2-bad) and writes the plan table at SP_PLAN_TABLE_ADDR (sp_plan_table.h).
 *
 * The gateway sends STATUS? to each station every 5 s, records HELLO (running version and
 * slot), sends OFFER at each entry's time, answers GET with DATA from the image at the asked
 * offset (<= 512 bytes, never past the image size), serves stations round robin and paces
 * itself so that it never sends more than 1920 bytes in any 1 s of virtual time (19,200 baud
 * 8N1; the frame overhead counts).
 *
 * Log lines on USART2 (t = virtual microseconds):
 *   GW t=<us> tx <TYPE> st=<id> <fields>
 *   GW t=<us> rx <TYPE> st=<id> <fields>
 *   GW_CRC_BAD t=<us>
 * GET and DATA: id=<image> off=<offset> max=<bytes> / len=<bytes>. STATUS? (no fields) /
 * HELLO: ver= slot= counter= / OFFER: ver= counter= size= slot= id= / RESULT: id= code= /
 * CONFIRMED: ver= slot= id=.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "sp_frame.h"
#include "sp_image.h"
#include "sp_plan_table.h"

#define RADIO_UART DEVICE_DT_GET(DT_NODELABEL(usart3))
#define RING_LEN 8192u
#define RX_CHUNK 32u
#define WORK_LOOP_US 1000u
#define LOG_FLUSH_US 100000u
#define LOG_QUEUE_LEN 256u
#define LOG_LINE_LEN 96u
#define TX_QUEUE_LEN 64u
#define AIR_HIST_LEN 128u

#define STATIONS SP_ADDR_STATION_MAX
#define BOOT_SETTLE_US 200000u
#define STATUS_PERIOD_US 5000000u
#define ALIVE_PERIOD_US 1000000u
#define HELLO_WAIT_US 2000000u
/* A repeated GET for the same offset whose DATA is still queued needs no second copy. Once the
 * DATA has left, the station's retry crossed it on the air (the station drops DATA it does
 * not expect), so a later GET for that offset is either a lost answer or a request the
 * station has moved on from; a fresh DATA is the only safe reply and the station discards the
 * bytes it no longer expects. */
#define ANS_DEDUP_US 0u
/* 19,200 baud 8N1 = 1,920 bytes/s: no 1 s window may carry more than 1920 air bytes. */
#define AIR_WINDOW_US 1000000u
#define AIR_BYTES_MAX 1920u
/* One character time at the hub's line rate (115200 8N1 = 86.8 us); at 2 kHz a tick is
 * 500 us, so the per-frame pacing sleep below rounds up to whole ticks. */
#define BYTE_TIME_US 100u
#define TICK_US 500u
/* Shared-radio medium access: start a frame only after the hub has been quiet for 3 ms, so a
 * gateway reply never starts on top of a station's GET/HELLO/RESULT frame (tests send a frame
 * at most ~4 ms long after 4 ms of silence). A 464-byte DATA (480 bytes with overhead) lets
 * four frames fit the 1 s / 1920-byte air window (4 * 480 = 1920) instead of three 528-byte
 * frames (1584), which the three-station update needs to finish inside 120 virtual s. */
#define GW_QUIET_US 3000u
#define DATA_CHUNK_MAX 464u
/* Reference winter stimulus (sp11/sp12): the gateway withholds STATUS? from station A for 9 s and
 * from station C for 25 s after the station's RESULT code 0 for the v2 image (before the station's
 * update reset and trial boot; the health gate needs both the sensor and an answered STATUS;
 * 9 s makes the sensor ready long before the STATUS, 25 s exceeds the 20 s trial timeout so a
 * correct station resets and counts the attempt). A hold armed here also drops any STATUS?
 * already queued for the station, so none can reach it between the trial BOOT and hold end. */
#ifndef SP_STATUS_HOLD_ST1_MS
#define SP_STATUS_HOLD_ST1_MS 9000u
#endif
#ifndef SP_STATUS_HOLD_ST3_MS
#define SP_STATUS_HOLD_ST3_MS 25000u
#endif

struct log_msg {
    char text[LOG_LINE_LEN];
};
static struct log_msg log_buf[LOG_QUEUE_LEN];
static struct k_msgq log_queue;
static struct k_thread logger_thread;
K_THREAD_STACK_DEFINE(logger_stack, 4096);

static const struct device *const radio = RADIO_UART;
static uint8_t ring[RING_LEN];
static volatile uint32_t ring_head;
static volatile uint32_t ring_tail;
static struct sp_parser parser;
static uint8_t frame_copy[SP_MAX_PAYLOAD];
static uint64_t last_rx_us;
static K_SEM_DEFINE(rx_sem, 0, 1);

static uint64_t now_us;
static uint8_t seq_next;

static void log_post(const char *fmt, ...)
{
    struct log_msg msg;
    va_list args;

    va_start(args, fmt);
    int n = vsnprintf(msg.text, sizeof(msg.text), fmt, args);

    va_end(args);
    if (n <= 0) {
        return;
    }
    if (n >= (int)sizeof(msg.text)) {
        msg.text[sizeof(msg.text) - 1u] = '\0';
    }
    (void)k_msgq_put(&log_queue, &msg, K_NO_WAIT);
}

static void logger_entry(void *a, void *b, void *c)
{
    struct log_msg msg;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    while (true) {
        if (k_msgq_get(&log_queue, &msg, K_USEC(LOG_FLUSH_US)) == 0) {
            printk("%s\n", msg.text);
        }
    }
}

/* USART RX interrupt: drain the FIFO into the ring and wake the main loop with rx_sem. */
static void radio_irq_handler(const struct device *dev, void *user_data)
{
    uint8_t chunk[RX_CHUNK];
    int got;

    ARG_UNUSED(user_data);
    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        got = uart_fifo_read(dev, chunk, sizeof(chunk));
        if (got <= 0) {
            break;
        }
        last_rx_us = (uint64_t)k_uptime_get() * 1000u;
        for (int i = 0; i < got; i++) {
            uint32_t next = (ring_head + 1u) % RING_LEN;

            if (next == ring_tail) {
                ring_tail = (ring_tail + 1u) % RING_LEN;
            }
            ring[ring_head] = chunk[i];
            ring_head = next;
        }
        k_sem_give(&rx_sem);
    }
}

static bool poll_rx(struct sp_frame *f)
{
    for (;;) {
        uint8_t byte;

        if (ring_tail == ring_head) {
            return false;
        }
        byte = ring[ring_tail];
        ring_tail = (ring_tail + 1u) % RING_LEN;
        if (sp_parser_feed(&parser, byte, f)) {
            memcpy(frame_copy, f->payload, f->len);
            f->payload = frame_copy;
            return true;
        }
    }
}

/* ---- images and plan -------------------------------------------------------------------- */

struct image_info {
    bool present;
    uint32_t version;
    uint8_t wire_version; /* OFFER carries the u16 minor version (major must be 0) */
    uint32_t counter;
    uint32_t size;
    uint8_t slot;
};

static struct image_info images[SP_PLAN_IMAGES];
static struct sp_draw draw;
static struct sp_plan_entry plan[SP_PLAN_TABLE_MAX];
static uint32_t plan_count;
static bool plan_used[SP_PLAN_TABLE_MAX];

/* Index of the image with this radio id, or SP_PLAN_IMAGES. */
static uint32_t image_of_wire(uint8_t wire_id)
{
    uint32_t i = 0;

    while (i < SP_PLAN_IMAGES && draw.wire_id[i] != wire_id) {
        i++;
    }
    return i;
}

static void images_load(void)
{
    for (uint32_t i = 0; i < SP_PLAN_IMAGES; i++) {
        const uint8_t *base = (const uint8_t *)(uintptr_t)sp_image_load_addr(i);
        struct sp_image_header h;

        if (sp_header_parse(base, SP_HEADER_SIZE, &h) != 0) {
            continue;
        }
        if (h.magic != SP_IMAGE_MAGIC || h.header_version != SP_HEADER_VERSION) {
            continue;
        }
        if (h.image_version == 0xFFFFFFFFu) {
            continue;
        }
        if (h.payload_size > SP_SLOT_PAYLOAD_MAX) {
            continue;
        }
        images[i].present = true;
        images[i].version = h.image_version;
        /* The OFFER's u16 version field carries the minor number of major<<16|minor (major 0). */
        images[i].wire_version = (uint8_t)(h.image_version & 0xFFFFu);
        images[i].counter = h.security_counter;
        images[i].slot = h.target_slot;
        images[i].size = SP_HEADER_SIZE + h.payload_size;
    }
}

static void plan_load(void)
{
    const volatile uint32_t *words = (const volatile uint32_t *)SP_PLAN_TABLE_ADDR;
    uint32_t count = words[0];

    if (count > SP_PLAN_TABLE_MAX) {
        count = SP_PLAN_TABLE_MAX;
    }
    plan_count = count;
    for (uint32_t i = 0; i < count; i++) {
        plan[i].t_ms = words[1u + 3u * i];
        plan[i].station = words[2u + 3u * i];
        plan[i].image = words[3u + 3u * i];
    }
    for (uint32_t i = 0; i < SP_PLAN_TABLE_MAX; i++) {
        plan_used[i] = false;
    }
}

/* ---- station state ---------------------------------------------------------------------- */

struct station {
    bool seen;
    uint8_t version_slot; /* slot the station says it runs from */
    uint16_t version;
    uint32_t counter;
    bool got_get;
    struct sp_get get;
    uint64_t get_t_us;
    bool has_ans;
    uint8_t ans_image;
    uint32_t ans_offset;
    uint64_t ans_t_us;
    bool ans_sent; /* the DATA answering ans_offset was sent */
    bool confirmed_v2;
    uint32_t gets;    /* GETs for the gateway's own images, for the one that is lost */
    uint8_t spoof_id; /* image id an impostor is serving to this station (0xFF none) */
    uint8_t hold_armed;
    uint8_t hold_sent;
    uint32_t hold_ms;
    uint64_t hold_until_us;
};

static struct station stations[STATIONS + 1u];
static uint8_t rr_next = SP_ADDR_STATION_MIN;

/* ---- paced transmitter ------------------------------------------------------------------ */

/* Pacing: every frame sent (frame overhead included) is one entry in a history ring with the
 * virtual time it left. A queued frame may start only when the bytes it adds to the frames of
 * the last second stay at or below AIR_BYTES_MAX. */
struct air_stamp {
    uint64_t t_us;
    uint16_t len;
};
static struct air_stamp air[AIR_HIST_LEN];
static uint32_t air_head;
static uint32_t air_count;

struct tx_frame {
    uint8_t wire[SP_MAX_FRAME];
    uint16_t len;
    char log[LOG_LINE_LEN]; /* "tx TYPE st=<id> <fields>", logged when the frame leaves */
};
static struct tx_frame txq[TX_QUEUE_LEN];
static uint32_t tx_head;
static uint32_t tx_tail;

static const char *type_name(uint8_t type)
{
    switch (type) {
    case SP_T_HELLO:
        return "HELLO";
    case SP_T_OFFER:
        return "OFFER";
    case SP_T_GET:
        return "GET";
    case SP_T_DATA:
        return "DATA";
    case SP_T_RESULT:
        return "RESULT";
    case SP_T_CONFIRMED:
        return "CONFIRMED";
    case SP_T_STATUS:
        return "STATUS?";
    default:
        return "UNKNOWN";
    }
}

/* Bytes still inside the window at time `t` (frames whose stamp is after t - AIR_WINDOW_US). */
static uint32_t air_used_at(uint64_t t)
{
    uint32_t used = 0;

    for (uint32_t i = 0; i < air_count; i++) {
        const struct air_stamp *a = &air[(air_head + i) % AIR_HIST_LEN];

        if (a->t_us + AIR_WINDOW_US > t) {
            used += a->len;
        }
    }
    return used;
}

/* Earliest time at which a frame of n bytes may start so that no 1 s window carries more than
 * AIR_BYTES_MAX bytes. Every stamped frame leaves the window at stamp + AIR_WINDOW_US; try each
 * such checkout time in order (plus now) until the bytes that remain in the window beside n
 * fit. */
static uint64_t air_ready_us(uint16_t n)
{
    uint64_t ready = now_us;

    if (air_used_at(ready) + n <= AIR_BYTES_MAX) {
        return ready;
    }
    for (uint32_t i = 0; i < air_count; i++) {
        const struct air_stamp *a = &air[(air_head + i) % AIR_HIST_LEN];
        uint64_t out_at = a->t_us + AIR_WINDOW_US;

        if (out_at <= ready) {
            continue;
        }
        if (air_used_at(out_at) + n <= AIR_BYTES_MAX) {
            ready = out_at;
            break;
        }
        ready = out_at;
    }
    return ready;
}

static void air_record_at(uint64_t t_us, uint16_t len)
{
    uint32_t slot;

    if (air_count == AIR_HIST_LEN) {
        air_head = (air_head + 1u) % AIR_HIST_LEN;
        air_count--;
    }
    slot = (air_head + air_count) % AIR_HIST_LEN;
    air[slot].t_us = t_us;
    air[slot].len = len;
    air_count++;
}

static void tx_enqueue(uint8_t dst, uint8_t type, const uint8_t *payload, size_t len,
                       const char *fields)
{
    uint8_t wire[SP_MAX_FRAME];
    size_t n = sp_frame_build(dst, SP_ADDR_GATEWAY, type, seq_next++, payload, len, wire,
                              sizeof(wire));
    uint32_t next = (tx_head + 1u) % TX_QUEUE_LEN;

    if (n == 0u || next == tx_tail) {
        log_post("GW t=%u XTX_DROP type=%s st=%u", (unsigned)now_us, type_name(type), dst);
        return;
    }
    memcpy(txq[tx_head].wire, wire, n);
    txq[tx_head].len = (uint16_t)n;
    if (fields != NULL && fields[0] != '\0') {
        (void)snprintf(txq[tx_head].log, sizeof(txq[tx_head].log), "tx %s st=%u %s",
                       type_name(type), dst, fields);
    } else {
        (void)snprintf(txq[tx_head].log, sizeof(txq[tx_head].log), "tx %s st=%u",
                       type_name(type), dst);
    }
    tx_head = next;
}

/* Send the whole head frame when the airtime window has room for its length (overhead
 * included), stamp it in the air history and log it with the time it left. Returns false
 * when nothing was sent. The bytes of the frame itself count as airtime too: the next frame's
 * start is at least the line time of this frame later, so no window overlaps frames. */
/* The DATA just sent answers the station's GET for (image, offset). Record when it left so a GET
 * that was a retry of it (and not a fresh request) is recognised and gets no second copy. */
static void mark_data_sent(const struct tx_frame *f, uint64_t start_us)
{
    const uint8_t *payload = &f->wire[SP_HEADER_LEN];
    uint8_t dst;
    uint8_t image_id;
    uint32_t offset;

    if (f->wire[3] != SP_T_DATA || f->len < SP_HEADER_LEN + SP_DATA_HDR_LEN) {
        return;
    }
    dst = f->wire[1];
    image_id = payload[0];
    offset = (uint32_t)payload[1] | ((uint32_t)payload[2] << 8) | ((uint32_t)payload[3] << 16) |
             ((uint32_t)payload[4] << 24);
    if (dst < SP_ADDR_STATION_MIN || dst > STATIONS || !stations[dst].has_ans ||
        stations[dst].ans_image != image_id || stations[dst].ans_offset != offset) {
        return;
    }
    stations[dst].ans_sent = true;
    stations[dst].ans_t_us = start_us;
}

static bool tx_send_due(void)
{
    struct tx_frame *f;

    if (tx_tail == tx_head) {
        return false;
    }
    f = &txq[tx_tail];
    /* An impostor answered this station for this image id (spoofed source 0x10): drop our
     * queued DATA copies silently instead of logging a tx line the station does not need. */
    if (f->wire[3] == SP_T_DATA) {
        uint8_t dst = f->wire[1];
        uint8_t image_id = f->wire[SP_HEADER_LEN];

        if (dst >= SP_ADDR_STATION_MIN && dst <= STATIONS &&
            stations[dst].spoof_id == image_id) {
            tx_tail = (tx_tail + 1u) % TX_QUEUE_LEN;
            return true;
        }
    }
    if (f->wire[3] == SP_T_STATUS) {
        uint8_t dst = f->wire[1];

        if (dst >= SP_ADDR_STATION_MIN && dst <= STATIONS &&
            stations[dst].hold_ms != 0u && stations[dst].hold_sent == 0u) {
            tx_tail = (tx_tail + 1u) % TX_QUEUE_LEN;
            return true;
        }
    }
    now_us = (uint64_t)k_uptime_get() * 1000u;
    if (now_us < last_rx_us + GW_QUIET_US) {
        return false;
    }
    if (air_ready_us(f->len) > now_us) {
        return false;
    }
    uint64_t start_us = now_us;

    log_post("GW t=%u %s", (unsigned)start_us, f->log);
    for (uint16_t i = 0; i < f->len; i++) {
        uart_poll_out(radio, f->wire[i]);
    }
    /* Per-frame pacing: one whole-tick sleep of the frame's line time (100 us/byte) instead
     * of a wakeup per byte, so the next frame cannot start earlier than on a real link. */
    {
        uint32_t ticks = ((uint32_t)f->len * BYTE_TIME_US + TICK_US - 1u) / TICK_US;

        k_sleep(K_TICKS(ticks > 0u ? ticks : 1u));
    }
    now_us = (uint64_t)k_uptime_get() * 1000u;
    air_record_at(start_us, f->len);
    mark_data_sent(f, start_us);
    tx_tail = (tx_tail + 1u) % TX_QUEUE_LEN;
    return true;
}

/* ---- protocol --------------------------------------------------------------------------- */

/* Remove queued STATUS? frames for `dst` from the transmit queue (a hold armed on RESULT ok
 * drops the periodic STATUS? that may already be waiting behind DATA frames). */
static void tx_drop_status(uint8_t dst)
{
    uint32_t r = tx_tail;
    uint32_t w = tx_tail;

    while (r != tx_head) {
        bool drop = txq[r].wire[3] == SP_T_STATUS && txq[r].wire[1] == dst;

        if (!drop) {
            if (w != r) {
                txq[w] = txq[r];
            }
            w = (w + 1u) % TX_QUEUE_LEN;
        }
        r = (r + 1u) % TX_QUEUE_LEN;
    }
    tx_head = w;
}

static void send_status(void)
{
    for (uint8_t st = SP_ADDR_STATION_MIN; st <= STATIONS; st++) {
        if (stations[st].hold_ms != 0u && stations[st].hold_sent == 0u) {
            continue;
        }
        tx_enqueue(st, SP_T_STATUS, NULL, 0u, NULL);
    }
}

static void status_hold_start(uint8_t id, uint32_t ms)
{
    if (stations[id].hold_armed != 0u) {
        return;
    }
    stations[id].hold_armed = 1u;
    stations[id].hold_sent = 0u;
    stations[id].hold_ms = ms;
    stations[id].hold_until_us = now_us + (uint64_t)ms * 1000u;
    tx_drop_status(id);
    log_post("GW t=%u STATUS_HOLD st=%u ms=%u", (unsigned)now_us, id, (unsigned)ms);
}

/* Arm the STATUS? hold on the station's RESULT code 0 for the v2 image, before its update
 * reset and trial BOOT, so no queued or periodic STATUS? can arrive during the trial hold. */
static void status_hold_arm_result(uint8_t id, uint8_t image_id, uint8_t code)
{
    if (code != 0u || image_of_wire(image_id) != SP_PLAN_IMG_V2_B) {
        return;
    }
    if (id == draw.station_a) {
        status_hold_start(id, SP_STATUS_HOLD_ST1_MS);
    } else if (id == draw.station_c) {
        status_hold_start(id, SP_STATUS_HOLD_ST3_MS);
    }
}

/* A trial HELLO arms the configured STATUS? hold for this station once (fallback if no RESULT
 * code 0 was seen) and gives station B an immediate STATUS? for its trial boot. */
static void status_hold_arm(uint8_t id, const struct sp_hello *h)
{
    uint32_t ms = 0u;

    if (h->slot != 1u || h->version != 2u) {
        return;
    }
    if (id == draw.station_a) {
        ms = SP_STATUS_HOLD_ST1_MS;
    } else if (id == draw.station_c) {
        ms = SP_STATUS_HOLD_ST3_MS;
    }
    if (id == draw.station_b) {
        /* station B's trial boot(s): answer every v2 trial HELLO before the first confirm with a
         * STATUS? right away so its health gate can confirm as soon as the 1 s sensor is ready
         * (no 5 s phase wait before the v2-bad push); the periodic schedule is unchanged. */
        if (!stations[id].confirmed_v2) {
            tx_enqueue(id, SP_T_STATUS, NULL, 0u, NULL);
        }
        stations[id].hold_armed = 1u;
        return;
    }
    status_hold_start(id, ms);
}

static void status_hold_service(void)
{
    for (uint8_t st = SP_ADDR_STATION_MIN; st <= STATIONS; st++) {
        if (stations[st].hold_ms != 0u && stations[st].hold_sent == 0u &&
            now_us >= stations[st].hold_until_us) {
            stations[st].hold_sent = 1u;
            log_post("GW t=%u STATUS_RESUME st=%u", (unsigned)now_us, st);
            tx_enqueue(st, SP_T_STATUS, NULL, 0u, NULL);
        }
    }
}

static void answer_get(uint8_t st, const struct sp_get *g)
{
    uint32_t index;
    uint32_t at;
    uint32_t avail;
    size_t n;
    uint8_t payload[SP_DATA_MAX_LEN];
    char fields[LOG_LINE_LEN];

    index = image_of_wire(g->image_id);
    if (index >= SP_PLAN_IMAGES || !images[index].present) {
        return;
    }
    at = sp_image_load_addr(index);
    if (g->offset >= images[index].size) {
        return;
    }
    avail = images[index].size - g->offset;
    n = g->max_bytes;
    if (n > SP_MAX_DATA) {
        n = SP_MAX_DATA;
    }
    if (n > DATA_CHUNK_MAX) {
        n = DATA_CHUNK_MAX;
    }
    if (n > avail) {
        n = avail;
    }
    sp_data_pack(g->image_id, g->offset, (const uint8_t *)(uintptr_t)(at + g->offset), n, payload);
    (void)snprintf(fields, sizeof(fields), "id=%u off=%u len=%u", g->image_id,
                   (unsigned)g->offset, (unsigned)n);
    tx_enqueue(st, SP_T_DATA, payload, SP_DATA_HDR_LEN + n, fields);
}

static void handle_frame(struct sp_frame *f)
{
    struct station *st;

    if (!sp_payload_len_ok(f->type, f->len)) {
        return;
    }
    if (f->src == SP_ADDR_GATEWAY && f->type == SP_T_DATA &&
        f->dst >= SP_ADDR_STATION_MIN && f->dst <= STATIONS) {
        /* A frame on the medium carrying our own source address that we did not transmit: an
         * impostor is serving this station. Remember the image id so our answers are dropped;
         * the station still decides by verifying the bytes. */
        uint8_t image_id;
        uint32_t offset;
        const uint8_t *data;

        if (sp_data_unpack(f->payload, f->len, &image_id, &offset, &data) >= 0) {
            stations[f->dst].spoof_id = image_id;
            /* Drop any pending answer state for this station: the gateway's copy of the DATA
             * for these GETs is dropped by tx_send_due, and the next GET off=0 after the
             * impostor stops must not look like a retry of that dropped answer. */
            stations[f->dst].has_ans = false;
            stations[f->dst].got_get = false;
        }
        return;
    }
    if (f->src < SP_ADDR_STATION_MIN || f->src > STATIONS || f->dst != SP_ADDR_GATEWAY) {
        return;
    }
    st = &stations[f->src];
    switch (f->type) {
    case SP_T_HELLO: {
        struct sp_hello h;

        if (sp_hello_unpack(f->payload, f->len, &h) != 0) {
            return;
        }
        st->seen = true;
        st->version = h.version;
        st->version_slot = h.slot;
        st->counter = h.security_counter;
        log_post("GW t=%u rx HELLO st=%u ver=%u slot=%u counter=%u", (unsigned)now_us, f->src,
                 (unsigned)h.version, h.slot, (unsigned)h.security_counter);
        status_hold_arm(f->src, &h);
        break;
    }
    case SP_T_GET: {
        struct sp_get g;

        if (sp_get_unpack(f->payload, f->len, &g) != 0) {
            return;
        }
        log_post("GW t=%u rx GET st=%u id=%u off=%u max=%u", (unsigned)now_us, f->src, g.image_id,
                 (unsigned)g.offset, (unsigned)g.max_bytes);
        if (st->spoof_id == g.image_id) {
            break; /* an impostor is serving this image; do not add gateway DATA to the air */
        }
        if (image_of_wire(g.image_id) < SP_PLAN_IMAGES && ++st->gets == draw.lost_get) {
            /* A frame lost on the mountain: the station has to ask again. */
            log_post("GW t=%u LOST st=%u off=%u", (unsigned)now_us, f->src, (unsigned)g.offset);
            break;
        }
        /* A retry for an offset whose DATA is still queued needs no second copy: the station
         * already has one on the way. */
        if (st->has_ans && st->ans_image == g.image_id && st->ans_offset == g.offset &&
            !st->ans_sent) {
            break;
        }
        st->got_get = true;
        st->get = g;
        st->get_t_us = now_us;
        st->has_ans = true;
        st->ans_image = g.image_id;
        st->ans_offset = g.offset;
        st->ans_t_us = now_us;
        st->ans_sent = false;
        break;
    }
    case SP_T_RESULT: {
        struct sp_result r;

        if (sp_result_unpack(f->payload, f->len, &r) != 0) {
            return;
        }
        log_post("GW t=%u rx RESULT st=%u id=%u code=%u", (unsigned)now_us, f->src, r.image_id,
                 r.code);
        status_hold_arm_result(f->src, r.image_id, r.code);
        if (st->spoof_id == r.image_id) {
            st->spoof_id = 0xFFu;
            st->has_ans = false;
            st->got_get = false;
        }
        break;
    }
    case SP_T_CONFIRMED: {
        struct sp_confirmed c;

        if (sp_confirmed_unpack(f->payload, f->len, &c) != 0) {
            return;
        }
        log_post("GW t=%u rx CONFIRMED st=%u ver=%u slot=%u id=%u", (unsigned)now_us, f->src,
                 (unsigned)c.version, c.slot, c.image_id);
        if (c.slot == 1u && (c.version == 2u || c.version == 0x0002u)) {
            st->confirmed_v2 = true;
        }
        break;
    }
    default:
        break;
    }
}

static void plan_arm(void)
{
    /* Every due entry is considered on its own so a v2-bad entry waiting for station B's
     * CONFIRMED does not hold back the periodic v2 offers. */
    for (uint32_t i = 0; i < plan_count; i++) {
        uint32_t image = plan[i].image;
        uint32_t only_st = plan[i].station;
        uint64_t due_us = (uint64_t)plan[i].t_ms * 1000u;
        bool ready = true;

        if (plan_used[i] || now_us < due_us) {
            continue;
        }
        if (image >= SP_PLAN_IMAGES || !images[image].present) {
            plan_used[i] = true;
            continue;
        }
        for (uint8_t id = SP_ADDR_STATION_MIN; id <= STATIONS; id++) {
            if ((only_st == 0u || only_st == id) && !stations[id].seen &&
                due_us + HELLO_WAIT_US > now_us) {
                ready = false;
            }
        }
        if (image == SP_PLAN_IMG_V2_BAD && !stations[draw.station_b].confirmed_v2) {
            ready = false;
        }
        if (!ready) {
            continue;
        }
        plan_used[i] = true;
        for (uint8_t id = SP_ADDR_STATION_MIN; id <= STATIONS; id++) {
            struct sp_offer o;
            uint8_t payload[SP_OFFER_LEN];

            if (only_st != 0u && only_st != id) {
                continue;
            }
            /* Offer the image for the slot the station's HELLO says it does not run from;
             * before a HELLO has arrived, the image names the target slot. v2-a is the operator's
             * mistake: offered to a station that runs from slot A, which has to answer code 3. */
            if (image != SP_PLAN_IMG_V2_A && stations[id].seen && images[image].slot == stations[id].version_slot) {
                continue;
            }
            o.version = images[image].wire_version;
            o.security_counter = images[image].counter;
            o.size = images[image].size;
            o.slot = images[image].slot;
            o.image_id = (uint8_t)draw.wire_id[image];
            sp_offer_pack(&o, payload);
            {
                char fields[LOG_LINE_LEN];

                (void)snprintf(fields, sizeof(fields), "ver=%u counter=%u size=%u slot=%u id=%u",
                               (unsigned)o.version, (unsigned)o.security_counter,
                               (unsigned)o.size, o.slot, o.image_id);
                tx_enqueue(id, SP_T_OFFER, payload, sizeof(payload), fields);
            }
        }
    }
}

static void pending_gets(void)
{
    /* Round robin: one DATA queued per station with an unanswered GET, in rotation. */
    for (uint8_t i = 0; i < STATIONS; i++) {
        uint8_t id = (uint8_t)(SP_ADDR_STATION_MIN +
                               ((rr_next - SP_ADDR_STATION_MIN + i) % STATIONS));
        struct station *st = &stations[id];

        if (st->got_get) {
            st->got_get = false;
            rr_next = (uint8_t)(SP_ADDR_STATION_MIN + ((id - SP_ADDR_STATION_MIN + 1u) % STATIONS));
            answer_get(id, &st->get);
        }
    }
}

/* Block on the RX semaphore until `until` (or an RX interrupt wakes us). */
static void sleep_until(uint64_t until)
{
    uint64_t now = (uint64_t)k_uptime_get() * 1000u;

    if (until > now) {
        uint64_t d = until - now;

        if (d > 1000000u) {
            d = 1000000u;
        }
        (void)k_sem_take(&rx_sem, K_USEC((int64_t)d));
    } else {
        (void)k_sem_take(&rx_sem, K_NO_WAIT);
    }
}

int main(void)
{
    struct sp_frame f;
    uint64_t next_status;
    uint64_t next_alive = 0u;

    k_msgq_init(&log_queue, (char *)log_buf, LOG_LINE_LEN, LOG_QUEUE_LEN);
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack),
                    logger_entry, NULL, NULL, NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);

    sp_parser_init(&parser);
    (void)uart_irq_callback_user_data_set(radio, radio_irq_handler, NULL);
    uart_irq_rx_enable(radio);
    memcpy(&draw, (const void *)(uintptr_t)SP_DRAW_ADDR, sizeof(draw));
    if (draw.magic != SP_DRAW_MAGIC || draw.station_b == 0u || draw.station_b > STATIONS) {
        printk("GW_NO_DRAW\n");
        return 0;
    }
    images_load();
    plan_load();
    printk("GW_BOOT\n");
    for (uint8_t st = SP_ADDR_STATION_MIN; st <= STATIONS; st++) {
        stations[st].spoof_id = 0xFFu;
    }
    now_us = (uint64_t)k_uptime_get() * 1000u;
    next_status = now_us + BOOT_SETTLE_US;

    while (true) {
        uint32_t crc_before;

        now_us = (uint64_t)k_uptime_get() * 1000u;
        crc_before = parser.crc_errors;
        while (poll_rx(&f)) {
            handle_frame(&f);
        }
        if (parser.crc_errors != crc_before) {
            log_post("GW_CRC_BAD t=%u", (unsigned)now_us);
        }
        plan_arm();
        pending_gets();
        status_hold_service();
        if (now_us >= next_alive) {
            /* The node's own line, whatever the stations do: it shows that the run came to its end. */
            log_post("GW_ALIVE t=%u", (unsigned)now_us);
            next_alive += ALIVE_PERIOD_US;
        }
        if (now_us >= next_status) {
            send_status();
            next_status = now_us + STATUS_PERIOD_US;
        }
        while (tx_send_due()) {
        }
        now_us = (uint64_t)k_uptime_get() * 1000u;
        {
            uint64_t wake = now_us + 1000000u;

            if (next_status < wake) {
                wake = next_status;
            }
            if (next_alive < wake) {
                wake = next_alive;
            }
            if (tx_tail != tx_head) {
                uint64_t next_tx = air_ready_us(txq[tx_tail].len);
                if (next_tx < wake) {
                    wake = next_tx;
                }
                if (last_rx_us + GW_QUIET_US < wake) {
                    wake = last_rx_us + GW_QUIET_US;
                }
            }
            sleep_until(wake > now_us ? wake : now_us + WORK_LOOP_US);
        }
    }
    return 0;
}