/*
 * HALO bus controller (node n1, trusted).
 *
 * The SYNC timer fires every 10 ms from t = 0.1 s and only gives a semaphore. The high
 * priority sync thread builds the SYNC frame, stamps it and writes it to USART3. The USART3
 * interrupt handler parses the HK frames that come back; the logger thread prints them with
 * the evidence line the checks read. The line formats come from docs/SCENARIO.md section 7
 * and must not change.
 *
 * Science and the rest of the flight plan: the plan thread sleeps until each stamp of plan.c
 * and writes the SCI, CMD (CAL, PARAM_SET, NOP, DUMP_LOG, TRACE) frames to USART1. The USART1
 * interrupt handler hands a complete SCI_OUT payload, ACK, LOG or TRACE to a slot or a queue
 * and the logger decodes it, checks it and prints the evidence line.
 *
 * The evidence log is a single ring of bytes written by the producer (IRQ or thread) and drained
 * by the logger: a line that does not fit is counted in ev_dropped and printed as HALO_EV drops
 * at the end, so a lost line can never go unnoticed.
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>
#include <stdarg.h>

#include "halo_frame.h"
#include "halo_msgs.h"
#include "halo_params.h"
#include "halo_rice.h"
#include "halo_science.h"
#include "plan.h"

#define SYNC_PERIOD_US 10000u
#define SYNC_PERIOD_MS 10u
#define SYNC_FIRST_DELAY_US 100000u /* first SYNC at t = 0.1 s */
#define LAST_FRAME 990u             /* sent at t = 9.99 s */

#define RING_LEN 64u
/* Evidence ring: every line the logger prints, reads and writes, as bytes. 16 KB holds far
 * more than the few KB the producers can queue between two logger wake-ups, so no line is
 * dropped (a line that did not fit would be counted in drops and printed as HALO_EV drops). */
#define EV_RING_LEN 16384u
#define EV_LINE_MAX 1536u /* the longest evidence line: the 64-event trace is 64 x 17 bytes */

#define SYNC_THREAD_PRIO 2
#define PLAN_THREAD_PRIO 5 /* between the sync thread and the logger */
#define LOGGER_THREAD_PRIO 8
#define CLOCK_THREAD_PRIO 3
#define SYNC_THREAD_STACK 1024
#define PLAN_THREAD_STACK 4096
#define LOGGER_THREAD_STACK 8192 /* handle_reply's event list plus ev_put's line buffer */
#define CLOCK_THREAD_STACK 1024
#define MAIN_WAIT_MS 20u
#define END_POLL_MS 5u /* main checks the frame counter this often */

#define CLOCK_COUNTER_HZ 168u /* k_cycle_get_32() rolls over after 25.5 s; never reached here */
#define CLOCK_MARKS_MS_COUNT 2u

#define RUN_END_WAIT_MS 11000u /* main gives up here if the last frame never arrives */
/* The end line leaves 20 ms after the last SYNC (9.99 s), at 10.01 s: the HK of that SYNC is due
 * in 2 ms, the last SCI_OUT was due at 9.3 s and the last ACK at 9.56 s. The run is 10.6 s long,
 * because this clock loses ticks while sci_isr reads a long burst.
 * The validator reads the counters on this line and voids a run that has no end line. */
#define DRAIN_MS 20u

#define EVIDENCE_BUF 256u /* the sci-out line with every number at its longest */

/* SCI_OUT pool: two slots, the reply stream and the decoder never share one. */
#define POOL_SLOTS 2u
#define SCI_Q_LEN 4u
#define LINK_HDR 4u  /* sync, type, len_lo, len_hi */
#define LINK_BUF_MAX HALO_MAX_PAYLOAD /* a longer length field is an error */
#define REPLY_Q_LEN 16u /* ACK, LOG and TRACE frames waiting for the logger */

/* USART1 of the STM32F407: status and data registers, for the handler's drain loop. */
#define LINK_SR ((volatile uint32_t *)(0x40011000u + 0x00u))
#define LINK_DR ((volatile uint32_t *)(0x40011000u + 0x04u))
#define SR_RXNE (1u << 5) /* SR: receive data register not empty */
#define SR_TXE (1u << 7)  /* SR: transmit data register empty */

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const link_uart = DEVICE_DT_GET(DT_NODELABEL(usart1));
static const struct device *const log_uart = DEVICE_DT_GET(DT_NODELABEL(usart2));

/* Every object is defined before the threads that use it exist. */
static struct k_timer sync_timer;
K_SEM_DEFINE(sync_tick, 0, 1);
K_SEM_DEFINE(hk_tick, 0, 1); /* poked by the logger's producers to wake it */
K_SEM_DEFINE(plan_go, 0, 1); /* the plan thread starts once the link is set up */
K_MUTEX_DEFINE(ev_lock);     /* the evidence ring: producer appends, logger drains */

static struct halo_parser rx_parser;
static uint32_t hk_bad;     /* HK frames that did not unpack */
static uint32_t orphan_dropped; /* other good frames the bus parser does not know */

