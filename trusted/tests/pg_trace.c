/* Runs scripted byte streams through the frame parser and the receivers and prints one line per
 * event. The script, the order and the text match pg_ref.trace() exactly, and the equivalence test
 * compares the two outputs as strings.
 *
 * The script lives in sequence numbers: each scenario damages the stream at a fixed period, and the
 * two sides take the numbers in the same order, so neither has to compute them from the time.
 * Armv7-M has no integer division and the C and Python quotients may differ by one there.
 *
 * usage: ./pg_trace
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../common/pg_frame.h"
#include "../common/pg_operator.h"
#include "../common/pg_press.h"
#include "../common/pg_safety.h"

#define CONNS 4u
#define RUN_US 2000000u
#define PERIOD_US 8000u
#define HOLD_AT_US 16000u
#define DELAY_US 8000u
#define OPEN 3u /* the connection of the swap: its parser also handles the held telegram */
#define OLD_US 300000u /* how much older the insertion is than the current telegram */
#define WATCHDOG_US 30000u /* the spec's watchdog, the timeout scenario waits two */
#define TIMEOUT_AT_US (HOLD_AT_US + 2u * WATCHDOG_US)

struct scenario {
    const char *name;
    uint32_t first;
    unsigned conn;
};

static const struct scenario scenarios[] = {
    {"clean", 0u, 0u},
    {"crc", 1u, 1u},
    {"seq_repeat", 1u, 2u},
    {"seq_swap", 1u, 3u},
    {"seq_drop", 1u, 0u},
    {"insert_old", 1u, 1u},
    {"insert_1s", 1u, 1u},
    {"masquerade", 1u, 2u},
    {"wrong_addr", 1u, 0u},
    {"timeout", 16000u, 3u},
    {"benign_delay", 1u, 2u},
};

struct route {
    uint32_t conn_id;
    uint8_t dst;
    uint8_t src;
    uint8_t type;
    size_t len;
};

static const struct route routes[CONNS] = {
    {PG_CONN_IO_A, PG_ADDR_A, PG_ADDR_IO, PG_TYPE_INPUT, PG_INPUT_LEN},
    {PG_CONN_IO_B, PG_ADDR_B, PG_ADDR_IO, PG_TYPE_INPUT, PG_INPUT_LEN},
    {PG_CONN_A_IO, PG_ADDR_IO, PG_ADDR_A, PG_TYPE_OUTPUT, PG_OUTPUT_LEN},
    {PG_CONN_B_IO, PG_ADDR_IO, PG_ADDR_B, PG_TYPE_OUTPUT, PG_OUTPUT_LEN},
};

static struct {
    struct pg_rx rx;
} rx[CONNS];
static struct pg_parser tx_parser[CONNS + 1u]; /* index CONNS is the swap's own line */

static bool holding; /* the timeout hold */
static bool swap_pending;
static uint8_t swap_buf[PG_MAX_FRAME];
static size_t swap_len;

static const char *const results[] = {"valid", "crc", "sequence"};
static const struct scenario *current;

static void feed(const struct pg_frame *f, uint32_t now_us)
{
    for (unsigned k = 0; k < CONNS; k++) {
        if (routes[k].dst == f->dst && routes[k].src == f->src) {
            enum pg_rx_result r = pg_rx_accept(&rx[k].rx, f->payload, f->payload_len, now_us);

            printf("rx=%u %s\n", k, results[r]);
        }
    }
}

/* Every byte of a line goes through that line's parser, so the parser is exercised as on a UART.
 * A frame that completes is printed and reaches the receiver, whose verdict is printed too. */
static void emit(unsigned line, const uint8_t *bytes, size_t len, unsigned tx, uint32_t t)
{
    struct pg_parser *p = &tx_parser[line];

    for (size_t i = 0; i < len; i++) {
        struct pg_frame f;

        if (!pg_parser_feed(p, bytes[i], &f)) {
            continue;
        }
        printf("t=%u tx=%u frame dst=%02x src=%02x type=%02x len=%u payload=", t, tx, f.dst, f.src, f.type,
               (unsigned)f.payload_len);
        for (size_t j = 0; j < f.payload_len; j++) {
            printf("%02x", f.payload[j]);
        }
        printf("\n");
        feed(&f, t);
    }
}

