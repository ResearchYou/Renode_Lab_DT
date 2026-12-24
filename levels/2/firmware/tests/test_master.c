/* Sample tests of transact.c and sched.c on a fake clock and a fake bus (problem.md, "The
 * transaction" and "The schedule"). They hold the rules, not your design. */
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "actions.h"
#include "bus_uart.h"
#include "modbus.h"
#include "registers.h"
#include "sched.h"
#include "transact.h"

#define SEC 1000000u
#define REPLY_US 15000u
#define LOG_MAX 4000u

enum answer { GOOD, SILENT, BAD_CRC, BUSY };

uint64_t fake_now_us = 1000u;

static int failures;
static enum answer next_answer[MB_UNITS_MAX][4]; /* the answers to the next requests, then GOOD */
static bool silent[MB_UNITS_MAX];
static struct {
    uint64_t at_us;
    uint8_t unit;
} sent[LOG_MAX];
static size_t sent_count;
static uint8_t request[MB_REQ_MAX];

static void check(const char *function, bool ok, const char *what)
{
    if (!ok) {
        printf("FAIL %s: %s\n", function, what);
        failures++;
    }
}

/* --- the bus: only what transact.c may use of it --- */

void bus_flush(void)
{
}

uint64_t bus_send(const uint8_t *frame, size_t len)
{
    fake_now_us += 2005u;
    memcpy(request, frame, len < sizeof(request) ? len : sizeof(request));
    if (sent_count < LOG_MAX) {
        sent[sent_count].at_us = fake_now_us;
        sent[sent_count++].unit = frame[0];
    }
    return fake_now_us;
}

size_t bus_read_frame(uint8_t *buf, size_t max, uint64_t timeout_us, bool *broken)
{
    uint8_t unit = request[0];
    enum answer answer = silent[unit] ? SILENT : next_answer[unit][0];
    uint8_t frame[MB_RESP_MAX] = {unit, request[1]};
    size_t len;

    *broken = false;
    if (!silent[unit]) {
        memmove(&next_answer[unit][0], &next_answer[unit][1], 3u * sizeof(next_answer[unit][0]));
        next_answer[unit][3] = GOOD;
    }
    if (answer == SILENT || timeout_us < REPLY_US) {
        fake_now_us += timeout_us;
        return 0u;
    }
    fake_now_us += REPLY_US;
    if (answer == BUSY) {
        frame[1] |= FC_EXCEPTION_BIT;
        frame[2] = MB_EX_BUSY;
        len = 3u;
    } else if (request[1] == FC_READ_INPUT) {
        frame[2] = (uint8_t)(2u * request[5]);
        len = 3u + frame[2];
    } else {
        memcpy(frame, request, 6u);
        len = 6u;
    }
    uint16_t crc = mb_crc16(frame, len);

    frame[len++] = (uint8_t)(crc & 0xFFu);
    frame[len++] = (uint8_t)(crc >> 8);
    if (answer == BAD_CRC) {
        frame[len - 1u] ^= 0x55u;
    }
    if (len > max) {
        return 0u;
    }
    memcpy(buf, frame, len);
    return len;
}

/* --- the actions: one request each --- */

static enum tx_result ask(uint8_t unit, uint8_t fc, bool (*valid)(const uint8_t *, size_t, void *), void *ctx)
{
    uint8_t req[MB_REQ_MAX], resp[MB_RESP_MAX], exception = 0u;
    size_t got = 0u, len = mb_build_request(unit, fc, 0u, 1u, NULL, req, sizeof(req));
    enum tx_result result = mb_transact(unit, req, len, resp, sizeof(resp), &got, &exception, valid, ctx, true);

    if (result == TX_OK && (got < 7u || resp[0] != unit || resp[1] != fc)) {
        check("mb_transact", false, "TX_OK, but resp does not hold the good answer");
    }
    return result;
}

void action_poll_tank(void)
{
    (void)ask(UNIT_TANK, FC_READ_INPUT, NULL, NULL);
}

void action_poll_analyzer(void)
{
    (void)ask(UNIT_ANALYZER, FC_READ_INPUT, NULL, NULL);
}

void action_poll_pump(void)
{
    (void)ask(UNIT_VFD, FC_READ_INPUT, NULL, NULL);
}

void action_poll_dose(void)
{
    (void)ask(UNIT_DOSE, FC_READ_INPUT, NULL, NULL);
}

