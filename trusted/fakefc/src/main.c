/*
 * HALO fake flight computer (node n0).
 *
 * Scripted stand-in for the participant firmware, used by the bus controller's own tests: it
 * answers every SYNC with an HK frame and plays the faults the checks must catch. Later it is
 * replaced by the participant firmware.
 *
 *   frames 1-299    answer after CONFIG_FAKEFC_DELAY_US (default 300)
 *   frames 300-302  answer after 2500 us (the HK lands late)
 *   frame 400       no answer at all
 *   frame 500       answer with a wrong meteo_chk
 *   others          answer after CONFIG_FAKEFC_DELAY_US
 *
 * The answer wait is a k_busy_wait(delay) in the bus thread. The thread takes one SYNC at a
 * time, so the wait costs nothing and the run replays alike at coarse and at fine quanta. (A
 * k_timer there loses answers: at 10 us a whole answer of 0 is shorter than a quantum.)
 *
 * Science: USART1 receives one SCI per plan block. The handler only hands a complete, checked
 * SCI payload to a free pool slot and queues it; the link thread Rice-codes it and sends SCI_OUT
 * on USART1. Block 10 is answered with an nbits one higher than the encoder returned, so the
 * bus controller's decode fails. The block size n is the build option HALO_SCI_N (default 512).
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/util.h>
#include <zephyr/sys/printk.h>
#include <stddef.h>
#include <string.h>

#include "halo_atmo.h"
#include "halo_frame.h"
#include "halo_msgs.h"
#include "halo_params.h"
#include "halo_rice.h"
#include "halo_science.h"
#include "halo_threads.h"

#define DEFAULT_DELAY_US CONFIG_FAKEFC_DELAY_US
#define LATE_DELAY_US 2500u
#define LATE_FIRST 300u
#define LATE_LAST 302u
#define MISSED_FRAME 400u
#define BAD_CHK_FRAME 500u
#define WRONG_CHK_XOR 0xFFFFu

#define METEO_PERIOD_MS 100u
#define CLOCK_COUNTER_HZ 168u /* same clock scale as the BC's now_us */

#define IDLE_SLEEP_MS 1000u

/* The SCI fault and the pool the handler hands the payloads to. A slot holds the 8 key bytes
 * and the payload (its header and the samples). */
#define FAULT_BLOCK 10u
/* Fault: the ACK of this CMD id carries a wrong param_crc (every other ACK is right). */
#define FAULT_ACK_ID 77u
#define WRONG_CRC_XOR 0x5A5Au
#define POOL_SLOTS 2u
#define SCI_Q_LEN 4u
#define KEY_LEN 8u

/* Replies: a CMD from the BC (ACK, and LOG or TRACE when DUMP_LOG or TRACE) and nothing larger
 * than a TRACE reply. The handler queues a complete frame; the cmd thread answers it. */
#define CMD_Q_LEN 8u
#define LOG_PARTS 5u /* parts of at most HALO_LOG_TEXT_MAX (200) text bytes each */

struct cmd_frame {
    uint8_t type;
    uint16_t len;
    uint8_t payload[HALO_TRACE_MAX_LEN];
};
K_MSGQ_DEFINE(cmd_q, sizeof(struct cmd_frame), CMD_Q_LEN, 4);

enum { LINK_IDLE = 0, W_TYPE, W_LEN_LO, W_LEN_HI, W_BODY, W_CRC, W_CRC_LO }; /* LINK_IDLE: between frames */

/* USART1 of the STM32F407: status and data registers, for the handler's drain loop. */
#define LINK_SR ((volatile uint32_t *)(0x40011000u + 0x00u))
#define LINK_DR ((volatile uint32_t *)(0x40011000u + 0x04u))
#define SR_RXNE (1u << 5) /* SR: receive data register not empty */
#define SR_TXE (1u << 7)  /* SR: transmit data register empty */

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));
static const struct device *const link_uart = DEVICE_DT_GET(DT_NODELABEL(usart1));
static const struct device *const log_uart = DEVICE_DT_GET(DT_NODELABEL(usart2));

