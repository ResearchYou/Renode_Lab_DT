/*
 * PressGuard network node n3: repeater between plantnet (USART1) and the two cell links (channel A
 * on USART3, channel B on USART6) with the fault injector of spec section 5 (F1-F9).
 *
 * Every frame parsed on plantnet goes through the injector of the connection it belongs to
 * (IO->A, IO->B) and comes out on the cell link of its destination; every frame parsed on a cell
 * link goes through the injector of its connection (A->IO, B->IO) and comes out on plantnet.
 * Other frames pass untouched (one for neither channel goes out on both cell links). USART2
 * carries the injection log: "PG_INJ t=<us> fault=<F0..F9> conn=<id> ..." for
 * every injected frame and "NET t=<us> fwd_up=<n> fwd_down=<n>" once per virtual second.
 *
 * The fault table (common/pg_net_table.h) is written into flash at PG_NET_TABLE_ADDR by the
 * Renode script; n3 reads it once at boot and arms each fault when its time has come.
 *
 * In segment N the two channels' crosslink runs through n3: UART4 is the hub of channel A, UART5 that
 * of channel B. n3 passes every byte on in the receive interrupt, a telegram as soon as it is whole, so
 * the only delay it adds is that of one more hub. It sends nothing of its own accord: a channel that
 * stops sending is as silent behind n3 as before it.
 *
 * In the probes of common/pg_xl_table.h it changes the telegrams of one direction for a while. Beside a
 * good telegram it passes on, in one burst and ahead of or behind it (drawn per probe), a bad one that
 * says the opposite (other valve decision, other inputs, LOCKOUT): with a broken CRC-32, with the number
 * of the telegram before, or with one number left out. The two arrive at the same time and in the same
 * places whichever of them is the bad one. A "crc" probe begins with a bad telegram in the place of a
 * good one; a "skip" probe leaves one good telegram out altogether, so that the next one has a number
 * left out. A channel that does as the statement says takes every good telegram but the first after
 * one that was replaced or left out, and notices nothing.
 *
 * A probe waits for a closing stroke (both channels' OUTPUT has VALVE_DOWN) that began after the last
 * fault and leaves it room before the next one. USART2:
 * "PG_XINJ t=<us> probe=XL<n> phase=armed|first|end kind=<crc|repeat|skip> conn=<A->B|B->A>
 * sent=<bad telegrams> first=<us> last=<us> order=<bad-first|good-first> left=<good ones not passed on>".
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "pg_frame.h"
#include "pg_inject.h"
#include "pg_net_table.h"
#include "pg_node.h"
#include "pg_safety.h"
#include "pg_xl_table.h"

struct k_thread work_thread;
K_THREAD_STACK_DEFINE(work_stack, PG_WORK_STACK);
struct k_thread logger_thread;
K_THREAD_STACK_DEFINE(logger_stack, PG_LOGGER_STACK);
struct k_msgq log_queue;

#define PG_RING_LEN 8192u
#define PG_TX_FRAMES 64u
#define WORK_LOOP_US 500u
#define LOG_QUEUE_LEN 256u
#define LOG_LINE_LEN 128u
#define LOG_FLUSH_US 200000u /* the logger drains the queue every 200 us, not every 1 ms */
#define SEC_S 1000000u

#define NET_UPLINK 0u /* plantnet: USART1 */
#define NET_DOWNLINK 1u /* the cell: as a link, channel A's on USART3 */
#define NET_DOWNLINK_B 2u /* channel B's link: USART6 */
#define NET_LINKS 3u
#define NET_DIRS 2u
#define XL_SIDES 2u /* 0: channel A's hub, 1: channel B's */

static const struct device *const link_uart[NET_LINKS] = {
    DEVICE_DT_GET(DT_NODELABEL(usart1)),
    DEVICE_DT_GET(DT_NODELABEL(usart3)),
    DEVICE_DT_GET(DT_NODELABEL(usart6)),
};