void action_hmi_write(void)
{
    (void)ask(UNIT_HMI, FC_WRITE_HOLDING, NULL, NULL);
}

void action_rewrite(uint8_t unit)
{
    (void)ask(unit, FC_WRITE_HOLDING, NULL, NULL);
}

/* --- helpers --- */

static void start(void)
{
    memset(next_answer, 0, sizeof(next_answer));
    memset(silent, 0, sizeof(silent));
    sent_count = 0u;
    tx_init();
    sched_init();
    for (uint8_t unit = 1u; unit < MB_UNITS_MAX; unit++) {
        sched_online_again(unit);
    }
}

/* What main.c does. */
static void run_for(uint64_t us)
{
    uint64_t end = fake_now_us + us;

    while (fake_now_us < end) {
        uint64_t due = sched_due();

        if (due <= fake_now_us) {
            uint64_t before = fake_now_us;

            (void)sched_run(due);
            fake_now_us += fake_now_us == before ? 100u : 0u; /* a schedule that runs nothing must not hang */
        } else {
            uint64_t wait = due - fake_now_us;

            fake_now_us += wait < 1000u ? 1000u : wait > 50000u ? 50000u : wait;
        }
    }
}

static unsigned count(uint8_t unit, uint64_t from, uint64_t to)
{
    unsigned n = 0u;

    for (size_t i = 0u; i < sent_count; i++) {
        n += sent[i].unit == unit && sent[i].at_us >= from && sent[i].at_us < to;
    }
    return n;
}

/* The longest time without a request to the unit. */
static uint64_t longest_gap(uint8_t unit, uint64_t from, uint64_t to)
{
    uint64_t last = from, longest = 0u;

    for (size_t i = 0u; i < sent_count; i++) {
        if (sent[i].unit == unit && sent[i].at_us >= from && sent[i].at_us < to) {
            longest = sent[i].at_us - last > longest ? sent[i].at_us - last : longest;
            last = sent[i].at_us;
        }
    }
    return to - last > longest ? to - last : longest;
}

/* --- tests --- */

static void test_answer(void)
{
    start();
    check("mb_transact", ask(UNIT_TANK, FC_READ_INPUT, NULL, NULL) == TX_OK, "a good answer is TX_OK");
    check("mb_transact", sent_count == 1u, "a good answer needs one request");
}

static void test_silence(void)
{
    start();
    silent[UNIT_ANALYZER] = true;
    check("mb_transact", ask(UNIT_ANALYZER, FC_READ_INPUT, NULL, NULL) == TX_TIMEOUT, "no answer is TX_TIMEOUT");
    check("mb_transact", sent_count == 3u, "a silent unit gets the request and two retries");
    for (size_t i = 1u; i < sent_count; i++) {
        uint64_t gap = sent[i].at_us - sent[i - 1u].at_us;

        check("mb_transact", gap >= 50000u && gap <= 200000u, "retries are 50..200 ms apart");
    }
    check("sched_offline", !sched_online(UNIT_ANALYZER), "after three requests without an answer the unit is offline");
    check("sched_offline", (sched_alarms() & ALARM_ANALYZER_OFFLINE) != 0u, "alarm bit 0 follows the analyzer");
    silent[UNIT_ANALYZER] = false;
    check("mb_transact", ask(UNIT_ANALYZER, FC_READ_INPUT, NULL, NULL) == TX_OK, "the unit answers again");
    check("sched_online_again", sched_online(UNIT_ANALYZER), "its first answer brings the unit back");
    check("sched_online_again", (sched_alarms() & ALARM_ANALYZER_OFFLINE) == 0u, "and clears alarm bit 0");
}

static bool second_time(const uint8_t *resp, size_t len, void *ctx)
{
    ARG_UNUSED(resp);
    ARG_UNUSED(len);
    return ++*(unsigned *)ctx > 1u;
}

static void test_bad_frames(void)
{
    unsigned calls = 0u;

    start();
    next_answer[UNIT_VFD][0] = BAD_CRC;
    check("mb_transact", ask(UNIT_VFD, FC_READ_INPUT, NULL, NULL) == TX_OK && sent_count == 2u,
          "a bad CRC is asked again");
    check("mb_transact", sent_count < 2u || sent[1].at_us - sent[0].at_us <= 300000u, "within 300 ms");
    check("mb_transact", sched_online(UNIT_VFD), "one bad CRC does not make a unit offline");
    start();
    check("mb_transact", ask(UNIT_VFD, FC_READ_INPUT, second_time, &calls) == TX_OK && sent_count == 2u,
          "an answer valid() refuses is asked again");
}

