/*
 * PressGuard HMI node n4 (operator panel, non-safety, spec sections 2, 3 and 5 H1).
 *
 * USART1 is cellnet: the HMI sends the plan's H1 commands (type 0x30, HMI -> both, one byte
 * payload 0x01 START, 0x02 MUTE_CURTAIN or 0x03 ACK) at the times of the command table in
 * flash (common/pg_hmi_table.h), and receives the channels' STATUS frames (type 0x20). It never
 * sends anything else. USART2 carries the HMI log: "PG_HMI t=<us> cmd=<name>" for every command
 * it sends and "PG_HMI_STATUS t=<us> src=<A|B|NN> state=<n> faults=<n> err=<n> count=<n>
 * strokes=<n>" for every STATUS frame it receives. "PG_HMI_ALIVE t=<us>" comes once per virtual
 * second whatever the channels send: the validator reads from it that n4 ran to the end.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>

#include "pg_frame.h"
#include "pg_hmi_table.h"
#include "pg_node.h"
#include "pg_safety.h"

#define PG_ADDR_HMI_BOTH 0x00u /* "HMI -> both", spec section 3 */

struct k_thread work_thread;
K_THREAD_STACK_DEFINE(work_stack, PG_WORK_STACK);
struct k_thread logger_thread;
K_THREAD_STACK_DEFINE(logger_stack, PG_LOGGER_STACK);
struct k_msgq log_queue;

#define WORK_LOOP_US 500u
#define ALIVE_US 1000000u
#define LOG_QUEUE_LEN 256u
#define LOG_LINE_LEN 128u
#define LOG_FLUSH_US 200000u


struct hmi_entry {
    uint32_t t_ms;
    uint32_t cmd;
};
static struct hmi_entry table[PG_HMI_TABLE_MAX];
static uint32_t table_count;
static uint32_t next_send;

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

/* ---- command table ---------------------------------------------------------------------- */

static void table_load(void)
{
    const volatile uint32_t *words = (const volatile uint32_t *)PG_HMI_TABLE_ADDR;
    uint32_t count = words[0];

    if (count > PG_HMI_TABLE_MAX) {
        count = PG_HMI_TABLE_MAX;
    }
    table_count = count;
    for (uint32_t i = 0; i < count; i++) {
        table[i].t_ms = words[1u + 2u * i];
        table[i].cmd = words[2u + 2u * i];
    }
    next_send = 0u;
}

static const char *cmd_name(uint32_t cmd)
{
    switch (cmd) {
    case PG_HMI_CMD_START:
        return "START";
    case PG_HMI_CMD_MUTE_CURTAIN:
        return "MUTE_CURTAIN";
    case PG_HMI_CMD_ACK:
        return "ACK";
    default:
        return NULL;
    }
}

/* Send every command whose time has come; unknown command codes are ignored and not logged. */
static void table_send(uint64_t now)
{
    while (next_send < table_count && now >= (uint64_t)table[next_send].t_ms * 1000u) {
        const char *name = cmd_name(table[next_send].cmd);

        if (name != NULL) {
            uint8_t payload = (uint8_t)table[next_send].cmd;
            uint8_t frame[PG_MAX_FRAME];
            /* HMI -> both channels (spec section 3: destination 0). */
            size_t len = pg_frame_build(PG_ADDR_HMI_BOTH, PG_ADDR_HMI, PG_TYPE_HMI, &payload,
                                        PG_HMI_LEN, frame);

            pg_node_tx_frame(frame, len);
            log_post("PG_HMI t=%llu cmd=%s", (unsigned long long)now, name);
        }
        next_send++;
    }
}

/* ---- STATUS frames ---------------------------------------------------------------------- */

static void handle_frame(const struct pg_frame *f, uint64_t now)
{
    struct pg_status_pdu st;

    if (f->type != PG_TYPE_STATUS || f->dst != PG_ADDR_HMI) {
        return;
    }
    if (!pg_status_unpack(f->payload, f->payload_len, &st)) {
        return;
    }
    char src[4];

    if (f->src == PG_ADDR_A) {
        src[0] = 'A';
    } else if (f->src == PG_ADDR_B) {
        src[0] = 'B';
    } else {
        src[0] = '?';
    }
    src[1] = '\0';
    log_post("PG_HMI_STATUS t=%llu src=%s state=%u faults=%u err=%u count=%u strokes=%u",
             (unsigned long long)now, src, (unsigned)st.state, (unsigned)st.faults,
             (unsigned)st.last_comm_error, (unsigned)st.comm_error_count, (unsigned)st.strokes);
}

/* ---- main loop -------------------------------------------------------------------------- */

static void work_entry(void *a, void *b, void *c)
{
    uint8_t payload_copy[PG_MAX_PAYLOAD];
    uint64_t next_alive = ALIVE_US;

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    /* n4's cellnet line (wired to the cellnet hub in the .resc); USART2 is the HMI log. */
    pg_node_init();
    table_load();
    while (true) {
        struct pg_frame f;

        k_usleep(WORK_LOOP_US);
        uint64_t now = pg_now_us();

        while (pg_node_poll_rx(&f, payload_copy)) {
            handle_frame(&f, now);
        }
        table_send(now);
        if (now >= next_alive) {
            next_alive += ALIVE_US;
            log_post("PG_HMI_ALIVE t=%llu", (unsigned long long)now);
        }
        while (pg_node_tx_pending()) {
            pg_node_tx_pop();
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