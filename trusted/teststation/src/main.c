/*
 * SkyPatch test station: a trusted stand-in for a participant's station, used to measure the
 * gateway on the radio (sp-04a). It is not the participant's firmware.
 *
 * Station id comes from the role word at 0x080FC000. The station sends HELLO (v1, slot A,
 * counter 1), accepts any OFFER for the slot it does not run from, GETs the whole image 512
 * bytes at a time (one GET in flight, repeat after 300 ms, abort after three silent repeats),
 * hashes header bytes 0x00..0x1F and the payload with sp_sha256, compares with the header's
 * sha256 field, sends RESULT (0 or 6) and logs "TS t=<us> st=<id> done bytes=<n> sha=<ok|bad>".
 *
 * For the winter power-cut run (sp06) it writes each received chunk to the inactive slot B
 * (flash offset 0x40000, erased before the first write) and persists a one-word progress
 * marker in reserved sector 3 (0x0C000) after every chunk, so after `machine Reset` it resumes
 * at the last durable offset and re-hashes the slot at the end. It is a stand-in, not the
 * reference bootloader: no signature check, no boot-state journal (sectors 1-2 stay blank),
 * no trial boot, no rollback and no CONFIRMED frame.
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "sp_frame.h"
#include "sp_image.h"
#include "sp_sha256.h"

#define ROLE_ADDR 0x080FC000u
#define FLASH_SLOT_B_OFF 0x40000u /* flash offset of slot B (0x08040000) */
#define FLASH_SLOT_B_SIZE 0x20000u
#define FLASH_PROG_OFF 0x0C000u /* reserved sector 3, 16 KiB: stand-in progress marker */
#define FLASH_PROG_SIZE 0x4000u
#define PROG_MAGIC 0x53505450u /* "SPTP" */
/* The power-cut driver writes the virtual microseconds of the cut into flash sector 4 before
 * `machine Reset`; the fresh boot adds that base to k_uptime_get() so its TS lines stay in
 * the run's virtual timeline while the station's own uptime restarts at 0. */
#define BOOT_TIME_ADDR 0x08010000u
#define BOOT_TIME_MAGIC 0x53504254u /* "SPBT" */
#define RING_LEN 16384u
#define RX_CHUNK 32u
#define WORK_LOOP_US 1000u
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
/* One character time at the hub's line rate (115200 8N1 = 86.8 us); at 2 kHz a tick is
 * 500 us, so the per-frame pacing sleep below rounds up to whole ticks. */
#define BYTE_TIME_US 100u
#define TICK_US 500u
/* Shared-radio medium access: the hub interleaves bytes from two senders that overlap, so a
 * station sends only after the channel has been quiet for QUIET_US (longer than the 4 ms frame
 * silence of spec section 4) and after its turn in an id-ordered round robin. `last_winner` is
 * the station that last transmitted (or the target of the last gateway DATA); the next station
 * in id order gets slot 0. Slots are SLOT_US apart and a station frame is at most 21 bytes
 * (~4 ms at the 100 us byte pace), so one turn fits in a slot without overlapping the next. */
#define QUIET_US 4000u
#define TX_SLOT_US 8000u
#define HELLO_COUNTER 1u
#define STATION_ID_MAX 3u

static const struct device *const radio = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const flash_dev = DEVICE_DT_GET(DT_CHOSEN(zephyr_flash_controller));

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
static uint32_t boot_base_us;
static uint64_t now_us;

static uint64_t abs_now_us(void)
{
    return (uint64_t)boot_base_us + (uint64_t)k_uptime_get() * 1000u;
}
static uint64_t last_rx_us;
static K_SEM_DEFINE(rx_sem, 0, 1);
static uint8_t last_winner; /* 0 before any frame; 1..3 station id */
static uint8_t tx_pending_buf[SP_MAX_FRAME];
static size_t tx_pending_len;
static bool tx_pending;
static uint64_t tx_pending_since;
static bool tx_pending_is_get;
static uint32_t tx_pending_get_off;
static bool boot_completed; /* this boot already sent RESULT/done for a full slot */
static struct {
    uint32_t magic;
    uint32_t image_id;
    uint32_t offset;
    uint32_t crc;
} prog_rec;
static uint8_t tx_pending_is_result;
static uint8_t tx_pending_result_code;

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
        last_rx_us = abs_now_us();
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

