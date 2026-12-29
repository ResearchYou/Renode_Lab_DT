/*
 * PressGuard fake channel node (ps-03c): one ELF on two machines, n0 plays channel A and n1
 * plays channel B, told apart by the role word at 0x080FC000 (0x0A / 0x0B, spec section 2).
 * Any other word is not a channel: the node stays safe (valve off) and logs PG_FATAL identity.
 *
 * The machine plays its own channel only: it receives the IO block's INPUT telegrams for its
 * connection (pg_rx) and sends its OUTPUT telegram every 8 ms. The valve command is the reaction
 * of ps-03a's test controller (trusted/tests/test_main.c) on the accepted INPUT word:
 *   - both two-hand NO closed (each NC open) and the curtain clear -> down at TDC, or else up
 *     first to bring the ram back to TDC and then down;
 *   - OSSD off, or any hand released before MUTE_ZONE, or an opening RESET that follows an
 *     e-stop -> everything off (stopped until both hands are released and a new start);
 *   - BDC -> 200 ms dwell -> up (A's valve; B's is not wired) until TDC;
 *   - e-stop (either NC open) -> all off, ready again on the falling edge of reset.
 * It is a trusted stand-in, not the reference.
 *
 * With PG_FAKE_OUTPUT_FAULTS the old 15/16/17 s OUTPUT faults come back on channel A (skip one
 * telegram, 40 ms hold) and B (one flipped bit); run_plant.sh builds with them, the segments
 * not. They are compiled out unless the build sets the option.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>

#include "pg_frame.h"
#include "pg_node.h"
#include "pg_press.h"
#include "pg_safety.h"

struct k_thread work_thread;
K_THREAD_STACK_DEFINE(work_stack, PG_WORK_STACK);
struct k_thread logger_thread;
K_THREAD_STACK_DEFINE(logger_stack, PG_LOGGER_STACK);
struct k_msgq log_queue;

#define ROLE_ADDR 0x080FC000u
#define ROLE_A 0x0Au
#define ROLE_B 0x0Bu

#define TX_PERIOD_US 8000u
#define WORK_LOOP_US 500u
#define LOG_QUEUE_LEN 128u
#define LOG_LINE_LEN 128u
#define OUT_VALVE_DOWN 0x01u
#define OUT_VALVE_UP 0x02u
#define CH_STATUS_IDLE 1u

#define DWELL_US 200000u
#define HOLD_FAULT_US 40000u
#define FAULT_SEQ_REL_US 15000000u
#define FAULT_CRC_REL_US 16000000u
#define FAULT_HOLD_REL_US 17000000u

static const uint32_t in_conn[2] = {PG_CONN_IO_A, PG_CONN_IO_B};
static const uint32_t out_conn[2] = {PG_CONN_A_IO, PG_CONN_B_IO};
static const uint8_t ch_addr[2] = {PG_ADDR_A, PG_ADDR_B};
static const char ch_name[2] = {'A', 'B'};

struct log_msg {
    char text[LOG_LINE_LEN];
};

static struct log_msg log_buf[LOG_QUEUE_LEN];
static struct pg_rx in_rx;
static uint16_t out_seq;
static uint16_t last_inputs;
static bool have_inputs;
static uint64_t boot_us;
static uint64_t last_tx_us;
static bool role_ok;
static bool passivated; /* an INPUT error or timeout: valves off until reset + 2 valid telegrams */
static bool prev_reset;
static unsigned ch;

/* Valves of this channel (0 = A, 1 = B); only A's up valve is wired. */
static bool valve_down;
static bool valve_up;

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

/* ---- controller reaction (ps-03a test controller, trusted/tests/test_main.c) ------------- */

static bool ossd_ok(uint16_t in)
{
    return (in & (PG_IN_OSSD_1 | PG_IN_OSSD_2)) == (PG_IN_OSSD_1 | PG_IN_OSSD_2);
}