/* Evidence ring: the logger drains ev_ring[ev_head..ev_tail); producers append at ev_tail. */
static char ev_ring[EV_RING_LEN];
static size_t ev_head;
static size_t ev_tail;
static uint32_t ev_dropped;
static uint32_t ev_bytes; /* bytes formatted into the ring, for the end line */
static uint32_t ev_peak;  /* highest ring fill in bytes, printed with the drops line */

struct ring_slot {
    uint16_t frame; /* 0 = free */
    uint32_t t_us;
};
static struct ring_slot sent[RING_LEN]; /* send stamp of each of the last RING_LEN SYNCs */

static uint32_t sci_t_us[PLAN_BLOCK_COUNT];    /* plan stamps, built at boot */
static uint32_t sci_sent_us[PLAN_BLOCK_COUNT]; /* send time of each block */
/* Every CMD the BC sends takes one slot: the burst (ids 1..PLAN_CMD_COUNT), the CAL commands
 * (PLAN_CMD_COUNT + 1 ..), then the DUMP_LOG and TRACE requests. */
#define CMD_SLOTS (PLAN_CMD_COUNT + PLAN_CAL_COUNT + PLAN_DUMP_LOG_COUNT + 1u)

static uint32_t cal_t_us[PLAN_CAL_COUNT];
static uint32_t cmd_t_us[PLAN_CMD_COUNT];
static struct plan_cmd plan_cmds[PLAN_CMD_COUNT];
static uint32_t dump_t_us[PLAN_DUMP_LOG_COUNT];
static uint32_t trace_t_us;
static uint32_t cmd_sent_us[CMD_SLOTS]; /* send time of each CMD, for the ACK latency */
static uint16_t cmd_want_crc[CMD_SLOTS]; /* BC table CRC after this CMD, what its ACK must carry */
static uint32_t link_drops;                  /* a complete frame with no free queue or slot */
static uint32_t link_crc_errors;             /* USART1 transport counters for the end line */
static uint32_t link_len_errors;
static uint32_t link_sync_skips;
static uint32_t reply_format_errors; /* ACK, LOG or TRACE payload that did not unpack */

/* A reply frame (ACK, LOG, TRACE) the USART1 handler hands to the logger. */
struct reply_ev {
    uint8_t type;
    uint16_t len;
    uint32_t t_us;
    uint8_t payload[HALO_TRACE_MAX_LEN];
};
K_MSGQ_DEFINE(reply_q, sizeof(struct reply_ev), REPLY_Q_LEN, 4);

/* Reader state of the USART1 frame reader: sync, type, len, payload, CRC. A SCI_OUT payload
 * goes byte by byte into a pool slot, so a lost byte is caught by the CRC. Any other frame is
 * a reply (ACK, LOG, TRACE) and goes into reply_ev. It never prints and never decodes. */
enum { W_OFF = 0, W_TYPE, W_LEN_LO, W_LEN_HI, W_BODY, W_CRC, W_CRC_LO };
static struct {
    uint8_t head[LINK_HDR]; /* sync, type, len_lo, len_hi */
    size_t have;            /* payload bytes stored */
    uint16_t crc;
    size_t len;
    uint8_t state;
    uint8_t type;
    struct sci_slot *slot; /* NULL: no free slot or not a SCI_OUT, the frame is read and thrown away */
    struct reply_ev *reply; /* non-NULL while a reply frame is being read */
} link;

/* Slot header: the block number for the send timestamp, and where the payload sits. The slot
 * key comes first in the slot, so the handler never unpacks the payload header. */
struct sci_key {
    uint16_t block;
    uint16_t pad;
    uint32_t coded; /* coded bytes in the slot, the payload minus its header */
};

#define SCI_HDR_LEN (LINK_HDR + sizeof(struct sci_key)) /* slot key plus the frame header */

/* A pool slot is free while busy is clear. */
struct sci_slot {
    bool busy;
    uint16_t have; /* payload bytes stored, at most the frame length */
    uint8_t buf[SCI_HDR_LEN + HALO_MAX_PAYLOAD];
};
static struct sci_slot sci_pool[POOL_SLOTS];
K_MSGQ_DEFINE(sci_q, sizeof(size_t), SCI_Q_LEN, 4); /* pool index of each complete frame */
static struct reply_ev reply_slot; /* the one reply frame being read, filled by the handler */

/* Only HK lines carry a frame; the others use frame 0. */
struct log_ev {
    uint8_t kind; /* 0 sync, 1 hk, 2 clock, 3 end, 4 plan, 5 sci-sent */
    uint16_t frame;
    uint32_t t_us;
    struct halo_hk hk;
};
K_MSGQ_DEFINE(log_q, sizeof(struct log_ev), 1024u, 4); /* HK, SYNC, clock, plan lines: one per frame */

static uint32_t frames_sent;
static uint32_t hk_received;
static uint16_t next_frame = 1u;
static bool stop_sending;
static bool run_logged; /* the end line has been formatted */
static bool drops_logged; /* the HALO_EV drops line has been formatted */