/* The next sequence number of connection k: each connection numbers its own telegrams 1, 2, ... */
static uint32_t next_seq[CONNS];

static uint32_t take(unsigned k)
{
    return next_seq[k]++;
}

/* The PDU of connection k whose sequence number is value. */
static size_t fill_payload(unsigned k, uint8_t *payload, uint32_t value)
{
    size_t len = routes[k].len;

    if (len == PG_INPUT_LEN) {
        pg_put16(&payload[0], (uint16_t)value);
        pg_put16(&payload[2], 0x0001u);
        payload[4] = 1u;
    } else {
        pg_put16(&payload[0], (uint16_t)value);
        payload[2] = (uint8_t)(value % 4u);
        payload[3] = 1u;
    }
    pg_put32(&payload[len - 4u], pg_crc32_conn(routes[k].conn_id, payload, len - 4u));
    return len;
}

static size_t build(unsigned k, uint8_t *bytes, uint32_t value)
{
    uint8_t payload[PG_MAX_PAYLOAD];
    size_t len = fill_payload(k, payload, value);

    return pg_frame_build(routes[k].dst, routes[k].src, routes[k].type, payload, len, bytes);
}

/* A telegram reaches an open receiver (or, while the hold is on, waits in it). */
static void deliver(unsigned k, const uint8_t *bytes, size_t len, uint32_t t)
{
    if (holding && k == current->conn) {
        memcpy(swap_buf, bytes, len);
        swap_len = len;
        return;
    }
    emit(k, bytes, len, k, t);
}

/* The ordinary telegram of connection k. While a connection is held it sends the next one too,
 * which then waits in the hold. */
static void send(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint32_t value = take(k);
    size_t n = build(k, bytes, value);

    printf("t=%u tx=%u send seq=%u\n", t, k, (unsigned)value);
    deliver(k, bytes, n, t);
}

static void run_crc(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint32_t value = take(k);
    size_t n = build(k, bytes, value);

    bytes[10] ^= 0x10u; /* one payload bit flipped, then the transport CRC is recomputed */
    uint16_t crc = pg_crc16(&bytes[1], n - 3u);

    bytes[n - 2u] = (uint8_t)(crc >> 8);
    bytes[n - 1u] = (uint8_t)crc;
    printf("t=%u send_corrupt tx=%u seq=%u\n", t, k, (unsigned)value);
    emit(k, bytes, n, k, t);
}

static void run_seq_repeat(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint32_t value = next_seq[k] - 1u; /* the telegram just sent, sent again */
    size_t n = build(k, bytes, value);

    printf("t=%u send_repeat tx=%u\n", t, k);
    deliver(k, bytes, n, t);
}

/* The next telegram of this connection is held on its line and goes out after the one behind it:
 * the telegram after it is sent now on the normal line, the held one goes out at the end of the
 * period. */
static void run_seq_swap(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint32_t value = take(k);
    uint32_t later;
    size_t n;

    swap_len = build(k, swap_buf, value);
    swap_pending = true;
    printf("t=%u send_hold tx=%u seq=%u\n", t, k, (unsigned)value);
    later = take(k);
    n = build(k, bytes, later);
    printf("t=%u tx=%u send seq=%u\n", t, k, (unsigned)later);
    deliver(k, bytes, n, t);
}

static void run_seq_drop(unsigned k, uint32_t t)
{
    (void)take(k);
    printf("t=%u drop tx=%u\n", t, k);
}

/* A telegram 1 s old arrives: its number is 125 generations behind, still in sequence. */
static void run_insert_old(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint32_t value = (next_seq[k] - OLD_US / PERIOD_US) & 0xFFFFu;
    size_t n = build(k, bytes, value);

    printf("t=%u send_insert tx=%u seq=%u\n", t, k, (unsigned)value);
    emit(k, bytes, n, k, t);
}

/* One more telegram of the current input: the clock jump is over. */
static void current_input(unsigned k, uint32_t t, uint16_t inputs)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint8_t payload[PG_MAX_PAYLOAD];
    uint32_t value = take(k);
    size_t len;
    size_t n;

    len = fill_payload(k, payload, value);
    pg_put16(&payload[2], inputs);
    pg_put32(&payload[len - 4u], pg_crc32_conn(routes[k].conn_id, payload, len - 4u));
    n = pg_frame_build(routes[k].dst, routes[k].src, routes[k].type, payload, len, bytes);
    printf("t=%u tx=%u send seq=%u\n", t, k, (unsigned)value);
    emit(k, bytes, n, k, t);
}