static struct halo_parser parser;
static struct halo_sync latest;
K_SEM_DEFINE(sync_tick, 0, 1);

static uint32_t link_crc_errors;
static uint32_t link_len_errors;
static uint32_t link_sync_skips;
static uint32_t link_drops;

/* A pool slot is free while busy is clear. */
struct sci_slot {
    bool busy;
    uint8_t buf[KEY_LEN + HALO_SCI_LEN];
};
static struct sci_slot sci_pool[POOL_SLOTS];
K_MSGQ_DEFINE(sci_q, sizeof(size_t), SCI_Q_LEN, 4); /* pool index of each complete SCI */

/* USART1 reader state, used by the handler only. */
static struct {
    struct sci_slot *slot; /* NULL while the frame is skipped */
    uint8_t state;
    uint8_t type;
    size_t len;
    size_t have;  /* payload and CRC bytes counted so far */
    uint16_t crc; /* over type and payload, from HALO_CRC_INIT */
} w;

/* A small reply frame (CMD, LOG, TRACE) received on USART1, queued for the cmd thread. */
static struct cmd_frame rx_cmd;
static size_t rx_cmd_have;

/* The meteo task's published snapshot. */
struct meteo_snap {
    uint16_t seq;
    uint32_t t_ms;
    uint32_t pressure_pa;
    int16_t temp_cdeg;
    uint16_t chk;
};
static struct meteo_snap meteo;

static uint32_t params[HALO_PARAMS_COUNT];
static uint32_t cmd_count;

static uint32_t now_us(void)
{
    return k_cycle_get_32() / CLOCK_COUNTER_HZ;
}

static uint32_t delay_for(uint16_t frame)
{
    if (frame >= LATE_FIRST && frame <= LATE_LAST) {
        return LATE_DELAY_US;
    }
    return DEFAULT_DELAY_US;
}

static void send_hk(uint16_t frame)
{
    struct halo_hk hk = {
        .frame = frame,
        .meteo_seq = meteo.seq,
        .meteo_t_ms = meteo.t_ms,
        .pressure_pa = meteo.pressure_pa,
        .temp_cdeg = meteo.temp_cdeg,
        .meteo_chk = meteo.chk,
        .tlm_backlog = 0u,
        .cmd_count = (uint16_t)cmd_count,
        .param_crc = halo_params_crc(params),
    };
    uint8_t payload[HALO_HK_LEN];
    uint8_t frame_buf[HALO_OVERHEAD + HALO_HK_LEN];
    size_t len;

    if (frame == BAD_CHK_FRAME) {
        hk.meteo_chk ^= WRONG_CHK_XOR;
    }
    halo_hk_pack(&hk, payload);
    len = halo_frame_build(HALO_T_HK, payload, sizeof(payload), frame_buf, sizeof(frame_buf));
    for (size_t i = 0; i < len; i++) {
        uart_poll_out(bus_uart, frame_buf[i]);
    }
}

static void rx_isr(const struct device *dev, void *user_data)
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
        if (halo_parser_feed(&parser, byte, &type, &payload, &len) != 1 || type != HALO_T_SYNC) {
            continue;
        }
        /* the payload points into the parser: unpack it before the next byte is fed */
        if (halo_sync_unpack(payload, len, &latest) == 0) {
            k_sem_give(&sync_tick);
        }
    }
}

/* --- USART1: the handler fills a slot, the link thread codes and answers it --- */

/* The slot starts with the key: block, n and the fill position. Same layout as the bus
 * controller's key, so neither side unpacks the payload header in the handler. */
struct sci_key {
    uint16_t block;
    uint16_t n;
    uint32_t wr;
};

static void slot_free(void)
{
    if (w.slot != NULL) {
        w.slot->busy = false;
        w.slot = NULL;
    }
}

/* A frame that ends early (a lost byte) or on a bad CRC drops its slot. */
static void link_drop(void)
{
    slot_free();
    w.state = LINK_IDLE;
}

static struct sci_key *key_now(void)
{
    return (struct sci_key *)w.slot->buf;
}