static uint32_t params[HALO_PARAMS_COUNT]; /* the BC's copy of the FC parameter table */
static uint32_t cal[HALO_PARAMS_COUNT];    /* the BC's copy of the FC calibration table */

static int16_t sci_want[HALO_BLOCK_SAMPLES]; /* regenerated block, logger only */
static int16_t sci_got[HALO_SCI_MAX];        /* decoded block, logger only */

static uint32_t now_us(void)
{
    return k_cycle_get_32() / CLOCK_COUNTER_HZ;
}

static void ring_put(uint16_t frame, uint32_t t_us)
{
    sent[frame % RING_LEN].frame = frame;
    sent[frame % RING_LEN].t_us = t_us;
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

/* Append one formatted evidence line to the ring; the logger prints it. */
static void ev_put(const char *fmt, ...)
{
    char buf[EV_LINE_MAX];
    va_list ap;
    int n;
    size_t len;
    size_t used;
    size_t pos;

    va_start(ap, fmt);
    n = vsnprintk(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    if (n <= 0) {
        return;
    }
    len = (size_t)n < sizeof(buf) ? (size_t)n : sizeof(buf) - 1u;
    k_mutex_lock(&ev_lock, K_FOREVER);
    used = ev_tail >= ev_head ? ev_tail - ev_head : EV_RING_LEN - ev_head + ev_tail;
    if (EV_RING_LEN - used < len) {
        ev_dropped++;
        k_mutex_unlock(&ev_lock);
        return;
    }
    if (used + len > ev_peak) {
        ev_peak = (uint32_t)(used + len);
    }
    pos = ev_tail;
    for (size_t i = 0; i < len; i++) {
        ev_ring[pos] = buf[i];
        pos = (pos + 1u) % EV_RING_LEN;
    }
    ev_tail = pos;
    ev_bytes += (uint32_t)len;
    k_mutex_unlock(&ev_lock);
}

static void drain_replies(void);

/* Print every complete line the producers have put in the ring. Only the logger calls it. */
static void ev_drain(void)
{
    char buf[EV_LINE_MAX];
    size_t start;
    size_t end;
    size_t len;

    for (;;) {
        k_mutex_lock(&ev_lock, K_FOREVER);
        start = ev_head;
        end = ev_tail;
        len = 0;
        while (start != end && ev_ring[start] != '\n' && len < sizeof(buf)) {
            buf[len++] = ev_ring[start];
            start = (start + 1u) % EV_RING_LEN;
        }
        if (start == end || ev_ring[start] != '\n') {
            k_mutex_unlock(&ev_lock);
            break; /* no complete line yet */
        }
        start = (start + 1u) % EV_RING_LEN;
        if (len < sizeof(buf)) {
            buf[len++] = '\n';
        }
        ev_head = start;
        k_mutex_unlock(&ev_lock);
        for (size_t i = 0; i < len; i++) {
            uart_poll_out(log_uart, buf[i]);
        }
        /* A dense command burst produces replies faster than the log UART prints lines;
         * keep moving them into the evidence ring between printed lines. */
        drain_replies();
    }
}

static bool check_one(void);

/* The count of evidence lines the ring had no room for, printed once at the end of the run. */
static void print_drops_once(void)
{
    if (!drops_logged) {
        drops_logged = true;
        ev_put("HALO_EV t=%u drops n=%u peak=%u\n", now_us(), ev_dropped, ev_peak);
    }
}

/* One reply frame from the USART1 handler: print its evidence line. */
static void handle_reply(const struct reply_ev *r)
{
    if (r->type == HALO_T_ACK) {
        struct halo_ack a = {.id = 0u, .status = 0u, .param_crc = 0u};
        uint32_t t_sent_cmd;
        uint16_t want;

        if (halo_ack_unpack(r->payload, r->len, &a) != 0) {
            reply_format_errors++;
            return;
        }
        /* The want CRC and the send stamp are the ones recorded when the BC sent that CMD, so a
         * later CMD that the plan thread already applied cannot move them under the check. */
        if (a.id >= 1u && a.id <= CMD_SLOTS) {
            t_sent_cmd = cmd_sent_us[a.id - 1u];
            want = cmd_want_crc[a.id - 1u];
        } else {
            t_sent_cmd = 0u;
            want = 0u;
        }
        ev_put("HALO_EV t=%u ack id=%u status=%u crc=%04x want=%04x t_us=%u\n", r->t_us, a.id,
               a.status, a.param_crc, want, t_sent_cmd);
        return;
    }
    if (r->type == HALO_T_LOG) {
        struct halo_log_hdr h = {.part = 0u, .last = 0u};
        /* The text is the participant's: it goes into the evidence as hex, never as characters,
         * so no byte of it can end the line and start a made-up evidence line. */
        char hex[2u * HALO_LOG_TEXT_MAX + 1u];
        size_t text_len;

        if (r->len <= HALO_LOG_HDR_LEN || r->len > HALO_LOG_HDR_LEN + HALO_LOG_TEXT_MAX ||
            halo_log_hdr_unpack(r->payload, HALO_LOG_HDR_LEN, &h) != 0) {
            reply_format_errors++;
            return;
        }
        text_len = r->len - HALO_LOG_HDR_LEN;
        for (size_t i = 0; i < text_len; i++) {
            snprintk(&hex[2u * i], 3u, "%02x", r->payload[HALO_LOG_HDR_LEN + i]);
        }
        hex[2u * text_len] = '\0';
        ev_put("HALO_EV t=%u log part=%u last=%u len=%u t_us=%u text=%s\n", r->t_us, h.part,
               h.last ? 1u : 0u, (unsigned)text_len, r->t_us, hex);
        return;
    }
    if (r->type == HALO_T_TRACE) {
        struct halo_trace tr = {.count = 0u};
        char events[EV_LINE_MAX - 80u]; /* 64 events of 8 hex bytes: 64 x 17 - 1 bytes */
        size_t pos = 0;

        if (halo_trace_unpack(r->payload, r->len, &tr) != 0) {
            reply_format_errors++;
            return;
        }
        for (size_t i = 0; i < tr.count; i++) {
            const uint8_t *raw = r->payload + 1u + i * HALO_TRACE_EVENT_LEN;
            int n = snprintk(events + pos, sizeof(events) - pos, "%s%02x%02x%02x%02x%02x%02x%02x%02x",
                             i == 0u ? "" : " ", raw[0], raw[1], raw[2], raw[3], raw[4], raw[5],
                             raw[6], raw[7]);

            if (n < 0 || (size_t)n >= sizeof(events) - pos) {
                reply_format_errors++;
                return;
            }
            pos += (size_t)n;
        }
        ev_put("HALO_EV t=%u trace count=%u t_us=%u ev=%s\n", r->t_us, tr.count, r->t_us, events);
        return;
    }
}

static void drain_replies(void)
{
    for (;;) {
        struct reply_ev r;

        if (k_msgq_get(&reply_q, &r, K_NO_WAIT) != 0) {
            break;
        }
        handle_reply(&r);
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
                ev_put("HALO_EV t=%u sync frame=%u\n", ev.t_us, ev.frame);
                continue;
            }
            if (ev.kind == 2u) {
                ev_put("HALO_EV t=%u clock\n", ev.t_us);
                continue;
            }
            if (ev.kind == 4u) {
                ev_put("HALO_EV t=%u plan sci=%u cmds=%u\n", ev.t_us, PLAN_BLOCK_COUNT,
                       PLAN_CMD_COUNT);
                continue;
            }
            if (ev.kind == 5u) {
                ev_put("HALO_EV t=%u sci-sent block=%u\n", ev.t_us, ev.frame);
                continue;
            }
            if (ev.kind == 3u) {
                ev_put("HALO_EV t=%u end frames=%u hk=%u crc_errors=%u len_errors=%u "
                       "sync_skips=%u link_crc_errors=%u link_len_errors=%u "
                       "link_sync_skips=%u link_drops=%u reply_errors=%u hk_bad=%u ev_bytes=%u\n",
                       ev.t_us, frames_sent, hk_received + hk_bad, rx_parser.crc_errors,
                       rx_parser.len_errors, rx_parser.sync_skips, link_crc_errors, link_len_errors,
                       link_sync_skips, link_drops, reply_format_errors, hk_bad, ev_bytes);
                run_logged = true;
                print_drops_once();
                continue;
            }
            if (t_sent(ev.frame) == 0u) {
                ev_put("HALO_EV t=%u hk-orphan frame=%u\n", ev.t_us, ev.frame);
                continue;
            }
            hk_received++;
            ev_put("HALO_EV t=%u hk frame=%u lat=%u seq=%u mt=%u p=%u tc=%d chk=%s backlog=%u "
                   "cmds=%u pcrc=%04x\n",
                   ev.t_us, ev.frame, ev.t_us - t_sent(ev.frame), ev.hk.meteo_seq,
                   ev.hk.meteo_t_ms, ev.hk.pressure_pa, ev.hk.temp_cdeg,
                   halo_meteo_chk(ev.hk.meteo_seq, ev.hk.meteo_t_ms, ev.hk.pressure_pa,
                                  ev.hk.temp_cdeg) == ev.hk.meteo_chk ? "ok" : "bad",
                   ev.hk.tlm_backlog, ev.hk.cmd_count, ev.hk.param_crc);
        }
        drain_replies();
        while (check_one()) {
        }
        ev_drain();
    }
}

