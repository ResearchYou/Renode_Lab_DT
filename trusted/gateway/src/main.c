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
#define WORK_LOOP_US 250u
#define LOG_FLUSH_US 100000u
#define LOG_QUEUE_LEN 256u
#define LOG_LINE_LEN 96u
#define TX_QUEUE_LEN 64u
#define AIR_HIST_LEN 128u

#define STATIONS SP_ADDR_STATION_MAX
#define BOOT_SETTLE_US 200000u
#define STATUS_PERIOD_US 5000000u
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
/* One character time at the hub's line rate (115200 8N1 = 86.8 us); sleeps round up to the
 * 10 kHz tick (100 us). */
#define BYTE_TIME_US 100u
/* Shared-radio medium access: start a frame only after the hub has been quiet for 3 ms, so a
 * gateway reply never starts on top of a station's GET/HELLO/RESULT frame (tests send a frame
 * at most ~4 ms long after 4 ms of silence). A 464-byte DATA (480 bytes with overhead) lets
 * four frames fit the 1 s / 1920-byte air window (4 * 480 = 1920) instead of three 528-byte
 * frames (1584), which the three-station update needs to finish inside 120 virtual s. */
#define GW_QUIET_US 3000u
#define DATA_CHUNK_MAX 464u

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

/* Drain the USART receive FIFO into the ring. Called from the main loop (polled RX, no RX
 * interrupt): under Renode's serial execution an interrupt that fires while the loop sleeps
 * can preempt the bytes of a frame in flight; polled reads keep every byte in arrival order.
 * Bytes are dropped only if the main loop falls this far behind, which the pacing prevents. */
static void radio_drain(void)
{
    uint8_t chunk[RX_CHUNK];
    int got;

    while (uart_irq_update(radio) && uart_irq_rx_ready(radio)) {
        got = uart_fifo_read(radio, chunk, sizeof(chunk));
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
static struct sp_plan_entry plan[SP_PLAN_TABLE_MAX];
static uint32_t plan_count;
static uint32_t plan_next;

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
    plan_next = 0;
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
        /* The emulated USART does not pace writes at the line rate; a byte time of gap lets
         * the receiving station's ISR drain its one-byte register before the next byte. */
        k_usleep(BYTE_TIME_US);
    }
    now_us = (uint64_t)k_uptime_get() * 1000u;
    air_record_at(start_us, f->len);
    mark_data_sent(f, start_us);
    tx_tail = (tx_tail + 1u) % TX_QUEUE_LEN;
    return true;
}

/* ---- protocol --------------------------------------------------------------------------- */

static void send_status(void)
{
    for (uint8_t st = SP_ADDR_STATION_MIN; st <= STATIONS; st++) {
        tx_enqueue(st, SP_T_STATUS, NULL, 0u, NULL);
    }
}

static void answer_get(uint8_t st, const struct sp_get *g)
{
    uint32_t at;
    uint32_t avail;
    size_t n;
    uint8_t payload[SP_DATA_MAX_LEN];
    char fields[LOG_LINE_LEN];

    if (g->image_id >= SP_PLAN_IMAGES || !images[g->image_id].present) {
        return;
    }
    at = sp_image_load_addr(g->image_id);
    if (g->offset >= images[g->image_id].size) {
        return;
    }
    avail = images[g->image_id].size - g->offset;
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
        break;
    }
    case SP_T_GET: {
        struct sp_get g;

        if (sp_get_unpack(f->payload, f->len, &g) != 0) {
            return;
        }
        log_post("GW t=%u rx GET st=%u id=%u off=%u max=%u", (unsigned)now_us, f->src, g.image_id,
                 (unsigned)g.offset, (unsigned)g.max_bytes);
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
        break;
    }
    case SP_T_CONFIRMED: {
        struct sp_confirmed c;

        if (sp_confirmed_unpack(f->payload, f->len, &c) != 0) {
            return;
        }
        log_post("GW t=%u rx CONFIRMED st=%u ver=%u slot=%u id=%u", (unsigned)now_us, f->src,
                 (unsigned)c.version, c.slot, c.image_id);
        break;
    }
    default:
        break;
    }
}

