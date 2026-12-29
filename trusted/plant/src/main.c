/*
 * PressGuard plant node n2: ram physics, light curtain and the IO block.
 *
 * INPUT telegrams go to channel A (0x0A) and B (0x0B) every 8 ms and the OUTPUT telegrams of
 * both channels drive the down valves through the IO block's own receivers
 * (pg_rx per connection). Every serial link has two stations. USART1 goes to channel A and
 * USART3 to channel B; in segment N USART1 goes to n3, which serves both. UART4 goes to the HMI:
 * the plant passes the channels' STATUS frames on to it and its commands on to the channels.
 * A channel's valve follows its VALVE_DOWN bit only while its receiver
 * is enabled; any error or timeout drops that channel's valves at once. A's VALVE_UP drives the
 * return valve. USART2 carries the evidence log: PLANT, EVT and IO lines from one logger thread.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/kernel.h>

#include "pg_frame.h"
#include "pg_node.h"
#include "pg_op_table.h"
#include "pg_operator.h"
#include "pg_press.h"
#include "pg_safety.h"

struct k_thread work_thread;
K_THREAD_STACK_DEFINE(work_stack, PG_WORK_STACK);
struct k_thread logger_thread;
K_THREAD_STACK_DEFINE(logger_stack, PG_LOGGER_STACK);
struct k_msgq log_queue;

#define TX_PERIOD_US 8000u
#define PLANT_PERIOD_US 10000u
#define LOG_QUEUE_LEN 128u
#define LOG_LINE_LEN 128u
#define IO_STATUS_HEALTHY 0x01u
#define OUT_VALVE_DOWN 0x01u
#define OUT_VALVE_UP 0x02u
#define CH_COUNT 2u
#define WORK_LOOP_US 500u
#define PLANT_LOG_EVERY 10u
/* n2's own flash holds the operator table (pg_op_table.h); word 0 is 0xFFFFFFFF when no
 * script wrote one, so the plant then uses the plain contacts with no operator. */
#define OP_TABLE_WORDS (1u + 2u * PG_OP_TABLE_MAX)
#define PLANT_FAULT_ADDR 0x080E2000u /* trusted script: V1 time in ms, 0/0xFFFFFFFF = none */
#define PLANT_VIA_NET_ADDR 0x080E2004u /* trusted script: 1 = both channels are behind n3 (N) */
#define PORT_A 0u   /* USART1: channel A, or n3 */
#define PORT_B 1u   /* USART3: channel B */
#define PORT_HMI 2u /* UART4 */

static const uint32_t out_conn[CH_COUNT] = {PG_CONN_A_IO, PG_CONN_B_IO};
static const uint32_t in_conn[CH_COUNT] = {PG_CONN_IO_A, PG_CONN_IO_B};
static const uint8_t ch_addr[CH_COUNT] = {PG_ADDR_A, PG_ADDR_B};
static const char ch_name[CH_COUNT] = {'A', 'B'};

static struct pg_press press;
static struct pg_contacts contacts;
static struct pg_op op;
static struct pg_op_faults op_faults;
static uint16_t inputs_now;
static bool have_table;
static bool via_net;
static struct pg_rx out_rx[CH_COUNT];
static uint16_t in_seq[CH_COUNT];
static uint16_t out_seq[CH_COUNT];

static uint64_t last_tx_us;
static uint8_t last_down_cmd[CH_COUNT];
static uint8_t last_up_cmd;
static uint8_t last_closed[CH_COUNT] = {1u, 1u};
static uint8_t last_enabled[CH_COUNT];
static uint16_t last_logged_inputs[CH_COUNT];
static uint8_t last_logged_outputs[CH_COUNT];
static uint32_t press_ticks;
static bool at_bottom;
static bool was_up;
static bool going_up;
static bool stroke_started;
static bool at_top;
static uint64_t last_state_us;
static bool pump_state;
static uint32_t v1_time_ms;
static bool v1_armed;
static bool v1_fired;

/* ---- logger ---------------------------------------------------------------------------- */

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
        if (k_msgq_get(&log_queue, &msg, K_USEC(1000)) == 0) {
            printk("%s\n", msg.text);
        }
    }
}