/* One queued SCI_OUT: header, Rice decode of all samples and a sample-by-sample comparison
 * against the regenerated block. Returns false when the queue is empty. */
static bool check_one(void)
{
    size_t idx;
    struct sci_slot *slot;
    struct sci_key key;
    struct halo_sci_out_hdr hdr = {.block = 0u, .n = 0u, .nbits = 0u};
    const uint8_t *body;
    size_t coded;
    uint16_t block;
    uint32_t t_done;
    uint32_t t_sent_block;
    int rc = 0;
    bool ok;

    if (k_msgq_get(&sci_q, &idx, K_NO_WAIT) != 0) {
        return false;
    }
    slot = &sci_pool[idx];
    memcpy(&key, slot->buf, sizeof(key));
    t_done = now_us(); /* not in the handler */
    body = slot->buf + SCI_HDR_LEN;
    coded = key.coded;
    if (halo_sci_out_hdr_unpack(body, HALO_SCI_OUT_HDR_LEN, &hdr) != 0) {
        rc = HALO_RICE_ERR_LEN;
    } else {
        rc = halo_rice_decode_block(body + HALO_SCI_OUT_HDR_LEN, coded, hdr.nbits, hdr.n, sci_got,
                                    HALO_SCI_MAX);
    }
    ok = rc == 0;
    if (ok) {
        halo_science_block(hdr.block, sci_want);
        for (size_t i = 0; i < HALO_BLOCK_SAMPLES && ok; i++) {
            ok = sci_got[i] == sci_want[i];
        }
    }
    /* The slot is done: free it before the print so the handler can start the next frame. */
    block = key.block; /* a number outside the plan is printed as it came, with lat=0 */
    t_sent_block = block < PLAN_BLOCK_COUNT ? sci_sent_us[block] : t_done;
    slot->busy = false;
    ev_put("HALO_EV t=%u sci-out block=%u lat=%u nbits=%u bytes=%u ok=%d err=%d\n", t_done, block,
           t_done - t_sent_block, (unsigned)hdr.nbits, (unsigned)coded, ok ? 1 : 0, rc);
    return true;
}

