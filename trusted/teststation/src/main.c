/*
 * SkyPatch test station: a trusted stand-in for a participant's station, used to measure the
 * gateway on the radio (sp-04a). It is not the participant's firmware.
 *
 * Station id comes from the role word at 0x080FC000. The station sends HELLO (v1, slot A,
 * counter 1), accepts any OFFER for the slot it does not run from, GETs the whole image 512
 * bytes at a time (one GET in flight, repeat after 300 ms, abort after three silent repeats),
 * hashes header bytes 0x00..0x1F and the payload with sp_sha256, compares with the header's
 * sha256 field, sends RESULT (0 or 6) and logs "TS t=<us> st=<id> done bytes=<n> sha=<ok|bad>".
 * It writes no flash.
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "sp_frame.h"
#include "sp_image.h"
#include "sp_sha256.h"

#define ROLE_ADDR 0x080FC000u
#define RING_LEN 16384u
#define RX_CHUNK 32u
#define WORK_LOOP_US 250u
#define LOG_FLUSH_US 100000u
#define LOG_QUEUE_LEN 256u
#define LOG_LINE_LEN 128u
#define RETRY_US 300000u
/* The gateway paces at 1,920 bytes/s: a 512-byte DATA can be held up to ~2 s behind the
 * window and the STATUS? frames, so the station keeps repeating every RETRY_US for up to 15
 * repeats (4.5 s) before it aborts. */
#define MAX_SILENT_REPEATS 15u
#define HELLO_PERIOD_US 5000000u
#define HELLO_VERSION 1u /* u16 minor of major<<16|minor; running v1 */
/* One character time at the hub's line rate (115200 8N1 = 86.8 us); sleeps round up to the
 * 10 kHz tick (100 us). */
#define BYTE_TIME_US 100u
#define HELLO_COUNTER 1u
#define STATION_ID_MAX 3u

static const struct device *const radio = DEVICE_DT_GET(DT_NODELABEL(usart3));

static uint8_t ring[RING_LEN];
static volatile uint32_t ring_head;
static volatile uint32_t ring_tail;
static struct sp_parser parser;
static uint8_t frame_copy[SP_MAX_PAYLOAD];

struct log_msg {
    char text[LOG_LINE_LEN];
};
static struct log_msg log_buf[LOG_QUEUE_LEN];
static struct k_msgq log_queue;
static struct k_thread logger_thread;
K_THREAD_STACK_DEFINE(logger_stack, 4096);

static uint8_t self_id;
static uint8_t seq_next;
static uint64_t now_us;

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

/* Drain the USART receive FIFO into the ring from the main loop: under Renode's serial
 * execution an RX interrupt firing while the loop sleeps can preempt the bytes of a frame in
 * flight, so the radio is polled (no USART interrupt is enabled). */
