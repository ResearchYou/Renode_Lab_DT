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
#include <string.h>

#include "../common/pg_frame.h"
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

int main(void)
{
    for (size_t s = 0; s < sizeof(scenarios) / sizeof(scenarios[0]); s++) {
        printf("== %s\n", scenarios[s].name);
        run_scenario(&scenarios[s]);
    }
    return 0;
}