static void plan_arm(void)
{
    /* Due entries wait until the station's HELLO is in, so the offer goes to the slot the
     * station does not run from; a station that never says HELLO gets the image's own slot. */
    while (plan_next < plan_count && now_us >= (uint64_t)plan[plan_next].t_ms * 1000u) {
        uint32_t image = plan[plan_next].image;
        uint32_t only_st = plan[plan_next].station;
        bool ready = true;

        if (image < SP_PLAN_IMAGES && images[image].present) {
            for (uint8_t id = SP_ADDR_STATION_MIN; id <= STATIONS; id++) {
                if ((only_st == 0u || only_st == id) && !stations[id].seen &&
                    (uint64_t)plan[plan_next].t_ms * 1000u + HELLO_WAIT_US > now_us) {
                    ready = false;
                }
            }
        }
        if (!ready) {
            break;
        }
        plan_next++;
        if (image >= SP_PLAN_IMAGES || !images[image].present) {
            continue;
        }
        for (uint8_t id = SP_ADDR_STATION_MIN; id <= STATIONS; id++) {
            struct sp_offer o;
            uint8_t payload[SP_OFFER_LEN];

            if (only_st != 0u && only_st != id) {
                continue;
            }
            /* Offer v2 for the slot the station's HELLO says it does not run from; before a
             * HELLO has arrived, the image names the target slot. */
            if (stations[id].seen && images[image].slot == stations[id].version_slot) {
                continue;
            }
            o.version = images[image].wire_version;
            o.security_counter = images[image].counter;
            o.size = images[image].size;
            o.slot = images[image].slot;
            o.image_id = (uint8_t)image;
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

/* Wait until `until` or WORK_LOOP_US, whichever is first. The loop keeps draining the radio
 * while it waits (a frame being received can take 5 ms; a 1 s air window can hold the next
 * DATA for seconds), so a GET that arrives while the transmitter is paced is read as it comes
 * in, not left in the FIFO until the next frame starts. */
static void sleep_until(uint64_t until)
{
    uint64_t now = (uint64_t)k_uptime_get() * 1000u;

    if (until > now) {
        uint64_t d = until - now;

        if (d > WORK_LOOP_US) {
            d = WORK_LOOP_US;
        }
        k_usleep((int32_t)d);
        radio_drain();
    }
}

int main(void)
{
    struct sp_frame f;
    uint64_t next_status;

    k_msgq_init(&log_queue, (char *)log_buf, LOG_LINE_LEN, LOG_QUEUE_LEN);
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack),
                    logger_entry, NULL, NULL, NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);

    sp_parser_init(&parser);
    /* RX is polled with uart_fifo_read (radio_drain) and TX with uart_poll_out: no USART
     * interrupt is enabled, so neither direction can preempt the other mid-frame. */
    images_load();
    plan_load();
    now_us = (uint64_t)k_uptime_get() * 1000u;
    next_status = now_us + BOOT_SETTLE_US;

    while (true) {
        uint32_t crc_before;

        now_us = (uint64_t)k_uptime_get() * 1000u;
        crc_before = parser.crc_errors;
        radio_drain();
        while (poll_rx(&f)) {
            handle_frame(&f);
        }
        if (parser.crc_errors != crc_before) {
            log_post("GW_CRC_BAD t=%u", (unsigned)now_us);
        }
        plan_arm();
        pending_gets();
        if (now_us >= next_status) {
            send_status();
            next_status = now_us + STATUS_PERIOD_US;
        }
        while (tx_send_due()) {
        }
        now_us = (uint64_t)k_uptime_get() * 1000u;
        if (tx_tail != tx_head) {
            uint64_t next_tx = air_ready_us(txq[tx_tail].len);
            static uint64_t last_dbg;

            if (now_us - last_dbg >= 500000u) {
                last_dbg = now_us;
                log_post("GW_DBG t=%u q=%u cnt=%u used=%u next=%u", (unsigned)now_us,
                         (unsigned)((tx_head + TX_QUEUE_LEN - tx_tail) % TX_QUEUE_LEN),
                         (unsigned)air_count, (unsigned)air_used_at(now_us),
                         (unsigned)next_tx);
            }
            sleep_until(next_tx > now_us ? next_tx : now_us + WORK_LOOP_US);
        } else {
            sleep_until(now_us + WORK_LOOP_US);
        }
    }
    return 0;
}