static long round_i(double x)
{
    return (long)(x < 0.0 ? x - 0.5 : x + 0.5);
}

/* ---- physics timer --------------------------------------------------------------------- */

/* EVT lines of the operator (pg_operator.h) go through the same logger queue as the rest. */
static void op_cb(void *ctx, uint32_t t_ms, const char *line)
{
    ARG_UNUSED(ctx);
    log_post("EVT %llu %s", (unsigned long long)t_ms * 1000u, line);
}

static void timer_expiry(struct k_timer *timer)
{
    ARG_UNUSED(timer);
    /* The operator steps before the press (operator header): pg_op_step reads the ram of this
     * millisecond, the curtain break and the stuck masks reach the INPUT word of this millisecond,
     * and the press then advances under the valve commands the channels' OUTPUTs left. */
    if (have_table) {
        uint32_t t_ms = (uint32_t)press_ticks;

        pg_op_step(&op, t_ms, &press, &contacts, &op_faults);
        (void)pg_op_curtain_break(&op, &op_faults);
        /* Hold the beam state while the operator's curtain overlay is active, so the 8 ms
         * OSSD response in pg_press_step can actually fall and clear. */
        pg_press_curtain(&press, op.curtain);
        inputs_now = pg_op_apply_faults(pg_press_inputs(&press, &contacts), &op_faults);
    } else {
        inputs_now = pg_press_inputs(&press, &contacts);
    }
    pg_press_step(&press);
    {
        /* p is 0 at the top and PG_TRAVEL_MM at the die: a stroke is done when the ram that
         * went up comes to rest at the top again. */
        bool at_top_now = press.p <= PG_TDC_MM && press.v == 0.0;
        if (at_top_now && !at_top && going_up) {
            log_post("EVT %llu stroke_done", (unsigned long long)(press_ticks * PG_STEP_US));
            going_up = false;
        }
        at_top = at_top_now;
        if (press.v < 0.0) {
            going_up = true;
        }
    }
    if (v1_armed && !v1_fired && press_ticks >= v1_time_ms) {
        v1_fired = true;
        pg_press_set_stuck_open(&press, 1u, true);
        log_post("EVT %llu valve_state ch=B closed=0 stuck=1",
                 (unsigned long long)((uint64_t)press_ticks * PG_STEP_US));
    }
    if (press_ticks % PLANT_LOG_EVERY == 0u) {
        uint64_t t_us = (uint64_t)press_ticks * PG_STEP_US;

        log_post("PLANT %llu %ld %ld", (unsigned long long)t_us, round_i(press.p * 1000.0),
                 round_i(press.v * 1000.0));
    }
    press_ticks++;
}

static K_TIMER_DEFINE(press_timer, timer_expiry, NULL);

/* ---- IO block -------------------------------------------------------------------------- */

static void note_enabled(unsigned ch, uint64_t now)
{
    bool en = pg_rx_enabled(&out_rx[ch]);
    bool was = last_enabled[ch] != 0u;

    if (en != was) {
        last_enabled[ch] = en ? 1u : 0u;
        if (en) {
            log_post("IO %llu conn=%c enabled", (unsigned long long)now, ch_name[ch]);
        }
    }
}

static void drop_channel(unsigned ch)
{
    pg_press_down_cmd(&press, ch, false);
    if (ch == 0u) {
        pg_press_up_cmd(&press, false);
    }
}

static void set_down_cmd(unsigned ch, bool on, uint64_t now)
{
    if ((on ? 1u : 0u) != last_down_cmd[ch]) {
        last_down_cmd[ch] = on ? 1u : 0u;
        pg_press_down_cmd(&press, ch, on);
        log_post("EVT %llu valve_cmd ch=%c down=%u seq=%u", (unsigned long long)now, ch_name[ch],
                 on ? 1u : 0u, (unsigned)out_seq[ch]);
    }
}

static void set_up_cmd(bool on)
{
    if ((on ? 1u : 0u) != last_up_cmd) {
        last_up_cmd = on ? 1u : 0u;
        pg_press_up_cmd(&press, on);
    }
}

static const char *err_name(enum pg_comm_error kind)
{
    switch (kind) {
    case PG_ERR_CRC:
        return "crc";
    case PG_ERR_SEQUENCE:
        return "sequence";
    case PG_ERR_TIMEOUT:
        return "timeout";
    default:
        return "none";
    }
}