/* Queue one frame for the medium-access sender; the main loop transmits it when the channel
 * is quiet and this station's round-robin slot has come. */
static void queue_frame(uint8_t dst, uint8_t type, const uint8_t *payload, size_t len)
{
    size_t n;

    if (tx_pending) {
        if (!tx_pending_is_get && !tx_pending_is_result) {
            tx_pending = false; /* a queued HELLO yields to a protocol answer */
        } else {
            return;
        }
    }
    n = sp_frame_build(dst, self_id, type, seq_next++, payload, len, tx_pending_buf,
                       sizeof(tx_pending_buf));
    if (n == 0u) {
        return;
    }
    tx_pending_len = n;
    tx_pending = true;
    tx_pending_since = abs_now_us();
}

static void tx_maybe_send(void)
{
    uint8_t rank;
    uint64_t base;

    if (!tx_pending) {
        return;
    }
    now_us = abs_now_us();
    base = last_rx_us + QUIET_US;
    if (now_us < base) {
        return;
    }
    if (tx_pending_since > base) {
        base = tx_pending_since;
    }
    rank = (uint8_t)((self_id + 3u - last_winner - 1u) % 3u);
    if (now_us < base + (uint64_t)rank * TX_SLOT_US) {
        return;
    }
    tx_pending = false;
    if (tx_pending_is_get) {
        log_post("TS t=%u GET id=%u off=%u max=%u", (unsigned)now_us, (unsigned)sess.image_id,
                 (unsigned)tx_pending_get_off, (unsigned)SP_MAX_DATA);
        sess.last_tx_us = now_us;
        tx_pending_is_get = false;
    } else if (tx_pending_is_result) {
        log_post("TS t=%u RESULT id=%u code=%u", (unsigned)now_us, (unsigned)sess.image_id,
                 tx_pending_result_code);
        tx_pending_is_result = false;
    }
    for (size_t i = 0; i < tx_pending_len; i++) {
        uart_poll_out(radio, tx_pending_buf[i]);
    }
    {
        uint32_t ticks = ((uint32_t)tx_pending_len * BYTE_TIME_US + TICK_US - 1u) / TICK_US;

        k_sleep(K_TICKS(ticks > 0u ? ticks : 1u));
    }
    last_winner = self_id;
}

static uint32_t prog_crc(uint32_t magic, uint32_t image_id, uint32_t offset)
{
    return magic ^ image_id ^ offset ^ 0xA5A55A5Au;
}

static uint32_t load_progress(uint8_t image_id)
{
    if (flash_read(flash_dev, FLASH_PROG_OFF, &prog_rec, sizeof(prog_rec)) != 0) {
        return 0;
    }
    if (prog_rec.magic != PROG_MAGIC || prog_rec.image_id != image_id ||
        prog_rec.crc != prog_crc(prog_rec.magic, prog_rec.image_id, prog_rec.offset)) {
        return 0;
    }
    return prog_rec.offset;
}

static void save_progress(uint8_t image_id, uint32_t offset, bool log_it)
{
    int rc;

    (void)flash_erase(flash_dev, FLASH_PROG_OFF, FLASH_PROG_SIZE);
    log_post("TS t=%u ERASE st=%u sector=3", (unsigned)now_us, self_id);
    prog_rec.magic = PROG_MAGIC;
    prog_rec.image_id = image_id;
    prog_rec.offset = offset;
    prog_rec.crc = prog_crc(PROG_MAGIC, image_id, offset);
    rc = flash_write(flash_dev, FLASH_PROG_OFF, &prog_rec, sizeof(prog_rec));
    if (rc == 0 && log_it) {
        log_post("TS t=%u PROGRESS st=%u off=%u", (unsigned)now_us, self_id, (unsigned)offset);
    }
}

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
    queue_frame(SP_ADDR_GATEWAY, SP_T_HELLO, payload, sizeof(payload));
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
    tx_pending_is_get = true;
    tx_pending_get_off = offset;
    queue_frame(SP_ADDR_GATEWAY, SP_T_GET, payload, sizeof(payload));
}