static bool hands_start(uint16_t in)
{
    return (in & PG_IN_TH_L_NO) != 0u && (in & PG_IN_TH_R_NO) != 0u &&
           (in & (PG_IN_TH_L_NC | PG_IN_TH_R_NC)) == 0u;
}

static bool hands_up(uint16_t in)
{
    return (in & (PG_IN_TH_L_NO | PG_IN_TH_R_NO | PG_IN_TH_L_NC | PG_IN_TH_R_NC)) == 0u;
}

static bool estop_ok(uint16_t in)
{
    return (in & (PG_IN_ESTOP_1 | PG_IN_ESTOP_2)) == (PG_IN_ESTOP_1 | PG_IN_ESTOP_2);
}

enum ctl_phase {
    CTL_IDLE = 0,
    CTL_DOWN,
    CTL_DWELL,
    CTL_UP,
    CTL_BACK_TO_TDC, /* a start below TDC: return to the top, then start again */
    CTL_WAIT_RELEASE, /* a start that stopped below TDC waits for the release */
};

struct ctl {
    enum ctl_phase phase;
    uint32_t t_ms; /* start of the current dwell/up phase, ms */
    uint32_t down_at; /* first two-hand contact closed, ms (0 = none) */
    bool prev_reset;
    bool estop_was_bad; /* e-stop seen: ready again only on the falling edge of reset */
};

static void ctl_step(struct ctl *c, uint16_t in, uint32_t t_ms)
{
    bool estop = !estop_ok(in);

    if (estop) {
        c->phase = CTL_IDLE;
        c->down_at = 0u;
        c->estop_was_bad = true;
        c->prev_reset = (in & PG_IN_RESET) != 0u;
        return;
    }
    if (c->estop_was_bad) {
        /* ready again on the falling edge of reset; the valves stay off until a new start */
        if (c->prev_reset && (in & PG_IN_RESET) == 0u) {
            c->estop_was_bad = false;
        }
        c->prev_reset = (in & PG_IN_RESET) != 0u;
        if (c->estop_was_bad) {
            /* nothing starts while the stop is still latched (reset not released yet) */
            c->down_at = 0u;
        } else if ((in & (PG_IN_TH_L_NO | PG_IN_TH_R_NO | PG_IN_TH_L_NC | PG_IN_TH_R_NC)) != 0u) {
            /* a two-hand start already standing on the reset falling edge counts from there */
            c->down_at = t_ms;
        } else {
            c->down_at = 0u;
        }
        return;
    }
    c->prev_reset = (in & PG_IN_RESET) != 0u;
    /* the 500 ms two-hand window counts from the first hand touching its button */
    if ((in & (PG_IN_TH_L_NO | PG_IN_TH_R_NO | PG_IN_TH_L_NC | PG_IN_TH_R_NC)) != 0u) {
        if (c->down_at == 0u) {
            c->down_at = t_ms;
        }
    } else {
        c->down_at = 0u;
    }
    switch (c->phase) {
    case CTL_IDLE:
        if (hands_start(in) && ossd_ok(in) && c->down_at != 0u && t_ms - c->down_at <= 500u) {
            c->down_at = 0u;
            if ((in & PG_IN_TDC) != 0u) {
                c->phase = CTL_DOWN;
            } else {
                /* a start below TDC first returns the ram to the top (O2: ram stopped mid-way) */
                c->phase = CTL_BACK_TO_TDC;
            }
        }
        break;
    case CTL_WAIT_RELEASE:
        /* the stop left the hands down; once both are released, ready for a new start (the new
         * start below the top first returns the ram to TDC) */
        if (hands_up(in)) {
            c->phase = CTL_IDLE;
        }
        break;
    case CTL_BACK_TO_TDC:
        if ((in & PG_IN_TDC) != 0u) {
            if (hands_start(in) && ossd_ok(in)) {
                c->phase = CTL_DOWN;
            } else {
                c->phase = CTL_IDLE;
            }
        }
        break;
    case CTL_DOWN:
        if ((in & PG_IN_BDC) != 0u) {
            c->phase = CTL_DWELL;
            c->t_ms = t_ms;
            c->down_at = 0u;
        } else if ((in & PG_IN_MUTE_ZONE) == 0u &&
                   (!ossd_ok(in) || (in & PG_IN_TH_L_NO) == 0u || (in & PG_IN_TH_R_NO) == 0u)) {
            /* stopped below the top: the valves stay off until the hands are released and a
             * new two-hand start first returns the ram to TDC (CTL_WAIT_RELEASE) */
            c->phase = CTL_WAIT_RELEASE;
        }
        break;
    case CTL_DWELL:
        if (t_ms - c->t_ms >= DWELL_US / 1000u) {
            c->phase = CTL_UP;
            c->t_ms = t_ms;
        }
        break;
    case CTL_UP:
        /* the return ends at TDC; O2's new start stands there on the same INPUT */
        if ((in & PG_IN_TDC) != 0u) {
            if (hands_start(in) && ossd_ok(in)) {
                c->phase = CTL_DOWN;
                c->down_at = 0u;
            } else {
                c->phase = CTL_IDLE;
            }
        }
        break;
    default:
        break;
    }
}

