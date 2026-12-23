/*
 * PressGuard reference channel: the Zephyr app that runs the reference scan on the channel
 * board (n0 as channel A, n1 as channel B, one ELF told apart by the role word at
 * 0x080FC000: 0x0A = A, 0x0B = B; anything else keeps the valve off and prints PG_FATAL
 * identity).
 *
 * USART1 = cellnet: INPUT telegrams (type 0x01, IO -> A/B) go to pg_scan_input; the scan's
 * OUTPUT PDU (type 0x02) goes to PG_ADDR_IO on send_output, its STATUS PDU (type 0x20) to
 * PG_ADDR_HMI on send_status. USART3 = crosslink: the 4 ms XSTATE PDU (type 0x10) goes to the
 * partner, received XSTATE PDUs go to pg_scan_xstate. USART2 = console.
 *
 * A 4 ms k_timer callback runs pg_scan, queues the frames the scan built and posts one log
 * line per OUTPUT telegram (``<t_us> ch=A out=01 state=2 seq=12``, the same evidence the fake
 * channel's ``OUT <t_us> ...`` lines are); a worker thread sends the queued frames and feeds
 * the received frames to the scan, so the scan never waits on the UARTs.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "pressguard.h"
#include "scan.h"

#define ROLE_ADDR 0x080FC000u
#define ROLE_A 0x0000000Au
#define ROLE_B 0x0000000Bu

#define SCAN_PERIOD_MS 4u
#define WORK_LOOP_US 500u
#define RING_LEN 4096u
#define TX_FRAMES 32u
#define LOG_QUEUE_LEN 64u
#define LOG_LINE_LEN 128u

#define LINK_CELL 0u /* USART1 */
#define LINK_XLINK 1u /* USART3 */
#define LINKS 2u

static const struct device *const link_uart[LINKS] = {
    DEVICE_DT_GET(DT_NODELABEL(usart1)),
    DEVICE_DT_GET(DT_NODELABEL(usart3)),
};

struct log_msg {
    char text[LOG_LINE_LEN];
};

/* Transport frame parser over the header + payload (+ CRC) bytes, as pg_frame_parse reads
 * them: 0x7E | dst | src | type | len | payload | crc16 (high byte first), CRC-16/CCITT-FALSE
 * over dst..payload. Same rules as the trusted pg_parser_feed: the length must be the type's
 * fixed length, a bad frame drops its sync byte and any junk up to the next sync. */
struct pg_link_parser {
    uint8_t buf[PG_MAX_FRAME + 2u];
    size_t have;
    uint32_t len_errors;
};

static struct k_msgq log_queue;
static struct log_msg log_buf[LOG_QUEUE_LEN];

static uint8_t ring[LINKS][RING_LEN];
static volatile uint32_t ring_head[LINKS];
static volatile uint32_t ring_tail[LINKS];
static struct pg_link_parser parser[LINKS];

static uint8_t tx_frames[LINKS][TX_FRAMES][PG_MAX_FRAME];
static uint8_t tx_len[LINKS][TX_FRAMES];
static uint32_t tx_head[LINKS];
static uint32_t tx_tail[LINKS];

static struct pg_scan scan;
static bool role_ok;
static bool ch_b;
static uint8_t logged_state;
static uint16_t logged_faults;


/* Safe from any context (the scan work item, interrupt locks): K_NO_WAIT never blocks; a full
 * queue drops the line instead of holding up the 4 ms scan. */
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
        if (k_msgq_get(&log_queue, &msg, K_USEC(1000)) == 0) {
            printk("%s\n", msg.text);
        }
    }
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
            uint32_t next = (ring_head[link] + 1u) % RING_LEN;

            if (next == ring_tail[link]) {
                ring_tail[link] = (ring_tail[link] + 1u) % RING_LEN;
            }
            ring[link][ring_head[link]] = chunk[i];
            ring_head[link] = next;
        }
        irq_unlock(key);
    }
    uart_irq_update(dev);
}

/* Fixed payload length of a frame type, or 0 for a type not in the table (same table as the
 * trusted parser: INPUT 9, OUTPUT 8, XSTATE 12, STATUS 8, HMI 1). */
static size_t type_len(uint8_t type)
{
    switch (type) {
    case PG_TYPE_INPUT:
        return PG_INPUT_LEN;
    case PG_TYPE_OUTPUT:
        return PG_OUTPUT_LEN;
    case PG_TYPE_XSTATE:
        return PG_XSTATE_LEN;
    case PG_TYPE_STATUS:
        return PG_STATUS_LEN;
    case PG_TYPE_HMI:
        return PG_HMI_LEN;
    default:
        return 0u;
    }
}

static void parser_reset(struct pg_link_parser *p)
{
    p->have = 0u;
    p->len_errors = 0u;
}

