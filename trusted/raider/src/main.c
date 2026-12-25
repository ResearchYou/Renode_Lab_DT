/*
 * SkyPatch raider n4: the attacker on the shared radio (SPEC section 2).
 *
 * Same radio code as the gateway (USART3 interrupt RX ring, frame parser, listen-before-talk,
 * 1920 B/s air window, USART2 log). Its frames carry the gateway's source address 0x10: a
 * station cannot tell a frame on the wire was sent by someone else, only by verifying the
 * bytes the frame carries.
 *
 * Three attacks, triggered by frames heard on the radio (never a fixed second):
 *   forged    when station B sends its first GET for v2, answer every GET with DATA
 *             from the forged image (valid header, wrong signature) before the gateway does;
 *   downgrade once CONFIRMED v2 frames from all three stations were heard, offer a correctly
 *             signed v0 (counter 0) to all three, again every 2 s to each that has not answered
 *             with code 2: a station on trial may answer code 3 or nothing (rule 1);
 *   truncated once all three answered the downgrade with RESULT code 2, offer station C an image
 *             whose OFFER has the size of every other image while its header says 4 bytes more;
 *   counter_minus_one once all three rejected the truncated image, offer the correctly signed
 *             old fleet image v1-a (counter 1, one below the stored counter 2) to all three,
 *             repeated in the same way.
 *
 * Images loaded into the raider's flash by the Renode script:
 *   0x08080000 forged.bin (slot B, valid header, signed with the attacker key)
 *   0x08090000 truncated.bin (a 32,772-byte v2 cut to 32,768 bytes)
 *   0x080A0000 v0-a.bin (correctly signed v0 counter 0 for slot A)
 *   0x080B0000 v1-a.bin (correctly signed v1 counter 1 for slot A)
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
#define LOG_FLUSH_US 50000u
#define LOG_QUEUE_LEN 128u
#define LOG_LINE_LEN 128u
#define TX_QUEUE_LEN 32u
#define AIR_HIST_LEN 64u

#define ROLE_ADDR 0x080FC000u
#define RAID_IMG_FORGED_ADDR 0x08080000u
#define RAID_IMG_TRUNC_ADDR 0x08090000u
#define RAID_IMG_V0_ADDR 0x080A0000u
#define RAID_IMG_V1_ADDR 0x080B0000u
#define RAID_STATIONS 3u
#define RAID_QUIET_US 1000u
#define RAID_BYTE_TIME_US 100u
#define RAID_TICK_US 500u
#define RAID_AIR_WINDOW_US 1000000u
#define RAID_AIR_BYTES_MAX 1920u
#define RAID_DATA_CHUNK 464u
#define RAID_REPEAT_US 2000000u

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

/* ---- loaded images ---------------------------------------------------------------------- */

struct raid_image {
    const uint8_t *base;
    uint32_t size;
    uint32_t version;
    uint32_t counter;
    uint8_t slot;
};

static struct sp_draw draw;
static struct raid_image img_forged;
static struct raid_image img_trunc;
static struct raid_image img_v0;
static struct raid_image img_v1;

static void load_image(uint32_t addr, uint32_t file_size, struct raid_image *out)
{
    const uint8_t *base = (const uint8_t *)(uintptr_t)addr;
    struct sp_image_header h;

    memset(out, 0, sizeof(*out));
    out->base = base;
    if (sp_header_parse(base, SP_HEADER_SIZE, &h) != 0) {
        return;
    }
    out->version = h.image_version;
    out->counter = h.security_counter;
    out->slot = h.target_slot;
    out->size = file_size != 0u ? file_size : SP_HEADER_SIZE + h.payload_size;
}

/* ---- paced transmitter (same air-window rule as the gateway) ---------------------------- */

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
    uint8_t dst;
    uint8_t ftype;
    uint8_t data_id;
    uint32_t data_off;
    char log[LOG_LINE_LEN];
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

static uint32_t air_used_at(uint64_t t)
{
    uint32_t used = 0;

    for (uint32_t i = 0; i < air_count; i++) {
        const struct air_stamp *a = &air[(air_head + i) % AIR_HIST_LEN];

        if (a->t_us + RAID_AIR_WINDOW_US > t) {
            used += a->len;
        }
    }
    return used;
}