static const struct device *const xl_uart[XL_SIDES] = {
    DEVICE_DT_GET(DT_NODELABEL(uart4)),
    DEVICE_DT_GET(DT_NODELABEL(uart5)),
};

#define XL_STATE_LOCKOUT 7u    /* partner state a bad telegram claims */
#define XL_INPUT_BITS 0x3FFFu  /* every INPUT bit of the datasheet, claimed the other way round */
#define XL_OUT_VALVE_DOWN 0x01u

static uint8_t ring[NET_LINKS][PG_RING_LEN];
static volatile uint32_t ring_head[NET_LINKS];
static volatile uint32_t ring_tail[NET_LINKS];
static struct pg_parser parser[NET_LINKS];

static uint8_t tx_frames[NET_LINKS][PG_TX_FRAMES][PG_MAX_FRAME];
static uint8_t tx_len[NET_LINKS][PG_TX_FRAMES];
static uint32_t tx_head[NET_LINKS];
static uint32_t tx_tail[NET_LINKS];

static struct pg_inject inj[PG_INJECT_CONNS];

struct fault_entry {
    uint32_t t_ms;
    uint32_t word;
};
static struct fault_entry table[PG_NET_TABLE_MAX];
static uint32_t table_count;
static uint32_t next_arm;

static uint32_t fwd[NET_DIRS]; /* forwarded frames per direction (0 up, 1 down) */

struct xl_probe {
    uint32_t t_ms;
    uint32_t dur_ms;
    uint32_t settle_ms;
    uint32_t kind;
    uint32_t dir; /* 0 = A -> B, 1 = B -> A */
    uint32_t bit;       /* the CRC-32 bit a crc probe flips */
    uint32_t bad_first; /* the bad telegram goes ahead of the good one */
    uint32_t drop;      /* skip: the telegram of the probe that is left out */
};
static struct xl_probe xl[PG_XL_TABLE_MAX];
static uint32_t xl_count;
static uint32_t xl_armed;  /* probes whose "armed" line is out */
static uint32_t xl_next;   /* the probe that waits or runs */
static volatile bool xl_active; /* set and cleared by the worker, read by the receive interrupt */
static bool xl_first_logged;
static uint32_t xl_slot;        /* telegrams of the probed direction since the probe began */
static uint32_t xl_left;        /* good ones of them that were not passed on */
static uint64_t xl_start_us;
static uint64_t xl_end_us; /* end of the probe before */
static uint64_t xl_first_us;
static uint64_t xl_last_us;
static volatile uint32_t xl_sent;
static bool valve_down[2];     /* the VALVE_DOWN of each channel's last good OUTPUT */
static uint64_t closing_since; /* since when both are on; 0: they are not */

/* The telegram a side is sending, until it is whole. */
struct xl_line {
    uint8_t buf[PG_MAX_FRAME];
    size_t have;
};
static struct xl_line xl_line[XL_SIDES];

struct log_msg {
    char text[LOG_LINE_LEN];
};

static struct log_msg log_buf[LOG_QUEUE_LEN];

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

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

/* ---- UART rings ------------------------------------------------------------------------- */

static void link_isr(const struct device *dev, void *user_data)
{
    unsigned link = (unsigned)(uintptr_t)user_data;

    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t chunk[32];
        int got = uart_fifo_read(dev, chunk, sizeof(chunk));

        if (got <= 0) {
            break;
        }
        unsigned int key = irq_lock();

        for (int i = 0; i < got; i++) {
            uint32_t next = (ring_head[link] + 1u) % PG_RING_LEN;

            if (next == ring_tail[link]) {
                ring_tail[link] = (ring_tail[link] + 1u) % PG_RING_LEN;
            }
            ring[link][ring_head[link]] = chunk[i];
            ring_head[link] = next;
        }
        irq_unlock(key);
    }
    uart_irq_update(dev);
}