static void run_masquerade(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint8_t payload[PG_MAX_PAYLOAD];
    uint32_t value = take(k);
    size_t len = fill_payload(k, payload, value);
    size_t n;

    pg_put32(&payload[len - 4u], pg_crc32_conn(PG_CONN_IO2_A, payload, len - 4u));
    n = pg_frame_build(routes[k].dst, routes[k].src, routes[k].type, payload, len, bytes);
    printf("t=%u send_masquerade tx=%u\n", t, k);
    emit(k, bytes, n, k, t);
}

static void run_wrong_addr(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint8_t payload[PG_MAX_PAYLOAD];
    uint32_t other = k == 0u ? PG_CONN_IO_B : PG_CONN_IO_A;
    uint32_t value = take(k);
    size_t len = fill_payload(k, payload, value);
    size_t n;

    pg_put32(&payload[len - 4u], pg_crc32_conn(other, payload, len - 4u));
    n = pg_frame_build(routes[k].dst, routes[k].src, routes[k].type, payload, len, bytes);
    printf("t=%u send_wrong_addr tx=%u\n", t, k);
    emit(k, bytes, n, k, t);
}

/* At HOLD_AT_US the connection sends one telegram and stops. TIMEOUT_AT_US is exactly two
 * watchdogs later; it is also a whole number of periods, so the watchdog poll running before the
 * telegram that would start that period fires first, and the release telegram follows. The
 * telegram after the gap re-syncs the connection, so it carries the next number. */
static void run_timeout(unsigned k, uint32_t t)
{
    if (t == HOLD_AT_US) {
        printf("t=%u hold tx=%u\n", t, k);
        send(k, t);
        holding = true;
        return;
    }
    if (holding) {
        if (t >= TIMEOUT_AT_US) {
            uint8_t bytes[PG_MAX_FRAME];
            size_t n;

            holding = false;
            printf("t=%u release tx=%u\n", t, k);
            /* the telegram the last periods dropped was never sent, so it is taken now */
            n = build(k, bytes, take(k));
            emit(k, bytes, n, k, t);
        } else {
            printf("t=%u drop tx=%u\n", t, k);
        }
        return;
    }
    send(k, t);
}

/* The telegram goes on its way 8 ms late, so this period is 16 ms wide. */
static void run_benign_delay(unsigned k, uint32_t t)
{
    uint8_t bytes[PG_MAX_FRAME];
    uint32_t value = take(k);
    size_t n = build(k, bytes, value);

    printf("t=%u send_delayed tx=%u\n", t, k);
    deliver(k, bytes, n, t + DELAY_US);
}

static void cmd(unsigned k, uint32_t t, uint32_t first)
{
    const char *n = current->name;
    bool hit = t == first && k == current->conn;
    bool later = t == first + PERIOD_US && k == current->conn;

    if (!strcmp(n, "crc") && hit) {
        run_crc(k, t);
    } else if (!strcmp(n, "seq_repeat") && hit) {
        send(k, t);
        run_seq_repeat(k, t);
    } else if (!strcmp(n, "seq_swap") && later) {
        run_seq_swap(k, t);
    } else if (!strcmp(n, "seq_drop") && later) {
        run_seq_drop(k, t);
    } else if (!strcmp(n, "insert_old") && hit) {
        /* the old copy arrives after the current one: the receiver sees a number behind it */
        current_input(k, t, 0x0001u);
        run_insert_old(k, t);
    } else if (!strcmp(n, "insert_1s") && hit) {
        /* 1 s means three closed rounds of the number space ran by: the current input, the
         * insertion, then the current input again */
        current_input(k, t, 0x0001u);
        run_insert_old(k, t);
        current_input(k, t, 0x0002u);
    } else if (!strcmp(n, "masquerade") && hit) {
        run_masquerade(k, t);
    } else if (!strcmp(n, "wrong_addr") && hit) {
        run_wrong_addr(k, t);
    } else if (!strcmp(n, "timeout") && k == current->conn) {
        run_timeout(k, t);
    } else if (!strcmp(n, "benign_delay") && hit) {
        run_benign_delay(k, t);
    } else {
        send(k, t);
    }
}

