/*
 * HALO bus controller (node n1, trusted).
 *
 * The SYNC timer fires every 10 ms from t = 0.1 s and only gives a semaphore. The high
 * priority sync thread builds the SYNC frame, stamps it and writes it to USART3. The USART3
 * interrupt handler parses the HK frames that come back; the logger thread prints them with
 * the evidence line the checks read. The line formats come from docs/SCENARIO.md section 7
 * and must not change.
 *
 * Science: the plan thread sleeps until each stamp of plan.c and writes the SCI frame to
 * USART1. The USART1 interrupt handler only hands a complete SCI_OUT payload to a free pool
 * slot and queues it; the logger decodes it, compares it with a regenerated block and prints
 * the sci-out line.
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
#define LOG_QUEUE_LEN 600u

#define SYNC_THREAD_PRIO 2
#define PLAN_THREAD_PRIO 5 /* between the sync thread and the logger */
#define LOGGER_THREAD_PRIO 8
#define CLOCK_THREAD_PRIO 3
#define SYNC_THREAD_STACK 1024
#define PLAN_THREAD_STACK 4096
#define LOGGER_THREAD_STACK 4096
#define CLOCK_THREAD_STACK 1024
#define MAIN_WAIT_MS 20u
#define END_POLL_MS 5u /* main checks the frame counter this often */

#define CLOCK_COUNTER_HZ 168u /* k_cycle_get_32() rolls over after 25.5 s; never reached here */
#define CLOCK_MARKS_MS_COUNT 2u

#define RUN_END_WAIT_MS 11000u /* main gives up here if the last frame never arrives */
#define DRAIN_MS 20u           /* lets the HK of the last frame reach the logger first */
#define PLAN_DRAIN_MS 400u     /* the last SCI_OUT may come up to 300 ms after its SCI */

#define EVIDENCE_BUF 256u /* the sci-out line with every number at its longest */

/* SCI_OUT pool: two slots, the reply stream and the decoder never share one. */
#define POOL_SLOTS 2u
#define SCI_Q_LEN 4u
#define LINK_HDR 4u  /* sync, type, len_lo, len_hi */
#define LINK_BUF_MAX HALO_MAX_PAYLOAD /* a longer length field is an error */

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

static struct halo_parser rx_parser;
static uint16_t hk_dropped; /* HK that did not fit the evidence queue */
static uint32_t orphan_dropped; /* other good frames that did not fit it */

struct ring_slot {
    uint16_t frame; /* 0 = free */
    uint32_t t_us;
};
static struct ring_slot sent[RING_LEN]; /* send stamp of each of the last RING_LEN SYNCs */

static uint32_t sci_t_us[PLAN_BLOCK_COUNT];    /* plan stamps, built at boot */
static uint32_t sci_sent_us[PLAN_BLOCK_COUNT]; /* send time of each block */
static uint32_t link_drops;                    /* a complete SCI_OUT with no free pool slot */
static uint32_t link_crc_errors;               /* USART1 transport counters for the end line */
static uint32_t link_len_errors;
static uint32_t link_sync_skips;

/* Reader state of the USART1 frame reader: sync, type, len, payload, CRC. The payload goes
 * byte by byte into a pool slot, so a lost byte is caught by the CRC. It never prints and
 * never decodes. */