static void test_busy(void)
{
    start();
    next_answer[UNIT_DOSE][0] = BUSY;
    next_answer[UNIT_DOSE][1] = BUSY;
    check("mb_transact", ask(UNIT_DOSE, FC_WRITE_HOLDING, NULL, NULL) == TX_OK && sent_count == 3u,
          "a busy unit is asked again until it takes the write");
    for (size_t i = 1u; i < sent_count; i++) {
        check("mb_transact", sent[i].at_us - sent[i - 1u].at_us >= REPLY_US + 50000u, "50 ms after the busy answer or more");
    }
    check("mb_transact", sched_online(UNIT_DOSE), "a busy unit is online");
}

static void test_poll_table(void)
{
    uint64_t from, to;

    start();
    run_for(2u * SEC);
    from = fake_now_us;
    run_for(20u * SEC);
    to = fake_now_us;
    check("sched_run", count(UNIT_TANK, from, to) >= 90u && count(UNIT_ANALYZER, from, to) >= 90u,
          "units 3 and 4 are read every 200 ms");
    check("sched_run", longest_gap(UNIT_TANK, from, to) <= 280000u && longest_gap(UNIT_ANALYZER, from, to) <= 280000u,
          "units 3 and 4 never wait much longer than 200 ms");
    check("sched_run", count(UNIT_VFD, from, to) >= 38u, "unit 1 is read every 500 ms");
    check("sched_run", count(UNIT_DOSE, from, to) >= 18u, "unit 2 is polled every second");
    check("sched_run", count(UNIT_HMI, from, to) >= 18u && count(UNIT_HMI, from, to) <= 22u,
          "without alarm changes the HMI is written once per second");
    check("sched_run", sent_count < 12u * 22u + 60u, "nothing is polled much more often than the table says");
}

static void test_alarm_write(void)
{
    start();
    run_for(3u * SEC + 300000u);
    for (unsigned i = 0u; i < 8u; i++) {
        uint64_t at = fake_now_us;

        sched_alarm_changed();
        run_for(230000u);
        check("sched_alarm_changed", count(UNIT_HMI, at, at + 220000u) >= 1u, "the HMI is written within 200 ms");
        run_for(1130000u);
    }
}

static void test_outage(void)
{
    uint64_t from;

    start();
    run_for(3u * SEC);
    silent[UNIT_ANALYZER] = true;
    run_for(1u * SEC);
    from = fake_now_us;
    check("sched_run", !sched_online(UNIT_ANALYZER), "an analyzer silent for a second is offline");
    run_for(5u * SEC);
    check("sched_run", longest_gap(UNIT_ANALYZER, from, fake_now_us) <= 1200000u,
          "an offline unit is probed at most 1.2 s after the last request");
    check("sched_run", longest_gap(UNIT_TANK, from, fake_now_us) <= 700000u, "the other units are polled meanwhile");
    silent[UNIT_ANALYZER] = false;
    run_for(1300000u);
    check("sched_run", sched_online(UNIT_ANALYZER), "an analyzer that answers again is back within 1.3 s");
    from = fake_now_us;
    run_for(2u * SEC);
    check("sched_run", count(UNIT_ANALYZER, from, fake_now_us) >= 9u, "and is read every 200 ms again");
}

int main(void)
{
    static const struct {
        const char *label;
        void (*run)(void);
    } tests[] = {
        {"test_answer", test_answer},         {"test_silence", test_silence},
        {"test_bad_frames", test_bad_frames}, {"test_busy", test_busy},
        {"test_poll_table", test_poll_table}, {"test_alarm_write", test_alarm_write},
        {"test_outage", test_outage},
    };

    for (size_t i = 0; i < sizeof(tests) / sizeof(tests[0]); i++) {
        int before = failures;

        tests[i].run();
        printf("%s %s\n", failures == before ? "PASS" : "FAIL", tests[i].label);
    }
    if (failures != 0) {
        printf("test_master: %d failure(s)\n", failures);
        return 1;
    }
    printf("test_master: all pass\n");
    return 0;
}