static void drop_link_slot(void)
{
    if (link.slot != NULL) {
        link.slot->busy = false;
        link.slot = NULL;
    }
    link.reply = NULL;
}

/* A free slot, or NULL and one drop: the payload is read and thrown away. */
static struct sci_slot *take_slot(void)
{
    for (size_t i = 0; i < POOL_SLOTS; i++) {
        if (!sci_pool[i].busy) {
            sci_pool[i].busy = true;
            return &sci_pool[i];
        }
    }
    link_drops++;
    return NULL;
}

/* Start reading the payload of the frame whose header just arrived. A SCI_OUT gets a pool slot;
 * an ACK, LOG or TRACE gets the reply slot. Anything else is counted and skipped. */
static void link_start(void)
{
    if (link.type == HALO_T_SCI_OUT) {
        link.slot = take_slot();
        if (link.slot == NULL) {
            link.state = W_CRC;
            return;
        }
        if (link.len > LINK_BUF_MAX || link.len < HALO_SCI_OUT_HDR_LEN) {
            link_len_errors++;
            drop_link_slot();
            link.state = W_CRC;
            return;
        }
        memcpy(link.slot->buf, link.head, LINK_HDR);
        link.slot->have = 0;
        link.state = W_BODY;
        return;
    }
    if ((link.type == HALO_T_ACK && link.len == HALO_ACK_LEN) ||
        (link.type == HALO_T_LOG && link.len > HALO_LOG_HDR_LEN &&
         link.len <= HALO_LOG_HDR_LEN + HALO_LOG_TEXT_MAX) ||
        (link.type == HALO_T_TRACE && link.len >= 1u && link.len <= HALO_TRACE_MAX_LEN)) {
        link.reply = &reply_slot;
        link.reply->type = link.type;
        link.reply->len = (uint16_t)link.len;
        link.reply->t_us = now_us();
        link.reply->payload[0] = 0u;
        link.have = 0; /* payload bytes stored in the reply slot so far */
        link.state = W_BODY;
        return;
    }
    link_len_errors++;
    link.state = W_CRC;
}

/* Every byte goes through the CRC, then the payload into the slot. The CRC byte is the caller's
 * job (link_end), so W_CRC is the last state here to store anything. */
static void link_byte(uint8_t byte)
{
    if (link.state == W_OFF) {
        if (byte != HALO_SYNC) {
            link_sync_skips++;
            return;
        }
        link.head[0] = byte;
        link.have = 1;
        link.slot = NULL;
        link.reply = NULL;
        link.crc = HALO_CRC_INIT; /* the CRC covers type, len and payload */
        link.state = W_TYPE;
        return;
    }
    link.crc = halo_crc16_update(link.crc, byte);
    switch (link.state) {
    case W_OFF: /* handled above */
        break;
    case W_TYPE:
        link.head[1] = byte;
        link.type = byte;
        link.have = 0; /* payload bytes stored so far */
        link.state = W_LEN_LO;
        break;
    case W_LEN_LO:
        link.head[2] = byte;
        link.state = W_LEN_HI;
        break;
    case W_LEN_HI:
        link.head[3] = byte;
        link.len = (size_t)link.head[2] | (size_t)byte << 8;
        link_start();
        break;
    case W_BODY:
        if (link.slot != NULL) {
            if (link.slot->have < link.len) {
                link.slot->buf[SCI_HDR_LEN + link.slot->have++] = byte;
            }
            if (link.slot->have >= link.len) {
                link.state = W_CRC;
            }
        } else if (link.reply != NULL) {
            if (link.have < link.len && link.have < sizeof(link.reply->payload)) {
                link.reply->payload[link.have] = byte;
            }
            link.have++;
            if (link.have >= link.len) {
                link.state = W_CRC;
            }
        } else if (++link.have >= link.len) {
            link.state = W_CRC;
        }
        break;
    default: /* W_CRC: the byte was already folded in, nothing left to store */
        break;
    }
}