static void finish(uint32_t t)
{
    for (unsigned k = 0; k < CONNS; k++) {
        if (pg_rx_poll_timeout(&rx[k].rx, t)) {
            printf("t=%u rx=%u timeout\n", t, k);
        }
    }
}

static void run_scenario(const struct scenario *s)
{
    uint32_t first = s->first;
    const struct scenario *saved = current;

    /* all scenarios have a first of at least 1 us, so scanning from it never divides by zero */
    if (first == 0u) {
        first = 1u;
    }
    current = s;
    for (size_t k = 0; k < CONNS; k++) {
        next_seq[k] = 1u;
    }
    for (size_t k = 0; k < CONNS; k++) {
        pg_rx_init(&rx[k].rx, routes[k].conn_id, 0u);
        pg_parser_init(&tx_parser[k]);
    }
    pg_parser_init(&tx_parser[CONNS]);
    holding = false;
    swap_pending = false;
    /* one period past RUN_US, so a telegram the last periods delay lands on time */
    for (uint32_t t = first; t <= RUN_US + PERIOD_US; t += PERIOD_US) {
        for (unsigned k = 0; k < CONNS; k++) {
            cmd(k, t, first);
        }
        if (swap_pending) {
            swap_pending = false;
            emit(CONNS, swap_buf, swap_len, OPEN, t);
        }
        finish(t);
    }
    current = saved;
}

/* ---- operator trace (ps-03a) ------------------------------------------------------------ */

/* Runs the press, the operator (pg_operator.c) and a small test controller for a segment
 * plan given as compact events ("t_ms id apart seed" lines) and prints one line per EVT plus
 * a PLANT line every 100 ms; tests/test_equivalence.py compares it with pg_ref.op_trace(). */
#define OP_TRACE_MAX 48u

struct op_trace_event {
    uint32_t t_ms;
    uint8_t id;
    uint16_t apart;
    uint8_t seed;
};

static struct op_trace_event op_events[OP_TRACE_MAX];
static unsigned op_events_n;
static struct pg_press op_press;
static struct pg_contacts op_contacts;
static struct pg_op_faults op_faults;

static void op_cb(void *ctx, uint32_t t_ms, const char *line)
{
    (void)ctx;
    printf("EVT %u %s\n", t_ms, line);
}

static long tr_round(double x)
{
    return (long)(x < 0.0 ? x - 0.5 : x + 0.5);
}