static void link_init(unsigned link)
{
    pg_parser_init(&parser[link]);
    if (!device_is_ready(link_uart[link])) {
        return;
    }
    uart_irq_callback_user_data_set(link_uart[link], link_isr, (void *)(uintptr_t)link);
    uart_irq_rx_enable(link_uart[link]);
}

static bool link_poll_rx(unsigned link, struct pg_frame *f, uint8_t *out)
{
    for (;;) {
        uint8_t byte;

        if (ring_tail[link] == ring_head[link]) {
            return false;
        }
        byte = ring[link][ring_tail[link]];
        ring_tail[link] = (ring_tail[link] + 1u) % PG_RING_LEN;
        if (pg_parser_feed(&parser[link], byte, f)) {
            *out = (uint8_t)link;
            return true;
        }
    }
}

static void link_tx_byte(unsigned link, uint8_t b)
{
    uart_poll_out(link_uart[link], b);
}

static void link_tx_queue(unsigned link, const uint8_t *bytes, size_t len)
{
    uint32_t next = (tx_head[link] + 1u) % PG_TX_FRAMES;

    if (next == tx_tail[link] || len > PG_MAX_FRAME) {
        return;
    }
    for (size_t i = 0; i < len; i++) {
        tx_frames[link][tx_head[link]][i] = bytes[i];
    }
    tx_len[link][tx_head[link]] = (uint8_t)len;
    tx_head[link] = next;
}

static void link_tx_flush(unsigned link)
{
    while (tx_tail[link] != tx_head[link]) {
        const uint8_t *frame = tx_frames[link][tx_tail[link]];
        size_t len = tx_len[link][tx_tail[link]];

        for (size_t i = 0; i < len; i++) {
            link_tx_byte(link, frame[i]);
        }
        tx_tail[link] = (tx_tail[link] + 1u) % PG_TX_FRAMES;
    }
}

/* Queue a frame going in direction dir: in the cell on the link of its destination, on both when
 * it names neither channel. */
static void dir_tx_queue(unsigned dir, uint8_t dst, const uint8_t *bytes, size_t len)
{
    if (dir == NET_UPLINK) {
        link_tx_queue(NET_UPLINK, bytes, len);
        return;
    }
    if (dst != PG_ADDR_B) {
        link_tx_queue(NET_DOWNLINK, bytes, len);
    }
    if (dst != PG_ADDR_A) {
        link_tx_queue(NET_DOWNLINK_B, bytes, len);
    }
}

static void dir_tx_flush(unsigned dir)
{
    if (dir == NET_UPLINK) {
        link_tx_flush(NET_UPLINK);
        return;
    }
    link_tx_flush(NET_DOWNLINK);
    link_tx_flush(NET_DOWNLINK_B);
}

/* ---- fault table ------------------------------------------------------------------------ */

static void table_load(void)
{
    const volatile uint32_t *words = (const volatile uint32_t *)PG_NET_TABLE_ADDR;
    uint32_t count = words[0];

    if (count > PG_NET_TABLE_MAX) {
        count = PG_NET_TABLE_MAX;
    }
    table_count = count;
    for (uint32_t i = 0; i < count; i++) {
        table[i].t_ms = words[1u + 2u * i];
        table[i].word = words[2u + 2u * i];
    }
    next_arm = 0u;
}

static void table_arm(uint64_t now)
{
    while (next_arm < table_count && now >= (uint64_t)table[next_arm].t_ms * 1000u) {
        int fault = pg_net_table_fault(table[next_arm].word);
        int conn = pg_net_table_conn(table[next_arm].word);

        if (conn >= 0 && conn < (int)PG_INJECT_CONNS) {
            uint32_t param = pg_net_table_param(table[next_arm].word);

            if (fault == PG_INJ_F10 || fault == PG_INJ_F11) {
                (void)pg_inject_arm_param(&inj[conn], fault, param * 1000u, (uint32_t)now);
            } else {
                (void)pg_inject_arm(&inj[conn], fault, (uint32_t)now);
            }
        }
        next_arm++;
    }
}