/* The byte after the payload: the CRC-16 with init 0xFFFF ends in 0 on good data. Returns true
 * when the frame was dropped, so the caller may rescan this byte if it is a sync byte; a good
 * frame's CRC byte is data, even when it is 0xA5, and must not open the next frame. */
static bool link_end(uint8_t byte)
{
    struct sci_key *key;
    size_t idx;

    link.crc = halo_crc16_update(link.crc, byte);
    if (link.state == W_CRC) {
        link.state = W_CRC_LO; /* the CRC has two bytes, high then low */
        return false;
    }
    if (link.crc != 0u) {
        link_crc_errors++;
        drop_link_slot();
        link.state = W_OFF;
        return true;
    }
    if (link.slot != NULL) {
        /* The slot key comes first in the slot, so the payload header is never unpacked here. */
        key = (struct sci_key *)link.slot->buf;
        key->block =
            (uint16_t)(link.slot->buf[SCI_HDR_LEN] | link.slot->buf[SCI_HDR_LEN + 1u] << 8);
        key->coded = (uint32_t)(link.len - HALO_SCI_OUT_HDR_LEN);
        idx = (size_t)(link.slot - sci_pool);
        link.slot = NULL; /* the slot belongs to the logger now, a later CRC cannot free it */
        link.state = W_OFF;
        if (k_msgq_put(&sci_q, &idx, K_NO_WAIT) != 0) {
            sci_pool[idx].busy = false;
            link_drops++;
        }
        return false;
    }
    if (link.reply != NULL) {
        /* The queue copies the struct, so the ISR stack only holds reply_slot's static copy. */
        link.reply = NULL;
        link.state = W_OFF;
        if (k_msgq_put(&reply_q, &reply_slot, K_NO_WAIT) != 0) {
            link_drops++;
        }
        /* Wake the logger for every reply: with a dense command burst (3 ACKs per 500 us)
         * waiting for the next 10 ms SYNC/HK tick overflows the 16-entry reply queue. */
        k_sem_give(&hk_tick);
        return false;
    }
    link.state = W_OFF; /* a bad length or an unknown type whose CRC was checked */
    return false;
}

/* Interrupt-driven TX: uart_poll_out spins on TXE for every byte, and the hub takes 4 us per
 * byte, so a 1034 byte SCI would hold the CPU for the whole transfer. */
static uint8_t tx_frame[HALO_OVERHEAD + HALO_SCI_LEN];
static size_t tx_len;
static size_t tx_pos;
K_SEM_DEFINE(tx_done, 0, 1);

static void sci_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);
    /* The driver queries cost a register read each; with one interrupt per byte on both lines
     * they would double the work of the handler. */
    if (tx_len != 0u && uart_irq_update(dev) && (*LINK_SR & SR_TXE) != 0u) {
        while (tx_pos < tx_len && (*LINK_SR & SR_TXE) != 0u) {
            *LINK_DR = tx_frame[tx_pos++];
        }
        if (tx_pos >= tx_len) {
            tx_len = 0u; /* the frame is out: a later RX interrupt must not signal tx_done again */
            uart_irq_tx_disable(dev);
            k_sem_give(&tx_done);
        }
    }
    if ((*LINK_SR & SR_RXNE) == 0u) {
        return;
    }
    /* Drain through the registers: uart_fifo_read() takes a kernel spinlock for every byte and
     * a SCI_OUT arrives as thousands of back-to-back bytes, so the driver API falls behind. */
    do {
        uint8_t byte = (uint8_t)*LINK_DR;

        if (link.state == W_CRC || link.state == W_CRC_LO) {
            if (link_end(byte) && byte == HALO_SYNC) {
                link_byte(byte);
            }
        } else {
            link_byte(byte);
        }
    } while ((*LINK_SR & SR_RXNE) != 0u);
}

/* Send one frame on USART1 with the interrupt-driven path; falls back to polling after 50 ms. */
static void link_send(uint8_t type, const uint8_t *payload, size_t len)
{
    size_t built = halo_frame_build(type, payload, len, tx_frame, sizeof(tx_frame));
    unsigned int key;

    if (built == 0u) {
        return;
    }
    /* sci_isr() also runs for received bytes and sends as soon as tx_len is set, so the whole
     * hand-over is one step for it: a reply byte arriving in between cannot find a new length
     * with the old position, or send the frame before TX is enabled and leave TX on. */
    key = irq_lock();
    k_sem_reset(&tx_done);
    tx_pos = 0;
    tx_len = built;
    uart_irq_tx_enable(link_uart);
    irq_unlock(key);
    if (k_sem_take(&tx_done, K_MSEC(50)) != 0) {
        size_t pos;

        key = irq_lock(); /* fallback: the poll path; the handler has nothing left to send */
        uart_irq_tx_disable(link_uart);
        pos = tx_len != 0u ? tx_pos : built;
        tx_len = 0u;
        irq_unlock(key);
        for (; pos < built; pos++) {
            uart_poll_out(link_uart, tx_frame[pos]);
        }
    }
    k_sem_reset(&tx_done);
}