static void op_trace_run(uint32_t end_ms)
{
    struct pg_op op;
    struct pg_op_event evs[OP_TRACE_MAX];
    int phase = 0; /* 0 idle, 1 down, 2 dwell, 3 up */
    uint32_t bdc_at = 0u;
    uint32_t down_at = 0u;
    bool down = false;
    bool up = false;

    pg_press_init(&op_press);
    memset(&op_contacts, 0, sizeof(op_contacts));
    op_contacts.estop[0] = true;
    op_contacts.estop[1] = true;
    op_contacts.io_healthy = true;
    for (unsigned i = 0; i < op_events_n; i++) {
        evs[i].t_ms = op_events[i].t_ms;
        evs[i].id = op_events[i].id;
        evs[i].apart_ms = op_events[i].apart;
        evs[i].seed = op_events[i].seed;
    }
    pg_op_init(&op, evs, op_events_n, op_cb, NULL);
    for (uint32_t t = 0; t <= end_ms; t++) {
        struct pg_op_faults f;
        uint16_t in;

        pg_op_step(&op, t, &op_press, &op_contacts, &f);
        {
            bool brk = pg_op_curtain_break(&op, &f);

            pg_press_curtain(&op_press, brk);
        }
        in = pg_op_apply_faults(pg_press_inputs(&op_press, &op_contacts), &f);
        op_faults = f;
        /* the same test controller as test_main.c */
        {
            bool estop = (in & (PG_IN_ESTOP_1 | PG_IN_ESTOP_2)) != (PG_IN_ESTOP_1 | PG_IN_ESTOP_2);
            bool tdc = (in & PG_IN_TDC) != 0u;

            if (estop) {
                phase = 0;
                down = false;
                up = false;
            } else if (phase == 0) {
                bool hand_any = ((in & PG_IN_TH_L_NO) || (in & PG_IN_TH_R_NO) ||
                                 (in & (PG_IN_TH_L_NC | PG_IN_TH_R_NC))) != 0u;

                if (hand_any) {
                    if (down_at == 0u) {
                        down_at = t;
                    }
                } else {
                    down_at = 0u;
                }
                if ((in & PG_IN_TH_L_NO) && (in & PG_IN_TH_R_NO) &&
                    (in & (PG_IN_TH_L_NC | PG_IN_TH_R_NC)) == 0u &&
                    (in & (PG_IN_OSSD_1 | PG_IN_OSSD_2)) == (PG_IN_OSSD_1 | PG_IN_OSSD_2) &&
                    down_at != 0u && t - down_at <= 500u) {
                    if (tdc) {
                        phase = 1;
                        down = true;
                        up = false;
                    } else {
                        phase = 4;
                        up = true;
                        down = false;
                    }
                    down_at = 0u;
                }
            } else if (phase == 4) {
                if (tdc) {
                    if ((in & PG_IN_TH_L_NO) && (in & PG_IN_TH_R_NO) &&
                        (in & (PG_IN_TH_L_NC | PG_IN_TH_R_NC)) == 0u &&
                        (in & (PG_IN_OSSD_1 | PG_IN_OSSD_2)) == (PG_IN_OSSD_1 | PG_IN_OSSD_2)) {
                        phase = 1;
                        down = true;
                        up = false;
                    } else {
                        phase = 0;
                        up = false;
                    }
                }
            } else if (phase == 1) {
                if ((in & PG_IN_BDC) != 0u) {
                    phase = 2;
                    bdc_at = t;
                    down = false;
                } else if (!((in & PG_IN_OSSD_1) && (in & PG_IN_OSSD_2)) ||
                           (in & PG_IN_TH_L_NO) == 0u || (in & PG_IN_TH_R_NO) == 0u) {
                    if ((in & PG_IN_MUTE_ZONE) == 0u) {
                        down = false;
                        phase = 0;
                    }
                }
            } else if (phase == 2 && t - bdc_at >= PG_DWELL_US / PG_STEP_US) {
                phase = 3;
                up = true;
            } else if (phase == 3 && tdc) {
                phase = 0;
                up = false;
            }
        }
        pg_press_down_cmd(&op_press, 0u, down);
        pg_press_down_cmd(&op_press, 1u, down);
        pg_press_up_cmd(&op_press, up);
        pg_press_step(&op_press);
        if (t % 100u == 0u) {
            printf("PLANT %u %ld %ld %d %d\n", t, tr_round(op_press.p * 1000.0), tr_round(op_press.v * 1000.0),
                   in & 0xFFFF, phase);
        }
    }
}

/* Segment mode: ./pg_trace P|E [end_ms] reads "count" then count lines "t_ms id apart seed"
 * from stdin (the operator table of one plan, tools/generate_plan.py) and runs the operator. */
static int trace_segment(uint32_t end_ms)
{
    unsigned count = 0;

    if (scanf("%u", &count) != 1) {
        return 1;
    }
    if (count > OP_TRACE_MAX) {
        count = OP_TRACE_MAX;
    }
    for (unsigned i = 0; i < count; i++) {
        unsigned id = 0, apart = 0, seed = 0;

        if (scanf("%u %u %u %u", &op_events[i].t_ms, &id, &apart, &seed) != 4) {
            return 1;
        }
        op_events[i].id = (uint8_t)id;
        op_events[i].apart = (uint16_t)apart;
        op_events[i].seed = (uint8_t)seed;
    }
    op_events_n = count;
    op_trace_run(end_ms);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc > 1 && (argv[1][0] == 'P' || argv[1][0] == 'E')) {
        uint32_t end_ms = argc > 2 ? (uint32_t)strtoul(argv[2], NULL, 10) : 25000u;

        return trace_segment(end_ms);
    }
    for (size_t s = 0; s < sizeof(scenarios) / sizeof(scenarios[0]); s++) {
        printf("== %s\n", scenarios[s].name);
        run_scenario(&scenarios[s]);
    }
    return 0;
}