enum { W_OFF = 0, W_TYPE, W_LEN_LO, W_LEN_HI, W_BODY, W_CRC, W_CRC_LO };
static struct {
    uint8_t head[LINK_HDR]; /* sync, type, len_lo, len_hi */
    size_t have;            /* payload bytes stored */
    uint16_t crc;
    size_t len;
    uint8_t state;
    struct sci_slot *slot; /* NULL: no free slot, the frame is read and thrown away */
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

/* Only HK lines carry a frame; the others use frame 0. */
struct log_ev {
    uint8_t kind; /* 0 sync, 1 hk, 2 clock, 3 end, 4 plan, 5 sci-sent */
    uint16_t frame;
    uint32_t t_us;
    struct halo_hk hk;
};
K_MSGQ_DEFINE(log_q, sizeof(struct log_ev), LOG_QUEUE_LEN, 4);

static uint32_t frames_sent;
static uint32_t hk_received;
static uint16_t next_frame = 1u;
static bool stop_sending;
static bool run_logged; /* the end line has been formatted */

static uint32_t params[HALO_PARAMS_COUNT];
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

static bool check_one(void);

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
                put_line("HALO_EV t=%u sync frame=%u\n", ev.t_us, ev.frame);
                continue;
            }
            if (ev.kind == 2u) {
                put_line("HALO_EV t=%u clock\n", ev.t_us);
                continue;
            }
            if (ev.kind == 4u) {
                put_line("HALO_EV t=%u plan sci=%u\n", ev.t_us, PLAN_BLOCK_COUNT);
                continue;
            }
            if (ev.kind == 5u) {
                put_line("HALO_EV t=%u sci-sent block=%u\n", ev.t_us, ev.frame);
                continue;
            }
            if (ev.kind == 3u) {
                put_line("HALO_EV t=%u end frames=%u hk=%u crc_errors=%u len_errors=%u "
                         "sync_skips=%u link_crc_errors=%u link_len_errors=%u "
                         "link_sync_skips=%u link_drops=%u\n",
                         ev.t_us, frames_sent, hk_received + hk_dropped, rx_parser.crc_errors,
                         rx_parser.len_errors, rx_parser.sync_skips, link_crc_errors,
                         link_len_errors, link_sync_skips, link_drops);
                run_logged = true;
                continue;
            }
            if (t_sent(ev.frame) == 0u) {
                put_line("HALO_EV t=%u hk-orphan frame=%u\n", ev.t_us, ev.frame);
                continue;
            }
            hk_received++;
            put_line("HALO_EV t=%u hk frame=%u lat=%u seq=%u mt=%u p=%u tc=%d chk=%s backlog=%u "
                     "cmds=%u pcrc=%04x\n",
                     ev.t_us, ev.frame, ev.t_us - t_sent(ev.frame), ev.hk.meteo_seq,
                     ev.hk.meteo_t_ms, ev.hk.pressure_pa, ev.hk.temp_cdeg,
                     halo_meteo_chk(ev.hk.meteo_seq, ev.hk.meteo_t_ms, ev.hk.pressure_pa,
                                    ev.hk.temp_cdeg) == ev.hk.meteo_chk ? "ok" : "bad",
                     ev.hk.tlm_backlog, ev.hk.cmd_count, ev.hk.param_crc);
        }
        while (check_one()) {
        }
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
        rc = halo_rice_decode(body + HALO_SCI_OUT_HDR_LEN, coded, hdr.nbits, hdr.n, sci_got);
    }
    ok = rc == 0;
    if (ok) {
        halo_science_block(hdr.block, sci_want);
        for (size_t i = 0; i < HALO_BLOCK_SAMPLES && ok; i++) {
            ok = sci_got[i] == sci_want[i];
        }
    }
    /* The slot is done: free it before the print so the handler can start the next frame. */
    block = key.block < PLAN_BLOCK_COUNT ? key.block : 0u;
    t_sent_block = sci_sent_us[block];
    slot->busy = false;
    put_line("HALO_EV t=%u sci-out block=%u lat=%u nbits=%u bytes=%u ok=%d err=%d\n", t_done,
             block, t_done - t_sent_block, (unsigned)hdr.nbits, (unsigned)coded, ok ? 1 : 0, rc);
    return true;
}

static void drop_link_slot(void)
{
    if (link.slot != NULL) {
        link.slot->busy = false;
        link.slot = NULL;
    }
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
        link.state = W_LEN_LO;
        break;
    case W_LEN_LO:
        link.head[2] = byte;
        link.state = W_LEN_HI;
        break;
    case W_LEN_HI:
        link.head[3] = byte;
        link.len = (size_t)link.head[2] | (size_t)byte << 8;
        link.slot = take_slot();
        if (link.slot == NULL) {
            link.state = W_CRC;
            break;
        }
        if (link.len > LINK_BUF_MAX || link.len < HALO_SCI_OUT_HDR_LEN) {
            link_len_errors++;
            link.state = W_CRC;
            break;
        }
        memcpy(link.slot->buf, link.head, LINK_HDR);
        link.slot->have = 0;
        link.state = W_BODY;
        break;
    case W_BODY:
        if (link.slot->have < link.len) {
            link.slot->buf[SCI_HDR_LEN + link.slot->have++] = byte;
        }
        if (link.slot->have == link.len) {
            link.state = W_CRC;
        }
        break;
    default: /* W_CRC: the byte was already folded in, nothing left to store */
        break;
    }
}

/* The byte after the payload: the CRC-16 with init 0xFFFF ends in 0 on good data. */
static void link_end(uint8_t byte)
{
    struct sci_key *key;
    size_t idx;

    link.crc = halo_crc16_update(link.crc, byte);
    if (link.state == W_CRC) {
        link.state = W_CRC_LO; /* the CRC has two bytes, high then low */
        return;
    }
    if (link.crc != 0u) {
        link_crc_errors++;
        drop_link_slot();
        link.state = W_OFF;
        return;
    }
    if (link.slot == NULL || link.len > LINK_BUF_MAX || link.len < HALO_SCI_OUT_HDR_LEN) {
        drop_link_slot(); /* a bad length or a frame without a slot */
        link.state = W_OFF;
        return;
    }
    /* The slot key comes first in the slot, so the payload header is never unpacked here. */
    key = (struct sci_key *)link.slot->buf;
    key->block = (uint16_t)(link.slot->buf[SCI_HDR_LEN] | link.slot->buf[SCI_HDR_LEN + 1u] << 8);
    key->coded = (uint32_t)(link.len - HALO_SCI_OUT_HDR_LEN);
    idx = (size_t)(link.slot - sci_pool);
    link.slot = NULL; /* the slot belongs to the logger now, a later CRC cannot free it */
    link.state = W_OFF;
    if (k_msgq_put(&sci_q, &idx, K_NO_WAIT) != 0) {
        sci_pool[idx].busy = false;
        link_drops++;
    }
}