/* Drop a failed frame's sync byte and the junk up to the next sync byte. */
static void parser_drop_sync(struct pg_link_parser *p)
{
    size_t drop = 1u;

    while (drop < p->have && p->buf[drop] != PG_SYNC) {
        drop++;
    }
    p->have -= drop;
    for (size_t i = 0; i < p->have; i++) {
        p->buf[i] = p->buf[drop + i];
    }
}

/* Feed one byte; true when it completes a good frame (CRC-16 and length hold). */
static bool parser_feed(struct pg_link_parser *p, uint8_t byte, struct pg_rx_frame *f)
{
    p->buf[p->have++] = byte;
    for (;;) {
        size_t n;
        size_t want;

        if (p->have == 0u) {
            if (byte != PG_SYNC) {
                return false;
            }
            p->buf[p->have++] = byte;
        }
        if (p->have < 5u) {
            return false;
        }
        n = p->buf[4];
        want = type_len(p->buf[3]);
        if (n > PG_MAX_PAYLOAD || (want != 0u && n != want)) {
            p->len_errors++;
            parser_drop_sync(p);
            if (p->have == 0u) {
                return false;
            }
            continue;
        }
        if (p->have < PG_OVERHEAD + n) {
            return false;
        }
        {
            uint16_t got = (uint16_t)(((uint16_t)p->buf[5u + n] << 8) | p->buf[6u + n]);
            uint16_t crc = pg_crc16(&p->buf[1], 4u + n);

            if (got == crc) {
                f->dst = p->buf[1];
                f->src = p->buf[2];
                f->type = p->buf[3];
                f->len = n;
                f->payload = &p->buf[5];
                p->have = 0u;
                return true;
            }
        }
        parser_drop_sync(p);
        if (p->have == 0u) {
            return false;
        }
    }
}

static void link_init(unsigned link)
{
    parser_reset(&parser[link]);
    if (!device_is_ready(link_uart[link])) {
        return;
    }
    uart_irq_callback_user_data_set(link_uart[link], link_isr, (void *)(uintptr_t)link);
    uart_irq_rx_enable(link_uart[link]);
}

static bool link_poll_rx(unsigned link, struct pg_rx_frame *f, uint8_t *payload)
{
    for (;;) {
        uint8_t byte;

        if (ring_tail[link] == ring_head[link]) {
            return false;
        }
        byte = ring[link][ring_tail[link]];
        ring_tail[link] = (ring_tail[link] + 1u) % RING_LEN;
        if (parser_feed(&parser[link], byte, f)) {
            for (size_t i = 0; i < f->len; i++) {
                payload[i] = f->payload[i];
            }
            f->payload = payload;
            return true;
        }
    }
}

static void link_tx_queue(unsigned link, const uint8_t *bytes, size_t len)
{
    uint32_t next = (tx_head[link] + 1u) % TX_FRAMES;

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
            uart_poll_out(link_uart[link], frame[i]);
        }
        tx_tail[link] = (tx_tail[link] + 1u) % TX_FRAMES;
    }
}

static void link_send(unsigned link, uint8_t dst, uint8_t src, uint8_t type, const uint8_t *pdu,
                      size_t len)
{
    uint8_t wire[PG_MAX_FRAME];
    size_t n = pg_frame_build(dst, src, type, pdu, len, wire);

    link_tx_queue(link, wire, n);
}

static uint32_t now_ms(void)
{
    return (uint32_t)(k_cyc_to_us_floor64(k_cycle_get_64()) / 1000u);
}

/* ---- scan timer and worker -------------------------------------------------------------- */

/* The 4 ms k_timer wakes the low-priority work item (a k_work is safe to submit from the timer
 * handler and runs in thread context). The work item runs pg_scan under the interrupt lock
 * that also guards the worker's calls into the scan, builds the OUTPUT/XSTATE/STATUS frames
 * and logs one line per OUTPUT telegram ("<t_us> ch=A out=01 state=2 seq=12", the same
 * evidence the fake channel's "OUT <t_us> ..." lines are). The worker flushes the frames to
 * the UARTs. */