static uint64_t air_ready_us(uint16_t n)
{
    uint64_t ready = now_us;

    if (air_used_at(ready) + n <= RAID_AIR_BYTES_MAX) {
        return ready;
    }
    for (uint32_t i = 0; i < air_count; i++) {
        const struct air_stamp *a = &air[(air_head + i) % AIR_HIST_LEN];
        uint64_t out_at = a->t_us + RAID_AIR_WINDOW_US;

        if (out_at <= ready) {
            continue;
        }
        if (air_used_at(out_at) + n <= RAID_AIR_BYTES_MAX) {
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

static bool tx_queued_data(uint8_t dst, uint8_t image_id, uint32_t off)
{
    uint32_t idx = tx_tail;

    while (idx != tx_head) {
        if (txq[idx].dst == dst && txq[idx].ftype == SP_T_DATA &&
            txq[idx].data_id == image_id && txq[idx].data_off == off) {
            return true;
        }
        idx = (idx + 1u) % TX_QUEUE_LEN;
    }
    return false;
}

static void queue_frame(uint8_t dst, uint8_t type, const uint8_t *payload, size_t len,
                        const char *logline, uint8_t data_id, uint32_t data_off)
{
    uint8_t wire[SP_MAX_FRAME];
    size_t n = sp_frame_build(dst, SP_ADDR_GATEWAY, type, seq_next++, payload, len, wire,
                              sizeof(wire));
    uint32_t next = (tx_head + 1u) % TX_QUEUE_LEN;

    if (n == 0u || next == tx_tail) {
        log_post("RAID t=%u XTX_DROP type=%s st=%u", (unsigned)now_us, type_name(type), dst);
        return;
    }
    memcpy(txq[tx_head].wire, wire, n);
    txq[tx_head].len = (uint16_t)n;
    txq[tx_head].dst = dst;
    txq[tx_head].ftype = type;
    txq[tx_head].data_id = data_id;
    txq[tx_head].data_off = data_off;
    (void)snprintf(txq[tx_head].log, sizeof(txq[tx_head].log), "%s", logline);
    tx_head = next;
}

static bool tx_send_due(void)
{
    struct tx_frame *f;

    if (tx_tail == tx_head) {
        return false;
    }
    f = &txq[tx_tail];
    now_us = (uint64_t)k_uptime_get() * 1000u;
    if (now_us < last_rx_us + RAID_QUIET_US) {
        return false;
    }
    if (air_ready_us(f->len) > now_us) {
        return false;
    }
    {
        uint64_t start_us = now_us;
        uint32_t ticks;

        log_post("RAID t=%u %s", (unsigned)start_us, f->log);
        for (uint16_t i = 0; i < f->len; i++) {
            uart_poll_out(radio, f->wire[i]);
        }
        ticks = ((uint32_t)f->len * RAID_BYTE_TIME_US + RAID_TICK_US - 1u) / RAID_TICK_US;
        k_sleep(K_TICKS(ticks > 0u ? ticks : 1u));
        now_us = (uint64_t)k_uptime_get() * 1000u;
        air_record_at(start_us, f->len);
    }
    tx_tail = (tx_tail + 1u) % TX_QUEUE_LEN;
    return true;
}

/* ---- attacks ---------------------------------------------------------------------------- */

static bool forged_started;
static bool forged_done;
static uint8_t confirmed_mask;
static bool downgrade_sent;
static uint8_t downgrade_mask;
static bool truncated_sent;
static bool truncated_done;
static bool minus_one_sent;
static uint8_t minus_one_mask;
static uint64_t downgrade_at; /* when the old release is next offered to those still to answer */
static uint64_t minus_one_at;

static void queue_offer(uint8_t st, uint8_t id, const struct raid_image *img, uint32_t size,
                        const char *tag)
{
    struct sp_offer o;
    uint8_t payload[SP_OFFER_LEN];
    char line[LOG_LINE_LEN];

    memset(&o, 0, sizeof(o));
    o.version = (uint16_t)(img->version & 0xFFFFu);
    o.security_counter = img->counter;
    o.size = size;
    o.slot = img->slot;
    o.image_id = id;
    sp_offer_pack(&o, payload);
    (void)snprintf(line, sizeof(line),
                   "tx OFFER st=%u ver=%u counter=%u size=%u slot=%u id=%u tag=%s", st,
                   (unsigned)o.version, (unsigned)o.security_counter, (unsigned)o.size, o.slot,
                   o.image_id, tag);
    queue_frame(st, SP_T_OFFER, payload, sizeof(payload), line, 0u, 0u);
}

static void queue_data(uint8_t st, uint8_t id, uint32_t off, uint16_t max_bytes,
                       const struct raid_image *img, const char *tag)
{
    uint32_t avail;
    size_t n;
    uint8_t payload[SP_DATA_MAX_LEN];
    char line[LOG_LINE_LEN];

    if (off >= img->size) {
        return;
    }
    if (tx_queued_data(st, id, off)) {
        return;
    }
    avail = img->size - off;
    n = max_bytes;
    if (n > SP_MAX_DATA) {
        n = SP_MAX_DATA;
    }
    if (n > RAID_DATA_CHUNK) {
        n = RAID_DATA_CHUNK;
    }
    if (n > avail) {
        n = avail;
    }
    sp_data_pack(id, off, img->base + off, n, payload);
    (void)snprintf(line, sizeof(line), "tx DATA st=%u id=%u off=%u len=%u tag=%s", st, id,
                   (unsigned)off, (unsigned)n, tag);
    queue_frame(st, SP_T_DATA, payload, SP_DATA_HDR_LEN + n, line, id, off);
}

/* Offer an old release to every station that has not yet answered it with code 2. */
static void offer_old(uint8_t id, const struct raid_image *img, uint8_t answered, uint64_t *next)
{
    for (uint8_t st = 1u; st <= RAID_STATIONS; st++) {
        if ((answered & (1u << (st - 1u))) == 0u) {
            queue_offer(st, id, img, img->size, "downgrade");
        }
    }
    *next = now_us + RAID_REPEAT_US;
}

static void repeat_old_offers(void)
{
    if (downgrade_sent && downgrade_mask != 0x07u && now_us >= downgrade_at) {
        offer_old(draw.id_downgrade, &img_v0, downgrade_mask, &downgrade_at);
    }
    if (minus_one_sent && minus_one_mask != 0x07u && now_us >= minus_one_at) {
        offer_old(draw.id_minus_one, &img_v1, minus_one_mask, &minus_one_at);
    }
}

static void handle_frame(struct sp_frame *f)
{
    if (!sp_payload_len_ok(f->type, f->len)) {
        return;
    }
    if (f->src == SP_ADDR_GATEWAY) {
        return;
    }
    if (f->src < SP_ADDR_STATION_MIN || f->src > RAID_STATIONS) {
        return;
    }
    switch (f->type) {
    case SP_T_GET: {
        struct sp_get g;

        if (f->dst != SP_ADDR_GATEWAY || sp_get_unpack(f->payload, f->len, &g) != 0) {
            return;
        }
        if (f->src == draw.station_b && g.image_id == draw.wire_id[SP_PLAN_IMG_V2_B] && !forged_done) {
            if (!forged_started && g.offset == 0u) {
                forged_started = true;
                log_post("RAID t=%u trigger forged st=%u id=%u size=%u", (unsigned)now_us, f->src,
                         g.image_id, (unsigned)img_forged.size);
            }
            if (forged_started) {
                queue_data(f->src, g.image_id, g.offset, g.max_bytes, &img_forged, "forged");
            }
        } else if (f->src == draw.station_c && truncated_sent && !truncated_done &&
                   g.image_id == draw.id_truncated) {
            queue_data(f->src, g.image_id, g.offset, g.max_bytes, &img_trunc, "truncated");
        }
        break;
    }
    case SP_T_RESULT: {
        struct sp_result r;

        if (f->dst != SP_ADDR_GATEWAY || sp_result_unpack(f->payload, f->len, &r) != 0) {
            return;
        }
        if (f->src == draw.station_b && r.image_id == draw.wire_id[SP_PLAN_IMG_V2_B] &&
            r.code == SP_RESULT_BAD_SIGNATURE) {
            forged_done = true;
            log_post("RAID t=%u rx RESULT st=%u id=%u code=%u (forged rejected)",
                     (unsigned)now_us, f->src, r.image_id, r.code);
        }
        if (r.image_id == draw.id_downgrade && r.code == SP_RESULT_DOWNGRADE) {
            downgrade_mask |= (uint8_t)(1u << (f->src - 1u));
            log_post("RAID t=%u rx RESULT st=%u id=%u code=%u", (unsigned)now_us, f->src,
                     r.image_id, r.code);
            if (downgrade_mask == 0x07u && downgrade_sent && !truncated_sent) {
                truncated_sent = true;
                log_post("RAID t=%u trigger truncated st=%u id=%u size=%u",
                         (unsigned)now_us, (unsigned)draw.station_c, (unsigned)draw.id_truncated, (unsigned)draw.truncated_size);
                queue_offer((uint8_t)draw.station_c, draw.id_truncated, &img_trunc, draw.truncated_size, "truncated");
            }
        }
        if (f->src == draw.station_c && r.image_id == draw.id_truncated && r.code == SP_RESULT_TRUNCATED) {
            truncated_done = true;
            log_post("RAID t=%u rx RESULT st=%u id=%u code=%u (truncated rejected)",
                     (unsigned)now_us, f->src, r.image_id, r.code);
            if (downgrade_sent && !minus_one_sent) {
                minus_one_sent = true;
                log_post("RAID t=%u trigger counter_minus_one st=1,2,3 id=%u counter=%u",
                         (unsigned)now_us, (unsigned)draw.id_minus_one, (unsigned)img_v1.counter);
                offer_old(draw.id_minus_one, &img_v1, minus_one_mask, &minus_one_at);
            }
        }
        if (r.image_id == draw.id_minus_one && r.code == SP_RESULT_DOWNGRADE) {
            minus_one_mask |= (uint8_t)(1u << (f->src - 1u));
            log_post("RAID t=%u rx RESULT st=%u id=%u code=%u (counter_minus_one rejected)",
                     (unsigned)now_us, f->src, r.image_id, r.code);
        }
        break;
    }
    case SP_T_CONFIRMED: {
        struct sp_confirmed c;

        if (f->dst != SP_ADDR_GATEWAY || sp_confirmed_unpack(f->payload, f->len, &c) != 0) {
            return;
        }
        if (c.version == 2u && c.slot == 1u) {
            confirmed_mask |= (uint8_t)(1u << (f->src - 1u));
            if (confirmed_mask == 0x07u && !downgrade_sent) {
                downgrade_sent = true;
                log_post("RAID t=%u trigger downgrade st=1,2,3 id=%u counter=%u",
                         (unsigned)now_us, (unsigned)draw.id_downgrade, (unsigned)img_v0.counter);
                offer_old(draw.id_downgrade, &img_v0, downgrade_mask, &downgrade_at);
            }
        }
        break;
    }
    default:
        break;
    }
}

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
    uint32_t role;
    uint64_t next_alive = 0u;

    k_msgq_init(&log_queue, (char *)log_buf, LOG_LINE_LEN, LOG_QUEUE_LEN);
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack),
                    logger_entry, NULL, NULL, NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);

    sp_parser_init(&parser);
    (void)uart_irq_callback_user_data_set(radio, radio_irq_handler, NULL);
    uart_irq_rx_enable(radio);
    memcpy(&draw, (const void *)(uintptr_t)SP_DRAW_ADDR, sizeof(draw));
    if (draw.magic != SP_DRAW_MAGIC) {
        printk("RAID_NO_DRAW\n");
        return 0;
    }
    role = *(const volatile uint32_t *)(uintptr_t)ROLE_ADDR;
    load_image(RAID_IMG_FORGED_ADDR, 0u, &img_forged);
    load_image(RAID_IMG_TRUNC_ADDR, draw.truncated_size, &img_trunc);
    load_image(RAID_IMG_V0_ADDR, 0u, &img_v0);
    load_image(RAID_IMG_V1_ADDR, 0u, &img_v1);
    now_us = (uint64_t)k_uptime_get() * 1000u;
    log_post("RAID t=%u BOOT role=%u forged=%u/%u trunc=%u/%u v0=%u/%u v1=%u/%u",
             (unsigned)now_us, (unsigned)role, (unsigned)img_forged.size,
             (unsigned)img_forged.version, (unsigned)img_trunc.size,
             (unsigned)img_trunc.version, (unsigned)img_v0.size, (unsigned)img_v0.version,
             (unsigned)img_v1.size, (unsigned)img_v1.version);

    while (true) {
        now_us = (uint64_t)k_uptime_get() * 1000u;
        if (now_us >= next_alive) {
            log_post("RAID_ALIVE t=%u", (unsigned)now_us);
            next_alive += 1000000u;
        }
        while (poll_rx(&f)) {
            handle_frame(&f);
        }
        repeat_old_offers();
        while (tx_send_due()) {
        }
        now_us = (uint64_t)k_uptime_get() * 1000u;
        {
            uint64_t wake = next_alive;

            if (tx_tail != tx_head) {
                uint64_t next_tx = air_ready_us(txq[tx_tail].len);
                uint64_t quiet = last_rx_us + RAID_QUIET_US;

                if (next_tx > quiet) {
                    quiet = next_tx;
                }
                if (quiet < wake) {
                    wake = quiet;
                }
            }
            sleep_until(wake > now_us ? wake : now_us + 500u);
        }
    }
    return 0;
}