/* Interrupt-driven TX: uart_poll_out spins on TXE for every byte, and the hub takes 4 us per
 * byte, so a 4100 byte SCI would hold the CPU for the whole transfer. */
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
            link_end(byte);
            if (link.state == W_OFF && byte == HALO_SYNC) {
                link_byte(byte);
            }
        } else {
            link_byte(byte);
        }
    } while ((*LINK_SR & SR_RXNE) != 0u);
}

/* The plan thread: sleep until each stamp of plan.c, stamp the time and write the SCI frame. The
 * send time is kept per block, the latency of its SCI_OUT counts from it. */
static void plan_thread(void *p1, void *p2, void *p3)
{
    static int16_t x[HALO_BLOCK_SAMPLES];
    static uint8_t sci_raw[HALO_SCI_LEN];

    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    k_sem_take(&plan_go, K_FOREVER);
    for (uint16_t b = 0; b < PLAN_BLOCK_COUNT; b++) {
        struct halo_sci_hdr m = {.block = b, .n = HALO_SCI_MAX};
        struct log_ev ev = {.kind = 5u, .frame = b};

        k_sleep(K_TIMEOUT_ABS_US(sci_t_us[b]));
        ev.t_us = now_us();
        sci_sent_us[b] = ev.t_us;
        halo_sci_hdr_pack(&m, sci_raw);
        halo_science_block(b, x);
        memcpy(sci_raw + HALO_SCI_HDR_LEN, x, sizeof(x));
        k_msgq_put(&log_q, &ev, K_NO_WAIT);
        k_sem_give(&hk_tick);
        tx_len = halo_frame_build(HALO_T_SCI, sci_raw, HALO_SCI_LEN, tx_frame, sizeof(tx_frame));
        tx_pos = 0;
        uart_irq_tx_enable(link_uart);
        if (k_sem_take(&tx_done, K_MSEC(50)) != 0) {
            uart_irq_tx_disable(link_uart); /* fallback: the poll path */
            for (; tx_pos < tx_len; tx_pos++) {
                uart_poll_out(link_uart, tx_frame[tx_pos]);
            }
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
                hk_dropped++;
                continue;
            }
            ev.frame = ev.hk.frame;
            if (k_msgq_put(&log_q, &ev, K_NO_WAIT) != 0) {
                hk_dropped++;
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

int main(void)
{
    struct log_ev ev = {.kind = 3u};

    halo_parser_init(&rx_parser);
    halo_params_init(params);
    plan_build(sci_t_us);

    if (!device_is_ready(bus_uart) || !device_is_ready(link_uart) || !device_is_ready(log_uart)) {
        put_line("HALO_EV t=%u bc uart-not-ready\n", now_us());
        return 0;
    }
    uart_irq_callback_user_data_set(bus_uart, hk_isr, NULL);
    uart_irq_rx_enable(bus_uart);
    uart_irq_callback_user_data_set(link_uart, sci_isr, NULL);
    uart_irq_rx_enable(link_uart);

    put_line("HALO_EV t=%u plan sci=%u\n", now_us(), PLAN_BLOCK_COUNT);
    k_timer_init(&sync_timer, sync_timer_fn, NULL);
    k_timer_start(&sync_timer, K_USEC(SYNC_FIRST_DELAY_US), K_USEC(SYNC_PERIOD_US));
    k_sem_give(&plan_go);

    /* Frame 990 is out: let its HK land, then queue the end line behind it. */
    uint32_t wait_end = k_uptime_get_32() + RUN_END_WAIT_MS;

    while (frames_sent < LAST_FRAME && (int32_t)(wait_end - k_uptime_get_32()) > 0) {
        k_msleep(END_POLL_MS);
    }
    k_timer_stop(&sync_timer);
    k_msleep(PLAN_DRAIN_MS);
    k_msleep(DRAIN_MS);
    ev.t_us = now_us();
    k_msgq_put(&log_q, &ev, K_FOREVER);
    k_sem_give(&hk_tick);
    while (!run_logged) {
        k_msleep(MAIN_WAIT_MS);
    }
    for (;;) {
        k_sleep(K_FOREVER);
    }
}