static void scan_step(void)
{
    struct pg_scan_out out;
    uint32_t now = now_ms();

    pg_scan(&scan, now, &out);
    if (out.state != logged_state || out.faults != logged_faults) {
        logged_state = out.state;
        logged_faults = out.faults;
        log_post("%llu ch=%c state=%u faults=%04x",
                 (unsigned long long)(k_cyc_to_us_floor64(k_cycle_get_64())),
                 ch_b ? 'B' : 'A', (unsigned)out.state, (unsigned)out.faults);
    }
    if (out.send_output) {
        link_send(LINK_CELL, PG_ADDR_IO, ch_b ? PG_ADDR_B : PG_ADDR_A, PG_TYPE_OUTPUT,
                  out.output_pdu, PG_OUTPUT_LEN);
        /* One line per OUTPUT telegram, the same evidence the fake channel logs
         * ("OUT <t_us> ch=A out=01 seq=12"); check_operator.py reads the "OUT <t_us>" times. */
        log_post("OUT %llu ch=%c out=%02x state=%u seq=%u",
                 (unsigned long long)(k_cyc_to_us_floor64(k_cycle_get_64())),
                 ch_b ? 'B' : 'A', (unsigned)out.outputs, (unsigned)out.state,
                 (unsigned)(scan.out_seq - 1u));
    }
    if (out.send_xstate) {
        link_send(LINK_XLINK, ch_b ? PG_ADDR_A : PG_ADDR_B, ch_b ? PG_ADDR_B : PG_ADDR_A,
                  PG_TYPE_XSTATE, out.xstate, PG_XSTATE_LEN);
    }
    if (out.send_status) {
        link_send(LINK_CELL, PG_ADDR_HMI, ch_b ? PG_ADDR_B : PG_ADDR_A, PG_TYPE_STATUS,
                  out.status, PG_STATUS_LEN);
    }
}

static void scan_work_fn(struct k_work *work)
{
    unsigned int key;

    ARG_UNUSED(work);
    if (!role_ok) {
        return;
    }
    key = irq_lock();
    scan_step();
    irq_unlock(key);
}

static struct k_work scan_work;
static struct k_timer scan_timer;

static void scan_timer_fn(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    if (role_ok) {
        k_work_submit(&scan_work);
    }
}

static void handle_cell(const struct pg_rx_frame *f, uint32_t now)
{
    uint8_t ch_addr = ch_b ? PG_ADDR_B : PG_ADDR_A;

    if (f->type != PG_TYPE_INPUT || f->src != PG_ADDR_IO || f->dst != ch_addr) {
        return;
    }
    (void)pg_scan_input(&scan, f->payload, f->len, now);
}

static void handle_xlink(const struct pg_rx_frame *f, uint32_t now)
{
    uint8_t self = ch_b ? PG_ADDR_B : PG_ADDR_A;
    uint8_t partner = ch_b ? PG_ADDR_A : PG_ADDR_B;

    if (f->type != PG_TYPE_XSTATE || f->src != partner || f->dst != self) {
        return;
    }
    (void)pg_scan_xstate(&scan, f->payload, f->len, now);
}

static void work_entry(void *a, void *b, void *c)
{
    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);

    while (true) {
        struct pg_rx_frame f;
        uint8_t payload[PG_MAX_PAYLOAD];
        uint32_t now;

        k_usleep(WORK_LOOP_US);
        now = now_ms();
        if (!role_ok) {
            for (unsigned link = 0; link < LINKS; link++) {
                while (link_poll_rx(link, &f, payload)) {
                }
                link_tx_flush(link);
            }
            continue;
        }
        {
            unsigned int key = irq_lock();

            while (link_poll_rx(LINK_CELL, &f, payload)) {
                handle_cell(&f, now);
            }
            while (link_poll_rx(LINK_XLINK, &f, payload)) {
                handle_xlink(&f, now);
            }
            irq_unlock(key);
        }
        link_tx_flush(LINK_CELL);
        link_tx_flush(LINK_XLINK);
    }
}

struct k_thread work_thread;
K_THREAD_STACK_DEFINE(work_stack, 4096);
struct k_thread logger_thread;
K_THREAD_STACK_DEFINE(logger_stack, 8192);

int main(void)
{
    uint32_t role = *(const volatile uint32_t *)ROLE_ADDR;

    k_msgq_init(&log_queue, (char *)log_buf, LOG_LINE_LEN, LOG_QUEUE_LEN);
    if (role == ROLE_A || role == ROLE_B) {
        ch_b = role == ROLE_B;
        role_ok = true;
    } else {
        role_ok = false;
        log_post("PG_FATAL identity role=0x%08x", (unsigned)role);
    }
    logged_state = 0xFFu; /* first scan logs the initial state */
    logged_faults = 0u;
    for (unsigned link = 0; link < LINKS; link++) {
        link_init(link);
    }
    if (role_ok) {
        pg_scan_init(&scan, ch_b, now_ms());
        k_work_init(&scan_work, scan_work_fn);
        k_timer_init(&scan_timer, scan_timer_fn, NULL);
    }
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack), logger_entry,
                    NULL, NULL, NULL, K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
    k_thread_create(&work_thread, work_stack, K_THREAD_STACK_SIZEOF(work_stack), work_entry, NULL,
                    NULL, NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);
    if (role_ok) {
        k_timer_start(&scan_timer, K_MSEC(SCAN_PERIOD_MS), K_MSEC(SCAN_PERIOD_MS));
    }
    return 0;
}