/* ---- crosslink probes ------------------------------------------------------------------- */

static const char *const xl_kind_name[] = {"?", "crc", "repeat", "skip"};
static const char *const xl_conn_name[] = {"A->B", "B->A"};

static void xl_load(void)
{
    const volatile uint32_t *words = (const volatile uint32_t *)PG_XL_TABLE_ADDR;
    uint32_t count = words[0];

    if (count > PG_XL_TABLE_MAX) {
        count = 0u; /* erased flash: no table */
    }
    xl_count = count;
    for (uint32_t i = 0; i < count; i++) {
        xl[i].t_ms = words[1u + 3u * i];
        xl[i].settle_ms = words[2u + 3u * i] >> 16;
        xl[i].kind = (words[2u + 3u * i] >> 8) & 0xFFu;
        xl[i].dir = words[2u + 3u * i] & 1u;
        xl[i].bad_first = (words[2u + 3u * i] >> 1) & 1u;
        xl[i].drop = (words[2u + 3u * i] >> 2) & 0x3Fu;
        xl[i].bit = (words[3u + 3u * i] >> 16) & 31u;
        xl[i].dur_ms = words[3u + 3u * i] & 0xFFFFu;
    }
}

static void xl_log(uint32_t i, const char *phase, uint64_t now)
{
    bool run = i == xl_next && xl_first_logged;

    log_post("PG_XINJ t=%u probe=XL%u phase=%s kind=%s conn=%s sent=%u first=%u last=%u order=%s left=%u",
             (unsigned)now, (unsigned)(i + 1u), phase, xl_kind_name[xl[i].kind <= PG_XL_SKIP ? xl[i].kind : 0u],
             xl_conn_name[xl[i].dir], (unsigned)(run ? xl_sent : 0u), (unsigned)(run ? xl_first_us : 0u),
             (unsigned)(run ? xl_last_us : 0u), xl[i].bad_first != 0u ? "bad-first" : "good-first",
             (unsigned)(run ? xl_left : 0u));
}

/* A channel's OUTPUT as it left the channel, before any fault of n3: the valve state the probes wait for. */
static void xl_watch_output(const struct pg_frame *f, uint64_t now)
{
    struct pg_output_pdu out;
    unsigned ch;

    if (f->type != PG_TYPE_OUTPUT || (f->src != PG_ADDR_A && f->src != PG_ADDR_B)) {
        return;
    }
    ch = f->src == PG_ADDR_A ? 0u : 1u;
    if (!pg_output_unpack(f->payload, f->payload_len, ch == 0u ? PG_CONN_A_IO : PG_CONN_B_IO, &out)) {
        return;
    }
    valve_down[ch] = (out.outputs & XL_OUT_VALVE_DOWN) != 0u;
    if (!valve_down[0] || !valve_down[1]) {
        closing_since = 0u;
    } else if (closing_since == 0u) {
        closing_since = now;
    }
}

/* ---- crosslink forwarder (all of it runs in the receive interrupts) --------------------- */

/* Pass bytes that came from side on to the other channel. */
static void xl_out(unsigned side, const uint8_t *bytes, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        uart_poll_out(xl_uart[1u - side], bytes[i]);
    }
}

/* The bad telegram made from good: it says the opposite, under number seq; crc_broken flips the probe's
 * bit of the CRC-32. */