static void ctl_outputs(const struct ctl *c, bool *down, bool *up)
{
    *down = c->phase == CTL_DOWN;
    /* up is A's valve only: B's is not wired (spec section 3) */
    *up = ch == 0u && (c->phase == CTL_UP || c->phase == CTL_BACK_TO_TDC);
}

#if defined(PG_FAKE_OUTPUT_FAULTS) && PG_FAKE_OUTPUT_FAULTS
static bool seq_fault_done;
static bool crc_fault_done;
#endif

static void send_outputs(uint64_t now)
{
    uint8_t outputs = 0u;

    if (valve_down) {
        outputs |= OUT_VALVE_DOWN;
    }
    if (valve_up) {
        outputs |= OUT_VALVE_UP;
    }
    struct pg_output_pdu pdu = {.seq = out_seq, .outputs = outputs, .ch_status = CH_STATUS_IDLE};
    uint8_t pdu_bytes[PG_OUTPUT_LEN];
    uint8_t frame[PG_MAX_FRAME];
    size_t n;

#if defined(PG_FAKE_OUTPUT_FAULTS) && PG_FAKE_OUTPUT_FAULTS
    uint64_t rel = now - boot_us;

    if (ch == 0u && rel >= FAULT_HOLD_REL_US && rel < FAULT_HOLD_REL_US + HOLD_FAULT_US) {
        out_seq++;
        return;
    }
    if (ch == 0u && rel >= FAULT_SEQ_REL_US && !seq_fault_done) {
        seq_fault_done = true;
        out_seq++;
        return;
    }
#endif
    pg_output_pack(&pdu, out_conn[ch], pdu_bytes);
#if defined(PG_FAKE_OUTPUT_FAULTS) && PG_FAKE_OUTPUT_FAULTS
    if (ch == 1u && rel >= FAULT_CRC_REL_US && !crc_fault_done) {
        crc_fault_done = true;
        pdu_bytes[2] ^= 0x01u;
    }
#endif
    n = pg_frame_build(PG_ADDR_IO, ch_addr[ch], PG_TYPE_OUTPUT, pdu_bytes, sizeof(pdu_bytes), frame);
    pg_node_tx_frame(frame, n);
    /* one line per OUTPUT telegram: the evidence of when this machine last sent (X1) */
    log_post("OUT %llu ch=%c out=%02x seq=%u", (unsigned long long)now, ch_name[ch], (unsigned)outputs,
             (unsigned)out_seq);
    out_seq++;
}

static struct ctl ctl;