/* The first byte after the payload is the CRC: 0 when the frame survived all of it. Only a good
 * frame hands its slot on; every other way out of here goes through link_drop, which frees it.
 * Returns true when the frame was dropped and this byte may be rescanned as a sync byte. A good
 * frame's last CRC byte is data: when it is 0xA5 it must not open the next frame. */
static bool link_crc(uint8_t byte)
{
    struct sci_key *key;
    size_t idx;

    w.crc = halo_crc16_update(w.crc, byte);
    if (w.state == W_CRC) {
        w.state = W_CRC_LO; /* the CRC has two bytes, high then low */
        return false;
    }
    if (w.crc != 0u) {
        link_crc_errors++;
        link_drop();
        return true;
    }
    if (w.type != HALO_T_SCI) {
        struct cmd_frame c = rx_cmd;

        w.state = LINK_IDLE;
        if (c.type != HALO_T_CMD && c.type != HALO_T_LOG && c.type != HALO_T_TRACE) {
            return false;
        }
        if (k_msgq_put(&cmd_q, &c, K_NO_WAIT) != 0) {
            link_drops++;
        }
        return false;
    }
    if (w.slot == NULL) {
        w.state = LINK_IDLE;
        return false;
    }
    if (w.len != HALO_SCI_LEN) {
        link_drop();
        return false;
    }
    key = (struct sci_key *)w.slot->buf;
    if (key->n != HALO_SCI_MAX) {
        link_drop();
        return false;
    }
    idx = (size_t)(w.slot - sci_pool);
    w.slot = NULL; /* the slot belongs to link_thread now, the CRC of a bad answer cannot free it */
    w.state = LINK_IDLE;
    if (k_msgq_put(&sci_q, &idx, K_NO_WAIT) != 0) {
        link_drops++;
        sci_pool[idx].busy = false;
    }
    return false;
}

/* One received byte of a frame: sync, type, len, payload, CRC. Nothing waits for a gap: a
 * frame that stops early is caught by the next sync and its slot dropped. */
static void link_byte(uint8_t byte)
{
    if (w.state == LINK_IDLE) {
        if (byte != HALO_SYNC) {
            link_sync_skips++;
            return;
        }
        w.slot = NULL;
        w.have = 0;
        rx_cmd_have = 0;
        w.crc = HALO_CRC_INIT; /* the CRC covers type, len and payload */
        w.state = W_TYPE;
        return;
    }
    w.crc = halo_crc16_update(w.crc, byte);
    switch (w.state) {
    case LINK_IDLE: /* handled above */
        break;
    case W_TYPE:
        w.type = byte;
        w.state = W_LEN_LO;
        break;
    case W_LEN_LO:
        w.len = byte;
        w.state = W_LEN_HI;
        break;
    case W_LEN_HI:
        w.len |= (size_t)byte << 8;
        if (w.type == HALO_T_SCI) {
            for (size_t i = 0; i < POOL_SLOTS && w.slot == NULL; i++) {
                if (!sci_pool[i].busy) {
                    sci_pool[i].busy = true;
                    w.slot = &sci_pool[i];
                }
            }
            if (w.slot == NULL) {
                link_drops++; /* no free slot: the frame is read and thrown away */
                w.state = W_CRC;
                break;
            }
        }
        if (w.type != HALO_T_SCI) {
            /* ACK, LOG and TRACE replies of the BC's own log test: small frames. */
            if (w.len > HALO_TRACE_MAX_LEN) {
                link_len_errors++;
                link_drop();
                break;
            }
            rx_cmd.type = w.type;
            rx_cmd.len = (uint16_t)w.len;
            rx_cmd_have = 0;
            w.state = W_BODY;
            break;
        }
        if (w.len != HALO_SCI_LEN) {
            link_len_errors++;
            link_drop();
            break;
        }
        key_now()->wr = KEY_LEN; /* the payload goes behind the key and its header */
        w.state = W_BODY;
        break;
    case W_BODY:
        if (w.slot != NULL && w.type == HALO_T_SCI) {
            struct sci_key *key = key_now();

            if (key->wr < KEY_LEN + HALO_SCI_LEN) {
                w.slot->buf[key->wr++] = byte;
            }
            key->n = (uint16_t)(w.slot->buf[KEY_LEN + 2u] |
                                w.slot->buf[KEY_LEN + 3u] << 8);
        } else if (rx_cmd_have < sizeof(rx_cmd.payload)) {
            rx_cmd.payload[rx_cmd_have++] = byte;
        }
        if (++w.have == w.len) {
            w.state = W_CRC;
        }
        break;
    default: /* W_CRC: only the CRC byte ends the frame */
        break;
    }
}