static void send_result(uint8_t code)
{
    struct sp_result r = {
        .image_id = sess.image_id,
        .code = code,
    };
    uint8_t payload[SP_RESULT_LEN];

    sp_result_pack(&r, payload);
    tx_pending_is_result = true;
    tx_pending_result_code = code;
    queue_frame(SP_ADDR_GATEWAY, SP_T_RESULT, payload, sizeof(payload));
}

static void session_complete(void);

static void session_start(const struct sp_offer *o)
{
    uint32_t resume;

    sess.active = true;
    sess.image_id = o->image_id;
    sess.slot = o->slot;
    sess.version = o->version;
    sess.size = o->size;
    sess.repeats = 0;
    sp_sha256_init(&sess.hash);
    sess.hash_started = false;
    sess.payload_seen = false;
    memset(sess.header, 0xFF, sizeof(sess.header));
    resume = load_progress(o->image_id);
    if (resume > o->size) {
        resume = 0;
    }
    if (resume == 0u) {
        (void)flash_erase(flash_dev, FLASH_SLOT_B_OFF, FLASH_SLOT_B_SIZE);
        log_post("TS t=%u ERASE st=%u sector=6", (unsigned)now_us, self_id);
        save_progress(o->image_id, 0u, false);
    }
    sess.offset = resume;
    if (sess.offset >= sess.size) {
        session_complete();
        return;
    }
    sess.last_tx_us = now_us;
    send_get(sess.offset);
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

/* Re-hash the whole image from slot B flash (works after a reset resume too): sha256 over
 * header[0..0x1F] || payload, compared with the header's sha256 field. */
static void session_complete(void)
{
    uint8_t digest[SP_SHA256_LEN];
    uint8_t header[SP_HEADER_SIZE];
    uint8_t chunk[512];
    struct sp_sha256 hash;
    struct sp_image_header h;
    uint32_t pos;
    bool ok = false;

    if (flash_read(flash_dev, FLASH_SLOT_B_OFF, header, sizeof(header)) == 0 &&
        sp_header_parse(header, sizeof(header), &h) == 0 &&
        sess.size >= SP_HEADER_SIZE && sess.size - SP_HEADER_SIZE == h.payload_size) {
        sp_sha256_init(&hash);
        sp_sha256_update(&hash, header, SP_HEADER_HASHED);
        pos = SP_PAYLOAD_OFFSET;
        while (pos < sess.size) {
            size_t take = (sess.size - pos) > sizeof(chunk) ? sizeof(chunk) : (sess.size - pos);

            if (flash_read(flash_dev, FLASH_SLOT_B_OFF + pos, chunk, take) != 0) {
                break;
            }
            sp_sha256_update(&hash, chunk, take);
            pos += (uint32_t)take;
        }
        if (pos >= sess.size) {
            sp_sha256_final(&hash, digest);
            ok = memcmp(digest, h.sha256, SP_HASH_LEN) == 0;
        }
    }
    send_result(ok ? SP_RESULT_OK : SP_RESULT_HASH_MISMATCH);
    log_post("TS t=%u st=%u done bytes=%u sha=%s", (unsigned)now_us, self_id,
             (unsigned)sess.offset, ok ? "ok" : "bad");
    sess.active = false;
    boot_completed = true;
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
        return;
    }
    if (offset == 0u) {
        sess.hash_started = true;
    }
    if (offset + len <= SP_HEADER_SIZE) {
        memcpy(&sess.header[offset], data, len);
    }
    if (sess.hash_started) {
        hash_chunk(offset, data, len);
    }
    (void)flash_write(flash_dev, FLASH_SLOT_B_OFF + offset, data, len);
    sess.offset += (uint32_t)len;
    save_progress(image_id, sess.offset, true);
    sess.repeats = 0;
    if (sess.offset >= sess.size) {
        if (tx_pending && tx_pending_is_get) {
            tx_pending = false;
            tx_pending_is_get = false;
        }
        session_complete();
        return;
    }
    /* A retry for the old offset may still be queued; replace it with the next GET. */
    if (tx_pending && tx_pending_is_get) {
        tx_pending = false;
        tx_pending_is_get = false;
    }
    sess.last_tx_us = now_us;
    send_get(sess.offset);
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
    if (!sess.active && boot_completed && load_progress(o.image_id) >= o.size) {
        return; /* this boot already delivered the complete image */
    }
    session_start(&o);
}