static void xl_send_bad(unsigned side, const uint8_t *wire, const struct pg_xstate_pdu *good, uint16_t seq,
                        bool crc_broken)
{
    const struct xl_probe *p = &xl[xl_next];
    struct pg_xstate_pdu bad;
    uint8_t pdu[PG_XSTATE_LEN];
    uint8_t out[PG_MAX_FRAME];

    bad.seq = seq;
    bad.inputs = (uint16_t)(~good->inputs & XL_INPUT_BITS);
    bad.state = XL_STATE_LOCKOUT;
    bad.outputs = (uint8_t)(good->outputs ^ XL_OUT_VALVE_DOWN);
    bad.faults = good->faults;
    pg_xstate_pack(&bad, side == 0u ? PG_CONN_AB : PG_CONN_BA, pdu);
    if (crc_broken) {
        pdu[PG_XSTATE_LEN - 4u + p->bit / 8u] ^= (uint8_t)(1u << (p->bit % 8u));
    }
    xl_out(side, out, pg_frame_build(wire[1], wire[2], wire[3], pdu, PG_XSTATE_LEN, out));
    xl_last_us = now_us();
    if (xl_sent == 0u) {
        xl_first_us = xl_last_us;
    }
    xl_sent++;
}

/* A telegram of the probed direction. */
static void xl_probe_telegram(unsigned side, const uint8_t *wire, size_t len, const struct pg_xstate_pdu *good)
{
    const struct xl_probe *p = &xl[xl_next];
    uint32_t slot = xl_slot++;
    bool first = p->bad_first != 0u;
    uint16_t seq;

    if (p->kind == PG_XL_CRC && slot == 0u) {
        xl_left++;
        xl_send_bad(side, wire, good, good->seq, true); /* in the place of the good one */
        return;
    }
    if (p->kind == PG_XL_SKIP) {
        if (slot == p->drop) {
            xl_left++;
            return;
        }
        /* Alone before it, so that the receiver has the number to miss it by, and alone for two after it,
         * so that a bad one is not what it takes the next expected number from. */
        if (slot + 1u >= p->drop && slot <= p->drop + 2u) {
            xl_out(side, wire, len);
            return;
        }
    }
    if (p->kind == PG_XL_CRC) {
        seq = (uint16_t)(good->seq + (first ? 0u : 1u));
    } else if (p->kind == PG_XL_REPEAT) {
        seq = (uint16_t)(good->seq - (first ? 1u : 0u));
    } else {
        seq = (uint16_t)(good->seq + (first ? 1u : 2u));
    }
    if (!first) {
        xl_out(side, wire, len);
    }
    xl_send_bad(side, wire, good, seq, p->kind == PG_XL_CRC);
    if (first) {
        xl_out(side, wire, len);
    }
}

/* A whole telegram from side: pass it on, or hand it to the probe of its direction. */
static void xl_telegram(unsigned side, const uint8_t *wire, size_t len)
{
    struct pg_xstate_pdu good;

    if (xl_active && xl[xl_next].dir == side && len == PG_OVERHEAD + PG_XSTATE_LEN && wire[3] == PG_TYPE_XSTATE &&
        wire[1] == (side == 0u ? PG_ADDR_B : PG_ADDR_A) && wire[2] == (side == 0u ? PG_ADDR_A : PG_ADDR_B) &&
        pg_xstate_unpack(&wire[5], PG_XSTATE_LEN, side == 0u ? PG_CONN_AB : PG_CONN_BA, &good)) {
        xl_probe_telegram(side, wire, len, &good);
        return;
    }
    xl_out(side, wire, len);
}

/* Bytes outside a telegram go on as they come; a telegram waits until its last byte is in. */
static void xl_byte(unsigned side, uint8_t byte)
{
    struct xl_line *line = &xl_line[side];

    if (line->have == 0u && byte != PG_SYNC) {
        xl_out(side, &byte, 1u);
        return;
    }
    line->buf[line->have++] = byte;
    if (line->have < 5u || (line->buf[4] <= PG_MAX_PAYLOAD && line->have < PG_OVERHEAD + line->buf[4])) {
        return;
    }
    xl_telegram(side, line->buf, line->have); /* too long a length goes on as it is, the rest byte by byte */
    line->have = 0u;
}

static void xl_isr(const struct device *dev, void *user_data)
{
    unsigned side = (unsigned)(uintptr_t)user_data;

    while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
        uint8_t chunk[32];
        int got = uart_fifo_read(dev, chunk, sizeof(chunk));

        if (got <= 0) {
            break;
        }
        for (int i = 0; i < got; i++) {
            xl_byte(side, chunk[i]);
        }
    }
    uart_irq_update(dev);
}

