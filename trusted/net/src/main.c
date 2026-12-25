/*
 * PressGuard network node n3: repeater between plantnet (USART1) and cellnet (USART3) with the
 * fault injector of spec section 5 (F1-F9).
 *
 * Every frame parsed on plantnet goes through the injector of the connection it belongs to
 * (IO->A, IO->B) and comes out on cellnet; every frame parsed on cellnet goes through the
 * injector of its connection (A->IO, B->IO) and comes out on plantnet. Other frames pass
 * untouched. USART2 carries the injection log: "PG_INJ t=<us> fault=<F0..F9> conn=<id> ..." for
 * every injected frame and "NET t=<us> fwd_up=<n> fwd_down=<n>" once per virtual second.
 *
 * The fault table (common/pg_net_table.h) is written into flash at PG_NET_TABLE_ADDR by the
 * Renode script; n3 reads it once at boot and arms each fault when its time has come.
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
#define NET_DOWNLINK 1u /* cellnet: USART3 */
#define NET_LINKS 2u

static const struct device *const link_uart[NET_LINKS] = {
    DEVICE_DT_GET(DT_NODELABEL(usart1)),
    DEVICE_DT_GET(DT_NODELABEL(usart3)),
};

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

static uint32_t fwd[NET_LINKS]; /* forwarded frames per direction (0 up, 1 down) */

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

    link_tx_queue(out_link, wire, len);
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
    next_sec = now_us() + SEC_S;
    for (unsigned link = 0; link < NET_LINKS; link++) {
        link_init(link);
    }

    while (true) {
        uint64_t now;

        k_usleep(WORK_LOOP_US);
        now = now_us();
        table_arm(now);

        for (unsigned link = 0; link < NET_LINKS; link++) {
            unsigned out_link = link == NET_UPLINK ? NET_DOWNLINK : NET_UPLINK;
            uint8_t payload_copy[PG_MAX_PAYLOAD];

            while (link_poll_rx(link, &f, &frame_link)) {
                int conn = connection_of(link, &f);

                if (conn >= 0) {
                    memcpy(payload_copy, f.payload, f.payload_len);
                    f.payload = payload_copy;
                    if (pg_inject_push(&inj[conn], &f, (uint32_t)now)) {
                        drain_injector(out_link, (uint32_t)now);
                        link_tx_flush(out_link);
                    }
                } else {
                    emit_wire(out_link, &f);
                    fwd[out_link == NET_DOWNLINK ? 0u : 1u]++;
                }
            }
            drain_injector(out_link, (uint32_t)now);
            link_tx_flush(out_link);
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
    k_thread_create(&logger_thread, logger_stack, K_THREAD_STACK_SIZEOF(logger_stack), logger_entry, NULL, NULL,
                    NULL, K_PRIO_PREEMPT(2), 0, K_NO_WAIT);
    k_thread_create(&work_thread, work_stack, K_THREAD_STACK_SIZEOF(work_stack), work_entry, NULL, NULL, NULL,
                    K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
    return 0;
}