static void send_sci(uint16_t b)
{
    static int16_t x[HALO_SCI_N];
    static uint8_t sci_raw[HALO_SCI_LEN];
    struct halo_sci_hdr m = {.block = b, .n = HALO_SCI_MAX};

    halo_sci_hdr_pack(&m, sci_raw);
    halo_science_block(b, x);
    memcpy(sci_raw + HALO_SCI_HDR_LEN, x, sizeof(x));
    link_send(HALO_T_SCI, sci_raw, HALO_SCI_LEN);
}

/* One CMD frame: the BC logs the request, then sends it. A PARAM_SET updates the BC's parameter
 * table and a CAL its calibration table before the frame leaves, so cmd_want_crc is what its
 * ACK may carry. */
static void send_one_cmd(uint32_t slot, uint8_t op, uint32_t arg)
{
    struct halo_cmd m = {.id = (uint16_t)(slot + 1u), .op = op, .arg = arg};
    uint8_t payload[HALO_CMD_LEN];

    static uint16_t cached_crc;
    static bool cached_valid;

    if (op == HALO_OP_PARAM_SET) {
        halo_params_set(params, arg);
        cached_valid = false;
    } else if (op == HALO_OP_CAL) {
        halo_cal_table((int32_t)arg, cal);
        cached_valid = false;
    }
    if (!cached_valid) {
        cached_crc = halo_params_crc(params, cal);
        cached_valid = true;
    }
    cmd_sent_us[slot] = now_us();
    cmd_want_crc[slot] = cached_crc;
    ev_put("HALO_EV t=%u cmd id=%u op=%u arg=%08x t_us=%u\n", cmd_sent_us[slot], m.id, m.op, m.arg,
           cmd_sent_us[slot]);
    halo_cmd_pack(&m, payload);
    link_send(HALO_T_CMD, payload, sizeof(payload));
}

/* One numbered command: PARAM_SET takes its index from the plan and the value
 * (id * 2654435761) & 0xFFFFFF; CAL carries
 * its ground-pressure correction in arg. */
static void send_cmd(uint32_t slot)
{
    struct halo_cmd c = {.id = (uint16_t)(slot + 1u), .op = plan_cmds[slot].op, .arg = 0u};

    if (c.op == HALO_OP_PARAM_SET) {
        c.arg = (uint32_t)plan_cmds[slot].index << 24 | (c.id * PLAN_PARAM_HASH & 0xFFFFFFu);
    } else if (c.op == HALO_OP_CAL) {
        c.arg = (uint32_t)plan_cal_correction(c.id);
    }
    send_one_cmd(slot, c.op, c.arg);
}

/* A DUMP_LOG or TRACE request: its own req line (the uplink check reads the cmd line too). */
static void send_req(uint8_t op, uint32_t slot)
{
    send_one_cmd(slot, op, 0u);
    ev_put("HALO_EV t=%u req op=%u t_us=%u\n", cmd_sent_us[slot], op, cmd_sent_us[slot]);
}

/* The plan thread: sleep until each stamp of plan.c and send what is due, SCI and the rest of
 * the plan in time order. A stamp's event runs after every event with an earlier stamp. */