/* Interrupt-driven TX: uart_poll_out spins on TXE for every byte, and the hub takes 4 us per
 * byte, so a SCI_OUT would hold the CPU for the whole transfer. */
static uint8_t tx_answer[HALO_MAX_FRAME];
static size_t tx_len;
static size_t tx_pos;
K_SEM_DEFINE(tx_done, 0, 1);

static void link_isr(const struct device *dev, void *user_data)
{
    ARG_UNUSED(user_data);
    /* The driver queries cost a register read each; with one interrupt per byte on both lines
     * they would double the work of the handler. */
    if (tx_len != 0u && uart_irq_update(dev) && (*LINK_SR & SR_TXE) != 0u) {
        while (tx_pos < tx_len && (*LINK_SR & SR_TXE) != 0u) {
            *LINK_DR = tx_answer[tx_pos++];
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
    /* Drain through the registers: a SCI arrives as 4100 back-to-back bytes and uart_fifo_read()
     * takes a kernel spinlock for every one of them. */
    do {
        uint8_t byte = (uint8_t)*LINK_DR;

        if (w.state == W_CRC || w.state == W_CRC_LO) {
            /* only the checksum of a frame that was dropped may hide the sync of the frame
             * behind it; a good frame's checksum byte is data, even when it is 0xA5 */
            if (link_crc(byte) && byte == HALO_SYNC) {
                link_byte(byte);
            }
        } else {
            link_byte(byte);
        }
    } while ((*LINK_SR & SR_RXNE) != 0u);
}

static void link_thread(void *p1, void *p2, void *p3)
{
    static int16_t x[HALO_SCI_N];
    uint8_t *frame_buf = tx_answer;

    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    for (;;) {
        const uint8_t *in;
        size_t idx;
        struct sci_slot *slot;
        struct halo_sci_hdr in_hdr;
        struct halo_sci_out_hdr out;
        uint32_t nbits = 0;
        size_t nbytes;
        size_t len;

        k_msgq_get(&sci_q, &idx, K_FOREVER);
        slot = &sci_pool[idx];
        in = slot->buf + KEY_LEN;
        /* The header is read before the slot is freed; the samples are copied while the slot is
         * already free again, so the next frame never waits for the encoder. */
        if (halo_sci_hdr_unpack(in, HALO_SCI_HDR_LEN, &in_hdr) != 0 || in_hdr.n != HALO_SCI_MAX) {
            slot->busy = false;
            continue;
        }
        memcpy(x, in + HALO_SCI_HDR_LEN, sizeof(x));
        slot->busy = false;
        nbytes = halo_rice_encode(x, in_hdr.n, frame_buf + HALO_OVERHEAD + HALO_SCI_OUT_HDR_LEN,
                                  HALO_MAX_FRAME - HALO_OVERHEAD - HALO_SCI_OUT_HDR_LEN, &nbits);
        if (nbytes == 0u) {
            continue;
        }
        out.block = in_hdr.block;
        out.n = in_hdr.n;
        /* block 10: the count is one higher than the bits coded, so the decode runs short */
        out.nbits = in_hdr.block == FAULT_BLOCK ? nbits + 1u : nbits;
        halo_sci_out_hdr_pack(&out, frame_buf + HALO_OVERHEAD);
        len = halo_frame_build(HALO_T_SCI_OUT, frame_buf + HALO_OVERHEAD,
                               HALO_SCI_OUT_HDR_LEN + nbytes, frame_buf, HALO_MAX_FRAME);
        tx_len = len;
        tx_pos = 0;
        k_sem_reset(&tx_done);
        uart_irq_tx_enable(link_uart);
        if (k_sem_take(&tx_done, K_MSEC(50)) != 0) {
            uart_irq_tx_disable(link_uart); /* fallback: the poll path */
            for (; tx_pos < tx_len; tx_pos++) {
                uart_poll_out(link_uart, frame_buf[tx_pos]);
            }
        }
        k_sem_reset(&tx_done);
    }
}

/* --- the reply stream of the fake FC: ACK for every CMD, LOG for DUMP_LOG, TRACE for TRACE --- */

/* Send one frame (ACK, LOG or TRACE) on USART1. The link thread's SCI_OUT uses the interrupt
 * driven transmitter; these small replies are polled out from the cmd thread instead, so the
 * two never share the tx buffer or the tx_done semaphore. A reply takes at most a few ms and
 * the bus thread (prio 5) preempts this one (prio 8). */
static void send_reply(uint8_t type, const uint8_t *payload, size_t len)
{
    uint8_t frame_buf[HALO_OVERHEAD + HALO_TRACE_MAX_LEN];
    size_t n = halo_frame_build(type, payload, len, frame_buf, sizeof(frame_buf));

    for (size_t i = 0; i < n; i++) {
        uart_poll_out(link_uart, frame_buf[i]);
    }
}

static void send_ack(uint16_t id, uint8_t status)
{
    struct halo_ack a = {.id = id, .status = status, .param_crc = halo_params_crc(params)};
    uint8_t payload[HALO_ACK_LEN];

    if (id == FAULT_ACK_ID) {
        a.param_crc ^= WRONG_CRC_XOR; /* the deliberate fault: one ACK with a wrong param_crc */
    }
    halo_ack_pack(&a, payload);
    send_reply(HALO_T_ACK, payload, sizeof(payload));
}

static void send_log(void)
{
    static const char fmt[] = "halo fake FC log part %u: answers CMD with ACK, LOG and TRACE";

    for (uint16_t part = 0; part < LOG_PARTS; part++) {
        struct halo_log_hdr h = {.part = part, .last = part == LOG_PARTS - 1u ? 1u : 0u};
        uint8_t payload[HALO_LOG_HDR_LEN + HALO_LOG_TEXT_MAX];
        char line[HALO_LOG_TEXT_MAX + 1u];
        int n = snprintk(line, sizeof(line), fmt, (unsigned)part);
        size_t len = n > 0 && (size_t)n <= HALO_LOG_TEXT_MAX ? (size_t)n : 0u;

        halo_log_hdr_pack(&h, payload);
        memcpy(payload + HALO_LOG_HDR_LEN, line, len);
        send_reply(HALO_T_LOG, payload, HALO_LOG_HDR_LEN + len);
    }
}

/* 64 trace events: switch-in / switch-out pairs over the cycle of trace threads, with an ISR
 * enter/exit pair every fourth pair. Timestamps are monotonic, kinds are 1..4, thread ids are
 * HALO_TID_*. */
static void send_trace(void)
{
    static uint8_t payload[HALO_TRACE_MAX_LEN];
    static const uint8_t threads[] = {HALO_TID_BUS_SCHED, HALO_TID_UPLINK, HALO_TID_TELEMETRY,
                                      HALO_TID_METEO, HALO_TID_LOGBOOK};
    struct halo_trace tr = {.count = HALO_TRACE_MAX};
    uint32_t t_us = now_us();

    halo_trace_pack(&tr, payload);
    for (size_t i = 0; i < HALO_TRACE_MAX; i += 2u) {
        bool isr = (i / 2u) % 4u == 3u;
        struct halo_trace_event enter = {
            .t_us = t_us + (uint32_t)i * 10u,
            .kind = (uint8_t)(isr ? HALO_KIND_ISR_ENTER : HALO_KIND_SWITCH_IN),
            .thread = isr ? HALO_TID_ISR : threads[(i / 2u) % ARRAY_SIZE(threads)],
            .arg = 0u,
        };
        struct halo_trace_event exit = {
            .t_us = t_us + (uint32_t)(i + 1u) * 10u,
            .kind = (uint8_t)(isr ? HALO_KIND_ISR_EXIT : HALO_KIND_SWITCH_OUT),
            .thread = enter.thread,
            .arg = 0u,
        };

        halo_trace_event_pack(&enter, payload + 1u + i * HALO_TRACE_EVENT_LEN);
        halo_trace_event_pack(&exit, payload + 1u + (i + 1u) * HALO_TRACE_EVENT_LEN);
    }
    send_reply(HALO_T_TRACE, payload, sizeof(payload));
}

static void execute_cmd(const struct halo_cmd *m)
{
    uint8_t status = HALO_STATUS_OK;

    cmd_count++;
    switch (m->op) {
    case HALO_OP_PARAM_SET:
        status = (uint8_t)halo_params_set(params, m->arg);
        break;
    case HALO_OP_NOP:
    case HALO_OP_CAL:
    case HALO_OP_DUMP_LOG:
    case HALO_OP_TRACE:
        break;
    default:
        status = HALO_STATUS_BAD_OP;
        break;
    }
    send_ack(m->id, status);
    if (m->op == HALO_OP_DUMP_LOG) {
        send_log();
    } else if (m->op == HALO_OP_TRACE) {
        send_trace();
    }
}

static void cmd_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    for (;;) {
        struct cmd_frame c;
        struct halo_cmd m;

        k_msgq_get(&cmd_q, &c, K_FOREVER);
        if (c.type == HALO_T_CMD && halo_cmd_unpack(c.payload, c.len, &m) == 0) {
            execute_cmd(&m);
        }
    }
}

static void bus_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    while (true) {
        uint16_t frame;

        k_sem_take(&sync_tick, K_FOREVER);
        frame = latest.frame;
        if (frame == MISSED_FRAME) {
            continue;
        }
        k_busy_wait(delay_for(frame));
        send_hk(frame);
    }
}