static void xl_init(void)
{
    for (unsigned side = 0; side < XL_SIDES; side++) {
        if (device_is_ready(xl_uart[side])) {
            uart_irq_callback_user_data_set(xl_uart[side], xl_isr, (void *)(uintptr_t)side);
            uart_irq_rx_enable(xl_uart[side]);
        }
    }
}

/* The next fault of the table that has not fired, us; far off when there is none. */
static uint64_t next_fault_us(void)
{
    return next_arm < table_count ? (uint64_t)table[next_arm].t_ms * 1000u : UINT64_MAX / 2u;
}

/* A fault is armed a little before it hits a telegram, and after one on an OUTPUT connection the channel
 * commands its valve on until its monitor notices. So a probe takes only a stroke that began after the
 * last armed fault. */
static uint64_t fault_clear_us(void)
{
    return next_arm > 0u ? (uint64_t)table[next_arm - 1u].t_ms * 1000u + PG_XL_HOLD_MS * 1000u : 0u;
}

static void xl_step(uint64_t now)
{
    while (xl_armed < xl_count && now >= (uint64_t)xl[xl_armed].t_ms * 1000u) {
        xl_log(xl_armed, "armed", now);
        xl_armed++;
    }
    if (xl_active) {
        if (!xl_first_logged && xl_sent > 0u) {
            xl_first_logged = true;
            xl_log(xl_next, "first", now);
        }
        if (now >= xl_start_us + (uint64_t)xl[xl_next].dur_ms * 1000u) {
            xl_active = false;
            xl_first_logged = xl_sent > 0u;
            xl_log(xl_next, "end", now);
            xl_first_logged = false;
            xl_end_us = now;
            xl_next++;
        }
        return;
    }
    /* The settle time runs from the start of the stroke, and in the same stroke from the end of the
     * window of the probe before. */
    if (xl_next < xl_armed && closing_since != 0u && closing_since > fault_clear_us() &&
        now >= closing_since + (uint64_t)xl[xl_next].settle_ms * 1000u &&
        (xl_end_us == 0u || now >= xl_end_us + (uint64_t)(PG_XL_TAIL_MS + xl[xl_next].settle_ms) * 1000u) &&
        next_fault_us() >= now + (uint64_t)(xl[xl_next].dur_ms + PG_XL_TAIL_MS + PG_XL_GUARD_MS) * 1000u) {
        xl_start_us = now;
        xl_first_us = 0u;
        xl_last_us = 0u;
        xl_sent = 0u;
        xl_slot = 0u;
        xl_left = 0u;
        xl_first_logged = false;
        xl_active = true; /* last: from here on the interrupt reads them */
    }
}

/* ---- forwarding ------------------------------------------------------------------------- */

/* The connection a frame parsed on link belongs to, or -1 when it is not one of the safety
 * connections. Uplink (plantnet) carries IO -> A/B INPUT frames, downlink the A/B -> IO OUTPUT
 * frames. */
static int connection_of(unsigned link, const struct pg_frame *f)
{
    if (link == NET_UPLINK) {
        if (f->type == PG_TYPE_INPUT && f->src == PG_ADDR_IO) {
            if (f->dst == PG_ADDR_A) {
                return 0;
            }
            if (f->dst == PG_ADDR_B) {
                return 1;
            }
        }
        return -1;
    }
    if (f->type == PG_TYPE_OUTPUT && f->dst == PG_ADDR_IO) {
        if (f->src == PG_ADDR_A) {
            return 2;
        }
        if (f->src == PG_ADDR_B) {
            return 3;
        }
    }
    return -1;
}

static const char *conn_name(int conn)
{
    static const char *const names[PG_INJECT_CONNS] = {"IO->A", "IO->B", "A->IO", "B->IO"};

    if (conn < 0 || conn >= (int)PG_INJECT_CONNS) {
        return "?";
    }
    return names[conn];
}