static void plan_thread(void *p1, void *p2, void *p3)
{
    size_t b = 0;
    size_t cal = 0;
    size_t cmd = 0;
    size_t dump = 0;
    bool trace_done = false;

    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    k_sem_take(&plan_go, K_FOREVER);
    while (b < PLAN_BLOCK_COUNT || cal < PLAN_CAL_COUNT || cmd < PLAN_CMD_COUNT ||
           dump < PLAN_DUMP_LOG_COUNT || !trace_done) {
        uint32_t next = 0xFFFFFFFFu;
        uint8_t what = 0u; /* 1 SCI, 2 CAL, 3 CMD burst, 4 DUMP_LOG, 5 TRACE */
        size_t slot = 0;

        if (b < PLAN_BLOCK_COUNT && sci_t_us[b] < next) {
            next = sci_t_us[b];
            what = 1u;
            slot = b;
        }
        if (cal < PLAN_CAL_COUNT && cal_t_us[cal] < next) {
            next = cal_t_us[cal];
            what = 2u;
            slot = cal;
        }
        if (cmd < PLAN_CMD_COUNT && cmd_t_us[cmd] < next) {
            next = cmd_t_us[cmd];
            what = 3u;
            slot = cmd;
        }
        if (dump < PLAN_DUMP_LOG_COUNT && dump_t_us[dump] < next) {
            next = dump_t_us[dump];
            what = 4u;
            slot = dump;
        }
        if (!trace_done && trace_t_us < next) {
            next = trace_t_us;
            what = 5u;
            slot = 0;
        }
        if ((int32_t)(next - now_us()) > 0) {
            k_sleep(K_TIMEOUT_ABS_US(next));
        }
        if (what == 1u) {
            struct log_ev ev = {.kind = 5u, .frame = (uint16_t)b};

            ev.t_us = now_us();
            sci_sent_us[b] = ev.t_us;
            k_msgq_put(&log_q, &ev, K_NO_WAIT);
            k_sem_give(&hk_tick);
            send_sci((uint16_t)b);
            b++;
        } else if (what == 2u) {
            uint16_t id = (uint16_t)(PLAN_CMD_COUNT + (uint32_t)slot + 1u);

            send_one_cmd(PLAN_CMD_COUNT + (uint32_t)slot, HALO_OP_CAL,
                         (uint32_t)plan_cal_correction(id));
            cal++;
        } else if (what == 3u) {
            send_cmd((uint32_t)slot);
            cmd++;
        } else if (what == 4u) {
            send_req(HALO_OP_DUMP_LOG, PLAN_CMD_COUNT + PLAN_CAL_COUNT + (uint32_t)dump);
            dump++;
        } else if (what == 5u) {
            send_req(HALO_OP_TRACE, PLAN_CMD_COUNT + PLAN_CAL_COUNT + PLAN_DUMP_LOG_COUNT);
            trace_done = true;
        } else {
            break;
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
        ring_put(ev.frame, ev.t_us);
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
                hk_bad++;
                continue;
            }
            ev.frame = ev.hk.frame;
            if (k_msgq_put(&log_q, &ev, K_NO_WAIT) != 0) {
                hk_bad++;
            }
        } else {
            orphan_dropped++;
        }
        k_sem_give(&hk_tick);
    }
}

K_THREAD_DEFINE(sync_tid, SYNC_THREAD_STACK, sync_thread, NULL, NULL, NULL, SYNC_THREAD_PRIO, 0, 0);
K_THREAD_DEFINE(plan_tid, PLAN_THREAD_STACK, plan_thread, NULL, NULL, NULL, PLAN_THREAD_PRIO, 0, 0);
K_THREAD_DEFINE(clock_tid, CLOCK_THREAD_STACK, clock_thread, NULL, NULL, NULL, CLOCK_THREAD_PRIO, 0,
                0);
K_THREAD_DEFINE(logger_tid, LOGGER_THREAD_STACK, logger_thread, NULL, NULL, NULL, LOGGER_THREAD_PRIO,
                0, 0);

/* The phase of this run: set_phase.py finds the two marker words in the ELF and writes the third.
 * A build that nobody gave a phase has an impossible one and does not fly. */
const volatile struct {
    uint32_t marker[2];
    uint32_t us;
} halo_phase_word = {{0x4F4C4148u, 0x53414850u}, 0xFFFFFFFFu}; /* "HALO" "PHAS" */

int main(void)
{
    const uint32_t phase_us = halo_phase_word.us;
    struct log_ev ev = {.kind = 3u};

    halo_parser_init(&rx_parser);
    halo_params_init(params);
    halo_cal_init(cal);
    plan_build(sci_t_us);
    if (phase_us > PLAN_PHASE_MAX_US) {
        put_line("HALO_EV t=%u bc no-phase\n", now_us()); /* no `plan` line: the run is void */
        return 0;
    }
    plan_build_events_phase(cal_t_us, cmd_t_us, plan_cmds, dump_t_us, &trace_t_us, phase_us);

    if (!device_is_ready(bus_uart) || !device_is_ready(link_uart) || !device_is_ready(log_uart)) {
        put_line("HALO_EV t=%u bc uart-not-ready\n", now_us());
        return 0;
    }
    /* Before the first interrupt from the flight computer: this line tells a bus controller that
     * never booted (the bench's fault) from one the firmware stopped (trusted/tools/run_end.py). */
    put_line("HALO_EV t=%u plan sci=%u\n", now_us(), PLAN_BLOCK_COUNT);
    uart_irq_callback_user_data_set(bus_uart, hk_isr, NULL);
    uart_irq_rx_enable(bus_uart);
    uart_irq_callback_user_data_set(link_uart, sci_isr, NULL);
    uart_irq_rx_enable(link_uart);

    k_timer_init(&sync_timer, sync_timer_fn, NULL);
    k_timer_start(&sync_timer, K_USEC(SYNC_FIRST_DELAY_US), K_USEC(SYNC_PERIOD_US));
    k_sem_give(&plan_go);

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
    if (!drops_logged) {
        put_line("HALO_EV t=%u drops n=%u peak=%u\n", now_us(), ev_dropped, ev_peak);
    }
    for (;;) {
        k_sleep(K_FOREVER);
    }
}