static void meteo_thread(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    /* publish at once: HK 1 (0.1 s) must carry a valid snapshot, not zeros */
    while (true) {
        uint32_t t_ms = k_uptime_get_32() / METEO_PERIOD_MS * METEO_PERIOD_MS;

        meteo.seq = (uint16_t)(t_ms / METEO_PERIOD_MS); /* frame / 10, as the plan says */
        meteo.t_ms = t_ms;
        meteo.pressure_pa = halo_pressure_view((double)t_ms / 1000.0);
        meteo.temp_cdeg = halo_temp_cdeg_view((double)t_ms / 1000.0);
        meteo.chk = halo_meteo_chk(meteo.seq, meteo.t_ms, meteo.pressure_pa, meteo.temp_cdeg);
        k_msleep(METEO_PERIOD_MS);
    }
}

K_THREAD_DEFINE(bus_tid, 2048, bus_thread, NULL, NULL, NULL, 5, 0, 0);
K_THREAD_DEFINE(link_tid, 4096, link_thread, NULL, NULL, NULL, 7, 0, 0);
K_THREAD_DEFINE(cmd_tid, 2048, cmd_thread, NULL, NULL, NULL, 8, 0, 0);
K_THREAD_DEFINE(meteo_tid, 2048, meteo_thread, NULL, NULL, NULL, 9, 0, 0);

int main(void)
{
    halo_parser_init(&parser);
    halo_params_init(params);

    if (!device_is_ready(bus_uart) || !device_is_ready(link_uart) || !device_is_ready(log_uart)) {
        printk("FC uart not ready\n");
        return 0;
    }
    uart_irq_callback_user_data_set(bus_uart, rx_isr, NULL);
    uart_irq_rx_enable(bus_uart);
    uart_irq_callback_user_data_set(link_uart, link_isr, NULL);
    uart_irq_rx_enable(link_uart);
    printk("FC ready, delay %u us\n", DEFAULT_DELAY_US);
    for (;;) {
        k_sleep(K_MSEC(IDLE_SLEEP_MS));
    }
}