/* Queue a frame on the link of its destination; destination 0 (the HMI's) goes to both channels. */
static void send_to_channels(uint8_t dst, const uint8_t *frame, size_t n)
{
    if (via_net) {
        pg_node_tx_frame_port(PORT_A, frame, n);
        return;
    }
    if (dst != PG_ADDR_B) {
        pg_node_tx_frame_port(PORT_A, frame, n);
    }
    if (dst != PG_ADDR_A) {
        pg_node_tx_frame_port(PORT_B, frame, n);
    }
}

/* The HMI hop: STATUS frames of the channels go up to the HMI, its commands down to them. */
static void relay(unsigned port, const struct pg_frame *f)
{
    bool from_hmi = port == PORT_HMI;

    if (f->type != (from_hmi ? PG_TYPE_HMI : PG_TYPE_STATUS)) {
        return;
    }
    uint8_t frame[PG_MAX_FRAME];
    size_t n = pg_frame_build(f->dst, f->src, f->type, f->payload, f->payload_len, frame);

    if (from_hmi) {
        send_to_channels(f->dst, frame, n);
    } else {
        pg_node_tx_frame_port(PORT_HMI, frame, n);
    }
}

static void handle_frame(const struct pg_frame *f, uint64_t now)
{
    if (f->type != PG_TYPE_OUTPUT || f->dst != PG_ADDR_IO) {
        return;
    }
    for (unsigned ch = 0; ch < CH_COUNT; ch++) {
        if (f->src != ch_addr[ch]) {
            continue;
        }
        enum pg_rx_result r = pg_rx_accept(&out_rx[ch], f->payload, f->payload_len, now);

        if (r != PG_RX_VALID) {
            log_post("IO %llu conn=%c error=%s", (unsigned long long)now, ch_name[ch],
                     err_name(r == PG_RX_CRC ? PG_ERR_CRC : PG_ERR_SEQUENCE));
            drop_channel(ch);
            set_down_cmd(ch, false, now);
            if (ch == 0u && last_up_cmd != 0u) {
                set_up_cmd(false);
            }
            continue;
        }
        struct pg_output_pdu pdu;

        if (!pg_output_unpack(f->payload, f->payload_len, out_conn[ch], &pdu)) {
            continue;
        }
        out_seq[ch] = pdu.seq;
        if (pdu.outputs != last_logged_outputs[ch]) {
            last_logged_outputs[ch] = pdu.outputs;
            log_post("IO %llu conn=%c outputs=%02x seq=%u", (unsigned long long)now,
                     ch_name[ch], (unsigned)pdu.outputs, (unsigned)pdu.seq);
        }
        note_enabled(ch, now);
        bool enabled = pg_rx_enabled(&out_rx[ch]);
        bool down = enabled && (pdu.outputs & OUT_VALVE_DOWN) != 0u;

        set_down_cmd(ch, down, now);
        if (ch == 0u) {
            bool up = enabled && (pdu.outputs & OUT_VALVE_UP) != 0u;
            if (up && last_up_cmd == 0u) {
                log_post("EVT %llu valve_cmd ch=A up=1 seq=%u", (unsigned long long)now, (unsigned)pdu.seq);
            } else if (!up && last_up_cmd != 0u) {
                log_post("EVT %llu valve_cmd ch=A up=0 seq=%u", (unsigned long long)now, (unsigned)pdu.seq);
            }
            set_up_cmd(up);
        }
    }
}

static void poll_timeouts(uint64_t now)
{
    for (unsigned ch = 0; ch < CH_COUNT; ch++) {
        if (pg_rx_poll_timeout(&out_rx[ch], now)) {
            log_post("IO %llu conn=%c error=timeout", (unsigned long long)now, ch_name[ch]);
            drop_channel(ch);
            set_down_cmd(ch, false, now);
            if (ch == 0u) {
                set_up_cmd(false);
            }
        }
    }
}