static void handle_frame(const struct sp_frame *f)
{
    /* Every station hears the whole hub: track which station last used the channel so the
     * round-robin order rotates (the source of a station frame, or the target of gateway DATA). */
    if (f->src >= SP_ADDR_STATION_MIN && f->src <= STATION_ID_MAX) {
        last_winner = f->src;
    } else if (f->type == SP_T_DATA && f->dst >= SP_ADDR_STATION_MIN &&
               f->dst <= STATION_ID_MAX) {
        last_winner = f->dst;
    }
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
    if (sess.active && !tx_pending && now_us - sess.last_tx_us >= RETRY_US) {
        if (sess.repeats >= MAX_SILENT_REPEATS) {
            log_post("TS t=%u ABORT st=%u bytes=%u", (unsigned)now_us, self_id,
                     (unsigned)sess.offset);
            sess.active = false;
            return;
        }
        sess.repeats++;
        send_get(sess.offset);
        sess.last_tx_us = now_us;
    }
}

int main(void)
{
    struct sp_frame f;
    uint64_t next_hello;

    k_msgq_init(&log_queue, (char *)log_buf, LOG_LINE_LEN, LOG_QUEUE_LEN);
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack),
                    logger_entry, NULL, NULL, NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);

    self_id = (uint8_t)(*(const volatile uint32_t *)ROLE_ADDR & 0xFFu);
    if (self_id == 0u || self_id > STATION_ID_MAX) {
        self_id = SP_ADDR_STATION_MIN;
    }
    sp_parser_init(&parser);
    (void)uart_irq_callback_user_data_set(radio, radio_irq_handler, NULL);
    uart_irq_rx_enable(radio);
    {
        uint32_t magic = *(const volatile uint32_t *)BOOT_TIME_ADDR;
        uint32_t base = *(const volatile uint32_t *)(BOOT_TIME_ADDR + 4u);

        boot_base_us = (magic == BOOT_TIME_MAGIC) ? base : 0u;
    }
    now_us = abs_now_us();
    next_hello = now_us + 300000u; /* let the gateway's boot STATUS? burst finish */
    printk("TS t=%u BOOT st=%u ver=%u slot=0 trial=0 attempts=0 id=0 uptime_us=%u\n",
           (unsigned)now_us, self_id, (unsigned)(0x00010000u),
           (unsigned)k_uptime_get() * 1000u);

    while (true) {
        {
            uint64_t wake = next_hello;

            if (sess.active && !tx_pending) {
                uint64_t retry_at = sess.last_tx_us + RETRY_US;
                if (retry_at < wake) {
                    wake = retry_at;
                }
            }
            if (tx_pending) {
                uint64_t base = last_rx_us + QUIET_US;
                uint8_t rank = (uint8_t)((self_id + 3u - last_winner - 1u) % 3u);
                if (tx_pending_since > base) {
                    base = tx_pending_since;
                }
                uint64_t ready = base + (uint64_t)rank * TX_SLOT_US;
                if (ready < wake) {
                    wake = ready;
                }
            }
            now_us = abs_now_us();
            if (wake > now_us) {
                uint64_t d = wake - now_us;
                if (d > 1000000u) {
                    d = 1000000u;
                }
                (void)k_sem_take(&rx_sem, K_USEC((int64_t)d));
            } else {
                (void)k_sem_take(&rx_sem, K_NO_WAIT);
            }
        }
        now_us = abs_now_us();
        while (poll_rx(&f)) {
            handle_frame(&f);
        }
        poll_timers();
        if (now_us >= next_hello && !tx_pending) {
            send_hello();
            next_hello = now_us + HELLO_PERIOD_US;
        }
        tx_maybe_send();
    }
    return 0;
}