static void handle_frame(const struct pg_frame *f, uint64_t now)
{
    if (f->type != PG_TYPE_INPUT || f->src != PG_ADDR_IO || f->dst != ch_addr[ch]) {
        return;
    }
    enum pg_rx_result r = pg_rx_accept(&in_rx, f->payload, f->payload_len, now);

    if (r != PG_RX_VALID) {
        log_post("FAKE %llu rx=%c error=%s", (unsigned long long)now, ch_name[ch],
                 err_name(r == PG_RX_CRC ? PG_ERR_CRC : PG_ERR_SEQUENCE));
        /* any error passivates the channel: valves off, and they stay off until the reset
         * falling edge and two valid telegrams again (spec section 3) */
        valve_down = false;
        valve_up = false;
        passivated = true;
        ctl = (struct ctl){0};
        return;
    }
    struct pg_input_pdu pdu;

    if (pg_input_unpack(f->payload, f->payload_len, in_conn[ch], &pdu)) {
        last_inputs = pdu.inputs;
        have_inputs = true;
    }
}

static void work_entry(void *a, void *b, void *c)
{
    uint8_t payload_copy[PG_MAX_PAYLOAD];

    ARG_UNUSED(a);
    ARG_UNUSED(b);
    ARG_UNUSED(c);
    /* One network line (USART1) carries the plant's INPUT and this channel's OUTPUT. */
    pg_node_init();
    {
        uint32_t role = *(const volatile uint32_t *)ROLE_ADDR;

        if (role == ROLE_A || role == ROLE_B) {
            ch = role == ROLE_B ? 1u : 0u;
            role_ok = true;
        } else {
            role_ok = false;
            ch = 0u;
            log_post("PG_FATAL identity role=0x%08x", (unsigned)role);
        }
    }
    boot_us = pg_now_us();
    last_tx_us = boot_us;
    pg_rx_init(&in_rx, in_conn[ch], (uint32_t)boot_us);
    out_seq = 0u;
    last_inputs = 0u;
    have_inputs = false;
    log_post("FAKE %llu role=%c", (unsigned long long)boot_us, role_ok ? ch_name[ch] : '-');

    while (true) {
        struct pg_frame f;
        uint64_t now;

        k_usleep(WORK_LOOP_US);
        now = pg_now_us();
        if (!role_ok) {
            /* not a channel: valve off (send_outputs already sends 0), nothing else */
            if (now - last_tx_us >= TX_PERIOD_US) {
                last_tx_us += TX_PERIOD_US;
                if (now - last_tx_us >= TX_PERIOD_US) {
                    last_tx_us = now; /* far behind: no burst */
                }
                send_outputs(now);
            }
            while (pg_node_tx_pending()) {
                pg_node_tx_pop();
            }
            continue;
        }
        while (pg_node_poll_rx(&f, payload_copy)) {
            handle_frame(&f, now);
        }
        if (pg_rx_poll_timeout(&in_rx, now)) {
            log_post("FAKE %llu rx=%c error=timeout", (unsigned long long)now, ch_name[ch]);
            valve_down = false;
            valve_up = false;
            passivated = true;
            ctl = (struct ctl){0};
        }
        if (have_inputs) {
            bool reset = (last_inputs & PG_IN_RESET) != 0u;

            if (passivated && prev_reset && !reset) {
                /* reset falling edge: the channel reintegrates once the connection has its two
                 * valid telegrams again (pg_rx_enabled) */
                if (pg_rx_enabled(&in_rx)) {
                    passivated = false;
                    ctl = (struct ctl){0};
                }
            }
            prev_reset = reset;
        }
        if (have_inputs && !passivated && pg_rx_enabled(&in_rx)) {
            bool down;
            bool up;

            ctl_step(&ctl, last_inputs, (uint32_t)(now / 1000u));
            ctl_outputs(&ctl, &down, &up);
            valve_down = down;
            valve_up = up;
        } else {
            valve_down = false;
            valve_up = false;
        }
        if (now - last_tx_us >= TX_PERIOD_US) {
            last_tx_us += TX_PERIOD_US;
            if (now - last_tx_us >= TX_PERIOD_US) {
                last_tx_us = now; /* far behind: no burst */
            }
            send_outputs(now);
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