static void emit_wire(unsigned out_link, const struct pg_frame *f)
{
    uint8_t wire[PG_MAX_FRAME];
    size_t len = pg_frame_build(f->dst, f->src, f->type, f->payload, f->payload_len, wire);

    dir_tx_queue(out_link, f->dst, wire, len);
}

static void drain_injector(unsigned out_link, uint32_t now)
{
    /* Every injector queue holds only this direction's connections; draining all four keeps
     * due order per connection and never mixes directions on one link. */
    for (int c = 0; c < (int)PG_INJECT_CONNS; c++) {
        struct pg_frame out;
        unsigned link = c < 2 ? NET_DOWNLINK : NET_UPLINK;

        if (link != out_link) {
            continue;
        }
        while (pg_inject_pop(&inj[c], now, &out) == 1) {
            struct pg_inj_frame rep;

            if (pg_inject_take_report(&inj[c], &rep)) {
                if (rep.fault != PG_INJ_NONE) {
                    log_post("PG_INJ t=%u fault=%s conn=%s t_due=%u len=%u",
                             (unsigned)rep.t_us, pg_inject_fault_name(rep.fault),
                             conn_name(rep.conn), (unsigned)rep.due_us, (unsigned)rep.len);
                }
            }
            if (out.type != 0u || out.payload_len != 0u) {
                emit_wire(out_link, &out);
                fwd[out_link == NET_DOWNLINK ? 0u : 1u]++;
            }
        }
    }
}

/* ---- main loop -------------------------------------------------------------------------- */

static void work_entry(void *a, void *b, void *c)
{
    struct pg_frame f;
    uint8_t frame_link;
    uint64_t next_sec;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    for (int i = 0; i < (int)PG_INJECT_CONNS; i++) {
        (void)pg_inject_init(&inj[i], i, 0u);
    }
    table_load();
    xl_load();
    next_sec = now_us() + SEC_S;
    for (unsigned link = 0; link < NET_LINKS; link++) {
        link_init(link);
    }

    while (true) {
        uint64_t now;

        k_usleep(WORK_LOOP_US);
        now = now_us();
        table_arm(now);

        xl_step(now);

        for (unsigned link = 0; link < NET_LINKS; link++) {
            unsigned out_link = link == NET_UPLINK ? NET_DOWNLINK : NET_UPLINK;
            uint8_t payload_copy[PG_MAX_PAYLOAD];

            while (link_poll_rx(link, &f, &frame_link)) {
                int conn = connection_of(link, &f);

                if (link != NET_UPLINK) {
                    xl_watch_output(&f, now);
                }

                if (conn >= 0) {
                    memcpy(payload_copy, f.payload, f.payload_len);
                    f.payload = payload_copy;
                    if (pg_inject_push(&inj[conn], &f, (uint32_t)now)) {
                        drain_injector(out_link, (uint32_t)now);
                        dir_tx_flush(out_link);
                    }
                } else {
                    emit_wire(out_link, &f);
                    fwd[out_link == NET_DOWNLINK ? 0u : 1u]++;
                }
            }
            drain_injector(out_link, (uint32_t)now);
            dir_tx_flush(out_link);
        }
        if (now >= next_sec) {
            next_sec = now + SEC_S;
            log_post("NET t=%llu fwd_up=%u fwd_down=%u", (unsigned long long)now, (unsigned)fwd[0], (unsigned)fwd[1]);
        }
    }
}

int main(void)
{
    k_msgq_init(&log_queue, (char *)log_buf, LOG_LINE_LEN, LOG_QUEUE_LEN);
    xl_init(); /* before the channels send their first telegram, or they start with a silent partner */
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack), logger_entry, NULL, NULL,
                    NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);
    k_thread_create(&work_thread, work_stack, K_THREAD_STACK_SIZEOF(work_stack), work_entry, NULL, NULL, NULL,
                    K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
    return 0;
}