static void radio_drain(void)
{
    uint8_t chunk[RX_CHUNK];
    int got;

    while (uart_irq_update(radio) && uart_irq_rx_ready(radio)) {
        got = uart_fifo_read(radio, chunk, sizeof(chunk));
        if (got <= 0) {
            break;
        }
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

static void send_frame(uint8_t dst, uint8_t type, const uint8_t *payload, size_t len)
{
    uint8_t wire[SP_MAX_FRAME];
    size_t n = sp_frame_build(dst, self_id, type, seq_next++, payload, len, wire, sizeof(wire));

    for (size_t i = 0; i < n; i++) {
        uart_poll_out(radio, wire[i]);
        k_usleep(BYTE_TIME_US);
    }
}

struct session {
    bool active;
    uint8_t image_id;
    uint8_t slot;
    uint32_t version;
    uint32_t size;
    uint32_t offset; /* next offset to request; also the bytes received so far */
    uint64_t last_tx_us;
    uint32_t repeats;
    struct sp_sha256 hash;
    bool hash_started;
    bool payload_seen;
    uint8_t header[SP_HEADER_SIZE];
};

static struct session sess;

static void send_hello(void)
{
    struct sp_hello h = {
        .version = HELLO_VERSION,
        .slot = SP_SLOT_A,
        .reset_reason = 0,
        .boot_count = 1,
        .security_counter = HELLO_COUNTER,
    };
    uint8_t payload[SP_HELLO_LEN];

    sp_hello_pack(&h, payload);
    send_frame(SP_ADDR_GATEWAY, SP_T_HELLO, payload, sizeof(payload));
}

static void send_get(uint32_t offset)
{
    struct sp_get g = {
        .image_id = sess.image_id,
        .offset = offset,
        .max_bytes = SP_MAX_DATA,
    };
    uint8_t payload[SP_GET_LEN];

    sp_get_pack(&g, payload);
    send_frame(SP_ADDR_GATEWAY, SP_T_GET, payload, sizeof(payload));
    log_post("TS t=%u GET id=%u off=%u max=%u", (unsigned)now_us, sess.image_id,
             (unsigned)offset, (unsigned)SP_MAX_DATA);
}

static void send_result(uint8_t code)
{
    struct sp_result r = {
        .image_id = sess.image_id,
        .code = code,
    };
    uint8_t payload[SP_RESULT_LEN];

    sp_result_pack(&r, payload);
    send_frame(SP_ADDR_GATEWAY, SP_T_RESULT, payload, sizeof(payload));
    log_post("TS t=%u RESULT id=%u code=%u", (unsigned)now_us, sess.image_id, code);
}

static void session_start(const struct sp_offer *o)
{
    sess.active = true;
    sess.image_id = o->image_id;
    sess.slot = o->slot;
    sess.version = o->version;
    sess.size = o->size;
    sess.offset = 0;
    sess.repeats = 0;
    sp_sha256_init(&sess.hash);
    sess.hash_started = false;
    sess.payload_seen = false;
    memset(sess.header, 0xFF, sizeof(sess.header));
    log_post("TS t=%u OFFER id=%u ver=%u slot=%u size=%u", (unsigned)now_us, o->image_id,
             (unsigned)o->version, o->slot, (unsigned)o->size);
    send_get(0);
    sess.last_tx_us = now_us;
}

/* Hash header[0..0x1F] and the payload: the bytes that clear the signature check's digest. */
static void hash_chunk(uint32_t offset, const uint8_t *data, size_t len)
{
    uint32_t pos = offset;
    const uint8_t *p = data;
    size_t left = len;

    while (left > 0) {
        if (pos < SP_HEADER_HASHED) {
            size_t take = SP_HEADER_HASHED - pos;

            if (take > left) {
                take = left;
            }
            sp_sha256_update(&sess.hash, p, take);
            pos += (uint32_t)take;
            p += take;
            left -= take;
        } else if (pos < SP_PAYLOAD_OFFSET) {
            size_t skip = SP_PAYLOAD_OFFSET - pos;

            if (skip > left) {
                skip = left;
            }
            pos += (uint32_t)skip;
            p += skip;
            left -= skip;
        } else {
            sess.payload_seen = true;
            sp_sha256_update(&sess.hash, p, left);
            pos += (uint32_t)left;
            left = 0;
        }
    }
}

static void session_complete(void)
{
    uint8_t digest[SP_SHA256_LEN];
    struct sp_image_header h;
    bool ok = false;

    if (sess.hash_started && sess.payload_seen
        && sp_header_parse(sess.header, sizeof(sess.header), &h) == 0) {
        sp_sha256_final(&sess.hash, digest);
        ok = memcmp(digest, h.sha256, SP_HASH_LEN) == 0;
    }
    send_result(ok ? SP_RESULT_OK : SP_RESULT_HASH_MISMATCH);
    log_post("TS t=%u st=%u done bytes=%u sha=%s", (unsigned)now_us, self_id,
             (unsigned)sess.offset, ok ? "ok" : "bad");
    sess.active = false;
}

static void handle_data(const struct sp_frame *f)
{
    uint8_t image_id;
    uint32_t offset;
    const uint8_t *data;
    int n = sp_data_unpack(f->payload, f->len, &image_id, &offset, &data);
    size_t len;

    if (n < 0) {
        return;
    }
    len = (size_t)n;
    if (!sess.active || image_id != sess.image_id || offset != sess.offset) {
        log_post("TS t=%u DATA_DROP id=%u off=%u len=%u", (unsigned)now_us, image_id,
                 (unsigned)offset, (unsigned)len);
        return;
    }
    log_post("TS t=%u DATA id=%u off=%u len=%u c=%u", (unsigned)now_us, image_id,
             (unsigned)offset, (unsigned)len, (unsigned)parser.crc_errors);
    if (offset == 0u) {
        sess.hash_started = true;
    }
    if (offset + len <= SP_HEADER_SIZE) {
        memcpy(&sess.header[offset], data, len);
    }
    if (sess.hash_started) {
        hash_chunk(offset, data, len);
    }
    sess.offset += (uint32_t)len;
    sess.repeats = 0;
    if (sess.offset >= sess.size) {
        session_complete();
        return;
    }
    send_get(sess.offset);
    sess.last_tx_us = now_us;
}

static void handle_offer(const struct sp_frame *f)
{
    struct sp_offer o;

    if (sp_offer_unpack(f->payload, f->len, &o) != 0) {
        return;
    }
    log_post("TS t=%u OFFER_RX id=%u ver=%u slot=%u size=%u", (unsigned)now_us, o.image_id,
             (unsigned)o.version, o.slot, (unsigned)o.size);
    /* The station runs from slot A: accept an offer for slot B only. */
    if (o.slot != SP_SLOT_B || o.size == 0u || o.size > 0x200000u) {
        return;
    }
    if (sess.active && sess.image_id == o.image_id && sess.offset > 0u) {
        return; /* already receiving this image */
    }
    session_start(&o);
}

static void handle_frame(const struct sp_frame *f)
{
    if (f->dst != self_id && f->dst != SP_ADDR_BROADCAST) {
        return;
    }
    switch (f->type) {
    case SP_T_OFFER:
        handle_offer(f);
        break;
    case SP_T_DATA:
        handle_data(f);
        break;
    default:
        break;
    }
}

static void poll_timers(void)
{
    static uint32_t polls;

    polls++;
    if ((polls & 0x3FFFu) == 0u) {
        log_post("TS t=%u POLLS n=%u", (unsigned)now_us, (unsigned)polls);
    }
    if (sess.active && now_us - sess.last_tx_us >= RETRY_US) {
        if (sess.repeats >= MAX_SILENT_REPEATS) {
            log_post("TS t=%u ABORT st=%u bytes=%u", (unsigned)now_us, self_id,
                     (unsigned)sess.offset);
            sess.active = false;
            return;
        }
        sess.repeats++;
        log_post("TS t=%u RETRY off=%u n=%u", (unsigned)now_us, (unsigned)sess.offset,
                 (unsigned)sess.repeats);
        send_get(sess.offset);
        sess.last_tx_us = now_us;
    }
}

int main(void)
{
    struct sp_frame f;
    uint64_t next_hello;
    uint32_t crc_seen = 0;

    k_msgq_init(&log_queue, (char *)log_buf, LOG_LINE_LEN, LOG_QUEUE_LEN);
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack),
                    logger_entry, NULL, NULL, NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);

    self_id = (uint8_t)(*(const volatile uint32_t *)ROLE_ADDR & 0xFFu);
    if (self_id == 0u || self_id > STATION_ID_MAX) {
        self_id = SP_ADDR_STATION_MIN;
    }
    sp_parser_init(&parser);
    /* RX and TX are polled (radio_drain, send_frame): no USART interrupt is enabled. */
    now_us = (uint64_t)k_uptime_get() * 1000u;
    next_hello = now_us + 200000u; /* let the other nodes come up before the first HELLO */
    printk("TS t=%u BOOT st=%u\n", (unsigned)now_us, self_id);

    while (true) {
        k_usleep(WORK_LOOP_US);
        now_us = (uint64_t)k_uptime_get() * 1000u;
        radio_drain();
        while (poll_rx(&f)) {
            handle_frame(&f);
        }
        if (parser.crc_errors != crc_seen) {
            crc_seen = parser.crc_errors;
            log_post("TS t=%u CRC el=%u le=%u ss=%u", (unsigned)now_us, (unsigned)crc_seen,
                     (unsigned)parser.len_errors, (unsigned)parser.sync_skips);
        }
        poll_timers();
        if (now_us >= next_hello) {
            send_hello();
            next_hello = now_us + HELLO_PERIOD_US;
        }
    }
    return 0;
}