static void send_inputs(uint64_t now)
{
    uint16_t inputs = inputs_now;

    for (unsigned ch = 0; ch < CH_COUNT; ch++) {
        struct pg_input_pdu pdu = {.seq = in_seq[ch], .inputs = inputs, .io_status = IO_STATUS_HEALTHY};
        uint8_t pdu_bytes[PG_INPUT_LEN];
        uint8_t frame[PG_MAX_FRAME];
        size_t n;

        pg_input_pack(&pdu, in_conn[ch], pdu_bytes);
        if (inputs != last_logged_inputs[ch]) {
            last_logged_inputs[ch] = inputs;
            log_post("IO %llu tx_input conn=%c inputs=%04x seq=%u", (unsigned long long)now,
                     ch_name[ch], (unsigned)inputs, (unsigned)in_seq[ch]);
        }
        n = pg_frame_build(ch_addr[ch], PG_ADDR_IO, PG_TYPE_INPUT, pdu_bytes, sizeof(pdu_bytes), frame);
        send_to_channels(ch_addr[ch], frame, n);
        in_seq[ch]++;
    }
}

static void work_entry(void *a, void *b, void *c)
{
    uint8_t payload_copy[PG_MAX_PAYLOAD];

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    pg_node_init();
    pg_node_add_port(PORT_B, DEVICE_DT_GET(DT_NODELABEL(usart3)));
    pg_node_add_port(PORT_HMI, DEVICE_DT_GET(DT_NODELABEL(uart4)));
    via_net = *(const volatile uint32_t *)PLANT_VIA_NET_ADDR == 1u;
    pg_press_init(&press);
    contacts.estop[0] = true;
    contacts.estop[1] = true;
    contacts.io_healthy = true;
    pg_op_init(&op, NULL, 0u, op_cb, NULL);
    {
        const volatile uint32_t *table = (const volatile uint32_t *)PG_OP_TABLE_ADDR;

        if (table[0] != 0xFFFFFFFFu) {
            have_table = pg_op_load_table(&op, table, OP_TABLE_WORDS) > 0u;
        }
    }
    if (!have_table) {
        inputs_now = pg_press_inputs(&press, &contacts);
    }
    {
        uint32_t raw = *(const volatile uint32_t *)PLANT_FAULT_ADDR;

        if (raw != 0u && raw != 0xFFFFFFFFu) {
            v1_time_ms = raw;
            v1_armed = true;
        }
    }
    uint64_t boot_us = pg_now_us();

    for (unsigned ch = 0; ch < CH_COUNT; ch++) {
        pg_rx_init(&out_rx[ch], out_conn[ch], (uint32_t)boot_us);
        last_enabled[ch] = 0u;
        last_down_cmd[ch] = 0u;
        last_logged_inputs[ch] = 0xFFFFu;
        last_logged_outputs[ch] = 0xFFu;
    }
    last_up_cmd = 0u;
    last_tx_us = boot_us;
    k_timer_start(&press_timer, K_USEC(PG_STEP_US), K_USEC(PG_STEP_US));

    while (true) {
        struct pg_frame f;
        uint64_t now;

        k_usleep(WORK_LOOP_US);
        now = pg_now_us();
        for (unsigned port = 0; port < PG_PORTS; port++) {
            while (pg_node_poll_rx_port(port, &f, payload_copy)) {
                relay(port, &f);
                if (port != PORT_HMI) {
                    handle_frame(&f, now);
                }
            }
        }
        poll_timeouts(now);
        /* The script is the fake channel's OUTPUT bit at 1 s: the plant starts its first down
         * stroke there when the channel's OUTPUT says so (handled through handle_frame). */
        if (pump_state) {
            pump_state = false;
        }
        if (now - last_tx_us >= TX_PERIOD_US) {
            last_tx_us += TX_PERIOD_US;
            if (now - last_tx_us >= TX_PERIOD_US) {
                last_tx_us = now; /* far behind: no burst */
            }
            send_inputs(now);
        }
        while (pg_node_tx_pending()) {
            pg_node_tx_pop();
        }
        for (unsigned ch = 0; ch < CH_COUNT; ch++) {
            uint8_t closed = pg_press_valve_closed(&press, ch) != 0u ? 1u : 0u;

            if (closed != last_closed[ch]) {
                last_closed[ch] = closed;
                log_post("EVT %llu valve_state ch=%c closed=%u", (unsigned long long)now, ch_name[ch], closed);
            }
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