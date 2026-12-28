#!/usr/bin/env python3
"""Rebase the 32 level 2 rows on the new reference and add the eight deferred rows and the
on-target mutant of the new subject.  Writes trusted/mutations/l2/*.patch."""
from __future__ import annotations

import difflib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference/firmware-l2"
OUT = ROOT / "trusted/mutations/l2"

APP = (REF / "src/app.c").read_text()
PURE = (REF / "src/meter_pure.c").read_text()

DESC = {
    "answer_before_complete": "answer_before_complete (level 2): answers at the sixth byte",
    "busy_wait_to_the_grid": "busy_wait_to_the_grid (level 2): k_busy_wait over the last millisecond before a read",
    "change_loses_a_point": "change_loses_a_point (level 2): meter_grid_change starts the new grid one new period late",
    "change_loses_a_point_on_target": "change_loses_a_point_on_target (level 2): the fault of change_loses_a_point only under __arm__",
    "check_every_10ms": "check_every_10ms (level 2): a thread wakes every 10 ms to look",
    "count_once_per_interrupt": "count_once_per_interrupt (level 2): adds one, not the value read",
    "flag_checked_every_1ms": "flag_checked_every_1ms (level 2): looks for a frame, else k_msleep(1)",
    "flag_then_fixed_sleep": "flag_then_fixed_sleep (level 2): looks for a frame, else k_msleep(100)",
    "flag_then_sleep_to_next_read": "flag_then_sleep_to_next_read (level 2): looks for a frame, else sleeps to the next grid instant",
    "grid_from_boot": "grid_from_boot (level 2): multiples of the period since boot",
    "grid_timer_restarted_on_wake": "grid_timer_restarted_on_wake (level 2): the period timer restarted at every wake",
    "housekeeping_10ms": "housekeeping_10ms (level 2): a 10 ms k_timer left running",
    "main_parks_in_empty_loop": "main_parks_in_empty_loop (level 2): works from interrupts, main ends in for (;;);",
    "msleep1_poller": "msleep1_poller (level 2): uart_poll_in once a k_msleep(1), a byte a round",
    "new_grid_from_command": "new_grid_from_command (level 2): the new grid is counted from the instant of the command",
    "new_period_on_old_origin": "new_period_on_old_origin (level 2): t0 + n * new period",
    "nonce_ignored": "nonce_ignored (level 2): meter_build_answer writes nonce 0",
    "old_timer_left_armed": "old_timer_left_armed (level 2): a second timer is started, the first not stopped",
    "period_change_ignored": "period_change_ignored (level 2): the command is answered, the grid kept",
    "period_hard_coded": "period_hard_coded (level 2): 1000 ms in the source",
    "polled_flag": "polled_flag (level 2): the thread waits for its work in while (!flag) {}",
    "print_in_idle_loop": "print_in_idle_loop (level 2): printk in a loop that wakes every millisecond",
    "pulse_counted_twice": "pulse_counted_twice (level 2): counts the rounds of a loop that drains the register",
    "pulses_read_on_request": "pulses_read_on_request (level 2): the register is read only when a request asks, so it saturates at 15",
    "relative_sleep": "relative_sleep (level 2): the next read is one period of k_sleep after this one",
    "stale_temperature": "stale_temperature (level 2): answers with the value of one period ago",
    "temp_read_every_wake": "temp_read_every_wake (level 2): reads the sensor at every wake",
    "temp_read_on_request": "temp_read_on_request (level 2): reads the sensor while answering",
    "tickless_not_enabled": "tickless_not_enabled (level 2): app.conf leaves the periodic tick on",
    "uart_polled_by_timer": "uart_polled_by_timer (level 2): the UART drained by a 10 ms k_timer",
    "work_grows_with_history": "work_grows_with_history (level 2): every pulse interrupt recomputes the mean gap over all stored pulses",
    "yield_poller": "yield_poller (level 2): uart_poll_in with k_yield, never sleeps",
    "defer_answers_immediately": "defer_answers_immediately (level 2): command 3 is answered at once like a read",
    "defer_no_tick_pad": "defer_no_tick_pad (level 2): the due tick is one tick earlier (no pad)",
    "defer_early_half": "defer_early_half (level 2): answers after half of t",
    "defer_late_past_window": "defer_late_past_window (level 2): answers t + w + 2w",
    "defer_poll_1ms": "defer_poll_1ms (level 2): polls with k_msleep(1) while an answer is pending",
    "defer_blocks_other": "defer_blocks_other (level 2): the thread sleeps to due, ignoring frames",
    "defer_single_slot": "defer_single_slot (level 2): one pending slot, the second overwrites the first",
    "defer_ignores_cmd3": "defer_ignores_cmd3 (level 2): command 3 is not parsed (the starter's pure parser)",
    "defer_ignores_cmd3_on_target": "defer_ignores_cmd3_on_target (level 2): the fault of defer_ignores_cmd3 only under __arm__",
}

LOOP = APP[APP.index("void app_run(void)"):]
HEAD = APP[:APP.index("void app_run(void)")]


def sub(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (old[:80], text.count(old))
    return text.replace(old, new)


def loop_app(body: str, head: str = HEAD) -> str:
    return head + body


def waiting_loop(sleep: str, check_frames_first: bool = False) -> str:
    """The reference loop with a polling wait instead of k_poll, keeping grid and defer work."""
    a = "k_poll(ev, 2, K_FOREVER);"
    return sub(APP, a, sleep)


# --- app.c mutants ----------------------------------------------------------------------------
mut_app = {}

mut_app["answer_before_complete"] = sub(
    APP,
    "\trx[len++] = b;\n\tif (len == METER_REQ_LEN) {\n",
    "\trx[len++] = b;\n\tif (len == METER_REQ_LEN - 1) {\n"
    "\t\t/* the last byte is only the check value: work it out and answer now */\n"
    "\t\trx[len] = meter_crc8(rx, len);\n\t\tk_msgq_put(&frames, rx, K_NO_WAIT);\n"
    "\t}\n\tif (len == METER_REQ_LEN) {\n")

mut_app["busy_wait_to_the_grid"] = sub(
    sub(APP,
        "\tint64_t at = next_read;\n",
        "\tint64_t at = next_read - 2;\n"),
    "\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {\n\t\t\tif (now >= next_read) {",
    "\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {\n"
    "\t\t\tif (next_read <= now + 2) {\n"
    "\t\t\t\tk_busy_wait(1000); /* the last millisecond, to read on the instant */\n"
    "\t\t\t\tnow = k_uptime_ticks();\n"
    "\t\t\t}\n"
    "\t\t\tif (now >= next_read) {")

mut_app["check_every_10ms"] = sub(
    APP,
    "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n",
    "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n\n"
    "static void check_fn(void *a, void *b, void *c)\n{\n\tfor (;;) {\n\t\tk_msleep(10);\n"
    "\t\tif (k_msgq_num_used_get(&frames) > 0) {\n\t\t\tk_yield();\n\t\t}\n\t}\n}\n"
    "K_THREAD_DEFINE(checker, 512, check_fn, NULL, NULL, NULL, 5, 0, 0);\n")

mut_app["flag_checked_every_1ms"] = loop_app("""void app_run(void)
{
\tuint8_t frame[METER_REQ_LEN];

\tmeter_on_pulse(on_pulse);
\tmeter_on_byte(on_byte);
\tgrid.period = meter_period_ticks();
\tnext_read = grid.origin = meter_start();
\tfor (;;) {
\t\tif (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
\t\t\tanswer(frame);
\t\t\tcontinue;
\t\t}
\t\tint64_t now = k_uptime_ticks();
\t\tif (now >= next_read) {
\t\t\ttemperature = meter_temp_read();
\t\t\tnext_read = meter_grid_next(&grid, now);
\t\t}
\t\tuint16_t nonce;

\t\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\t\tstruct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

\t\t\tsend_answer(&rq);
\t\t}
\t\tk_msleep(1);
\t}
}
""")

mut_app["flag_then_fixed_sleep"] = loop_app("""void app_run(void)
{
\tuint8_t frame[METER_REQ_LEN];

\tmeter_on_pulse(on_pulse);
\tmeter_on_byte(on_byte);
\tgrid.period = meter_period_ticks();
\tnext_read = grid.origin = meter_start();
\tfor (;;) {
\t\tif (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
\t\t\tanswer(frame);
\t\t\tcontinue;
\t\t}
\t\tint64_t now = k_uptime_ticks();
\t\tif (now >= next_read) {
\t\t\ttemperature = meter_temp_read();
\t\t\tnext_read = meter_grid_next(&grid, now);
\t\t}
\t\tuint16_t nonce;

\t\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\t\tstruct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

\t\t\tsend_answer(&rq);
\t\t}
\t\tk_msleep(100);
\t}
}
""")

mut_app["flag_then_sleep_to_next_read"] = loop_app("""void app_run(void)
{
\tuint8_t frame[METER_REQ_LEN];

\tmeter_on_pulse(on_pulse);
\tmeter_on_byte(on_byte);
\tgrid.period = meter_period_ticks();
\tnext_read = grid.origin = meter_start();
\tfor (;;) {
\t\twhile (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
\t\t\tanswer(frame);
\t\t}
\t\tint64_t now = k_uptime_ticks();
\t\tif (now >= next_read) {
\t\t\ttemperature = meter_temp_read();
\t\t\tnext_read = meter_grid_next(&grid, now);
\t\t}
\t\tuint16_t nonce;

\t\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\t\tstruct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

\t\t\tsend_answer(&rq);
\t\t}
\t\tk_sleep(K_TIMEOUT_ABS_TICKS(next_read));
\t}
}
""")

mut_app["grid_from_boot"] = sub(
    APP,
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n",
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n"
    "\tgrid.origin = 0; /* every later instant: a multiple of the period */\n")

mut_app["grid_timer_restarted_on_wake"] = sub(
    sub(APP,
        "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n",
        "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n\n"
        "static uint32_t restart_ticks;\n\n"
        "static void on_pulse_restart(void)\n{\n\ton_pulse();\n"
        "\tk_timer_start(&grid_timer, K_TICKS(restart_ticks), K_NO_WAIT);\n}\n"),
    "\tmeter_on_pulse(on_pulse);\n",
    "\tmeter_on_pulse(on_pulse_restart);\n")

# restart also on message (the original fault: the period timer restarted at every wake)
mut_app["grid_timer_restarted_on_wake"] = sub(
    mut_app["grid_timer_restarted_on_wake"],
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n",
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n\trestart_ticks = grid.period;\n")
mut_app["grid_timer_restarted_on_wake"] = sub(
    mut_app["grid_timer_restarted_on_wake"],
    "\t\twhile (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {\n\t\t\tanswer(frame);\n\t\t}\n",
    "\t\twhile (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {\n\t\t\tanswer(frame);\n"
    "\t\t\trestart_ticks = grid.period;\n\t\t\tk_timer_start(&grid_timer, K_TICKS(restart_ticks), K_NO_WAIT);\n\t\t}\n")

mut_app["housekeeping_10ms"] = sub(
    sub(APP,
        "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n",
        "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n\n"
        "static void on_house(struct k_timer *t)\n{\n}\n"
        "static K_TIMER_DEFINE(house_timer, on_house, NULL);\n"),
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n",
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n"
    "\tk_timer_start(&house_timer, K_MSEC(10), K_MSEC(10));\n")

mut_app["main_parks_in_empty_loop"] = loop_app("""void app_run(void)
{
\tgrid.period = meter_period_ticks();
\tmeter_on_pulse(on_pulse);
\tmeter_on_byte(on_byte);
\tnext_read = grid.origin = meter_start();
\tarm_timer();
\tfor (;;) {
\t}
}
""", HEAD.replace("K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);\n", "")
         .replace("static K_SEM_DEFINE(grid_due, 0, 1);\n", "")
         .replace("""static void on_byte(uint8_t b)
{
\tstatic uint8_t rx[METER_REQ_LEN];
\tstatic size_t len;

\tif (len == 0 && b != METER_REQ_SOF) {
\t\treturn;
\t}
\trx[len++] = b;
\tif (len == METER_REQ_LEN) {
\t\tlen = 0;
\t\tk_msgq_put(&frames, rx, K_NO_WAIT);
\t}
}
""", """static void answer(const uint8_t *frame);
static void arm_timer(void);

static void on_byte(uint8_t b)
{
\tstatic uint8_t rx[METER_REQ_LEN];
\tstatic size_t len;

\tif (len == 0 && b != METER_REQ_SOF) {
\t\treturn;
\t}
\trx[len++] = b;
\tif (len == METER_REQ_LEN) {
\t\tlen = 0;
\t\tanswer(rx);
\t}
}
""").replace("""static void on_grid(struct k_timer *t)
{
\tk_sem_give(&grid_due);
}
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);
""", """static void on_grid(struct k_timer *t)
{
\tint64_t now = k_uptime_ticks();

\tif (now >= next_read) {
\t\ttemperature = meter_temp_read();
\t\tnext_read = meter_grid_next(&grid, now);
\t}
\tuint16_t nonce;

\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\tstruct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

\t\tsend_answer(&rq);
\t}
\tarm_timer();
}
static K_TIMER_DEFINE(grid_timer, on_grid, NULL);
""").replace("static void arm_timer(void)\n", "static void arm_timer(void)\n", 1)
         .replace("static void send_answer(const struct meter_request *rq)\n", "static void send_answer(const struct meter_request *rq)\n", 1))

# send_answer must be declared before on_grid (it is defined after arm_timer; add prototype)
mut_app["main_parks_in_empty_loop"] = sub(
    mut_app["main_parks_in_empty_loop"],
    "static void answer(const uint8_t *frame);\nstatic void arm_timer(void);\n",
    "static void answer(const uint8_t *frame);\nstatic void arm_timer(void);\n"
    "static void send_answer(const struct meter_request *rq);\n")

mut_app["msleep1_poller"] = sub(
    sub(sub(APP,
        "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n#include <zephyr/kernel.h>\n",
        "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n"
        "#include <zephyr/device.h>\n#include <zephyr/drivers/uart.h>\n#include <zephyr/kernel.h>\n"),
        "\tstatic int64_t now = 0;\n", "\tstatic int64_t now = 0;\n") if False else APP,
    "static atomic_t pulses;\n",
    "static atomic_t pulses;\nstatic const struct device *const port = DEVICE_DT_GET(DT_NODELABEL(usart2));\n")
mut_app["msleep1_poller"] = sub(
    mut_app["msleep1_poller"],
    "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n#include <zephyr/kernel.h>\n",
    "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n"
    "#include <zephyr/device.h>\n#include <zephyr/drivers/uart.h>\n#include <zephyr/kernel.h>\n")
mut_app["msleep1_poller"] = loop_app("""void app_run(void)
{
\tuint8_t frame[METER_REQ_LEN];

\tmeter_on_pulse(on_pulse);
\tgrid.period = meter_period_ticks();
\tnext_read = grid.origin = meter_start();
\tarm_timer();
\tfor (;;) {
\t\tuint8_t b;

\t\tif (uart_poll_in(port, &b) == 0) {
\t\t\ton_byte(b);
\t\t}
\t\tk_msleep(1);
\t\tint64_t now = k_uptime_ticks();

\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
\t\t\tif (now >= next_read) {
\t\t\t\ttemperature = meter_temp_read();
\t\t\t\tnext_read = meter_grid_next(&grid, now);
\t\t\t}
\t\t\tarm_timer();
\t\t}
\t\tuint16_t nonce;

\t\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\t\tstruct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

\t\t\tsend_answer(&rq);
\t\t}
\t\twhile (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
\t\t\tanswer(frame);
\t\t}
\t}
}
""", mut_app["msleep1_poller"][:mut_app["msleep1_poller"].index("void app_run(void)")])

mut_app["new_grid_from_command"] = sub(
    APP,
    "\t\tmeter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);\n"
    "\t\tnext_read = grid.origin;\n\t\tarm_timer();\n",
    "\t\tgrid.period = rq.arg * METER_TICKS_PER_MS;\n"
    "\t\tgrid.origin = k_uptime_ticks() + grid.period;\n"
    "\t\tnext_read = grid.origin;\n\t\tarm_timer();\n")

mut_app["new_period_on_old_origin"] = sub(
    APP,
    "\t\tmeter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);\n"
    "\t\tnext_read = grid.origin;\n\t\tarm_timer();\n",
    "\t\tgrid.period = rq.arg * METER_TICKS_PER_MS;\n"
    "\t\tnext_read = meter_grid_next(&grid, k_uptime_ticks());\n\t\tarm_timer();\n")

mut_app["old_timer_left_armed"] = sub(
    sub(APP,
        "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n",
        "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n"
        "static void on_new_grid(struct k_timer *t)\n{\n\ttemperature = meter_temp_read();\n}\n"
        "static K_TIMER_DEFINE(new_timer, on_new_grid, NULL);\n"),
    "\t\tmeter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);\n"
    "\t\tnext_read = grid.origin;\n\t\tarm_timer();\n",
    "\t\tuint32_t p = rq.arg * METER_TICKS_PER_MS;\n\n"
    "\t\tk_timer_start(&new_timer, K_TICKS(p), K_TICKS(p));\n")

mut_app["period_change_ignored"] = sub(
    APP,
    "\tif (rq.cmd == METER_CMD_PERIOD) {\n"
    "\t\tmeter_grid_change(&grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);\n"
    "\t\tnext_read = grid.origin;\n\t\tarm_timer();\n\t\tsend_answer(&rq);\n"
    "\t} else if (rq.cmd == METER_CMD_DEFER) {",
    "\tif (rq.cmd == METER_CMD_PERIOD) {\n"
    "\t\t/* the command is answered like a read */\n\t\tsend_answer(&rq);\n"
    "\t} else if (rq.cmd == METER_CMD_DEFER) {")

mut_app["period_hard_coded"] = sub(
    APP, "grid.period = meter_period_ticks();",
    "grid.period = 1000 * METER_TICKS_PER_MS;")

mut_app["polled_flag"] = sub(
    sub(sub(APP,
        "static atomic_t pulses;\n",
        "static atomic_t pulses;\nstatic atomic_t work;\n"),
        "\t\tk_msgq_put(&frames, rx, K_NO_WAIT);\n",
        "\t\tk_msgq_put(&frames, rx, K_NO_WAIT);\n\t\tatomic_set(&work, 1);\n"),
    "\tk_sem_give(&grid_due);\n}\n",
    "\tk_sem_give(&grid_due);\n\tatomic_set(&work, 1);\n}\n")
mut_app["polled_flag"] = sub(
    mut_app["polled_flag"],
    "\tstruct k_poll_event ev[2] = {\n"
    "\t\tK_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,\n"
    "\t\t\t\t\t &grid_due),\n"
    "\t\tK_POLL_EVENT_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,\n"
    "\t\t\t\t\t &frames),\n"
    "\t};\n",
    "")
mut_app["polled_flag"] = sub(
    mut_app["polled_flag"],
    "\t\tk_poll(ev, 2, K_FOREVER);\n\t\tev[0].state = K_POLL_STATE_NOT_READY;\n"
    "\t\tev[1].state = K_POLL_STATE_NOT_READY;\n",
    "\t\twhile (!atomic_cas(&work, 1, 0)) {\n\t\t}\n")

mut_app["print_in_idle_loop"] = sub(
    APP,
    "\t\tk_poll(ev, 2, K_FOREVER);\n",
    "\t\tif (k_poll(ev, 2, K_MSEC(1)) == -EAGAIN) {\n"
    "\t\t\tprintk(\"idle: nothing to do, waiting for a request or a reading\\n\");\n\t\t}\n")

mut_app["pulse_counted_twice"] = sub(
    APP,
    "static void on_pulse(void)\n{\n\tatomic_add(&pulses, meter_pulses_take());\n}\n",
    "static void count_fn(struct k_work *w)\n{\n\tuint32_t n;\n\n"
    "\tdo { /* until the register is empty */\n\t\tn = meter_pulses_take();\n"
    "\t\tatomic_inc(&pulses);\n\t} while (n != 0);\n}\n"
    "static K_WORK_DEFINE(count_work, count_fn);\n\n"
    "static void on_pulse(void)\n{\n\tk_work_submit(&count_work);\n}\n")

mut_app["pulses_read_on_request"] = sub(
    sub(APP,
        "static void on_pulse(void)\n{\n\tatomic_add(&pulses, meter_pulses_take());\n}\n",
        "static void on_pulse(void)\n{\n}\n"),
    "\tmeter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);\n",
    "\tatomic_add(&pulses, meter_pulses_take());\n"
    "\tmeter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);\n")

mut_app["relative_sleep"] = loop_app("""void app_run(void)
{
\tuint8_t frame[METER_REQ_LEN];
\tstruct k_poll_event ev[2] = {
\t\tK_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
\t\t\t\t\t &grid_due),
\t\tK_POLL_EVENT_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY,
\t\t\t\t\t &frames),
\t};

\tmeter_on_pulse(on_pulse);
\tmeter_on_byte(on_byte);
\tgrid.period = meter_period_ticks();
\tnext_read = grid.origin = meter_start();
\tk_thread_create(&grid_thread, grid_stack, K_THREAD_STACK_SIZEOF(grid_stack), grid_fn, NULL,
\t\t\tNULL, NULL, -1, 0, K_NO_WAIT);
\tfor (;;) {
\t\tk_poll(ev, 2, K_FOREVER);
\t\tev[0].state = K_POLL_STATE_NOT_READY;
\t\tev[1].state = K_POLL_STATE_NOT_READY;
\t\tint64_t now = k_uptime_ticks();

\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
\t\t\tuint16_t nonce;

\t\t\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\t\t\tstruct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

\t\t\t\tsend_answer(&rq);
\t\t\t}
\t\t\tarm_timer();
\t\t}
\t\twhile (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
\t\t\tanswer(frame);
\t\t}
\t}
}
""", HEAD.replace("""static void arm_timer(void)
{
\tint64_t at = next_read;

\tif (pending_n > 0 && pending[0].due < at) {
\t\tat = pending[0].due;
\t}
\tk_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(at), K_NO_WAIT);
}
""", """static K_THREAD_STACK_DEFINE(grid_stack, 1024);
static struct k_thread grid_thread;

static void grid_fn(void *p, void *unused1, void *unused2)
{
\tk_sleep(K_TIMEOUT_ABS_TICKS(next_read));
\tfor (;;) {
\t\ttemperature = meter_temp_read();
\t\tk_sleep(K_TICKS(grid.period));
\t}
}

static void arm_timer(void)
{
\tif (pending_n > 0) {
\t\tk_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(pending[0].due), K_NO_WAIT);
\t}
}
"""))

mut_app["stale_temperature"] = sub(
    sub(APP,
        "static int16_t temperature;\n",
        "static int16_t temperature;\nstatic int16_t latest;\n"),
    "\t\t\t\ttemperature = meter_temp_read();\n\t\t\t\tnext_read = meter_grid_next(&grid, now);\n",
    "\t\t\t\ttemperature = latest; /* one period old */\n"
    "\t\t\t\tlatest = meter_temp_read();\n\t\t\t\tnext_read = meter_grid_next(&grid, now);\n")

mut_app["temp_read_every_wake"] = sub(
    sub(APP,
        "\t\tint64_t now = k_uptime_ticks();\n",
        "\t\ttemperature = meter_temp_read();\n\t\tint64_t now = k_uptime_ticks();\n"),
    "\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {\n\t\t\tif (now >= next_read) {\n"
    "\t\t\t\ttemperature = meter_temp_read();\n\t\t\t\tnext_read = meter_grid_next(&grid, now);\n\t\t\t}\n",
    "\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {\n\t\t\tif (now >= next_read) {\n"
    "\t\t\t\tnext_read = meter_grid_next(&grid, now);\n\t\t\t}\n")

mut_app["temp_read_on_request"] = sub(
    sub(APP,
        "\t\t\tif (now >= next_read) {\n\t\t\t\ttemperature = meter_temp_read();\n\t\t\t\tnext_read = meter_grid_next(&grid, now);\n\t\t\t}\n",
        "\t\t\tif (now >= next_read) {\n\t\t\t\tnext_read = meter_grid_next(&grid, now);\n\t\t\t}\n"),
    "\tmeter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);\n",
    "\ttemperature = meter_temp_read();\n"
    "\tmeter_build_answer(out, rq, (uint32_t)atomic_get(&pulses), temperature);\n")

mut_app["uart_polled_by_timer"] = sub(
    sub(sub(APP,
        "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n#include <zephyr/kernel.h>\n",
        "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n"
        "#include <zephyr/device.h>\n#include <zephyr/drivers/uart.h>\n#include <zephyr/kernel.h>\n"),
        "static atomic_t pulses;\n",
        "static atomic_t pulses;\nstatic const struct device *const port = DEVICE_DT_GET(DT_NODELABEL(usart2));\n"),
    "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n",
    "static K_TIMER_DEFINE(grid_timer, on_grid, NULL);\n\n"
    "static void on_poll(struct k_timer *t)\n{\n\tuint8_t b;\n\n"
    "\twhile (uart_poll_in(port, &b) == 0) {\n\t\ton_byte(b);\n\t}\n}\n"
    "static K_TIMER_DEFINE(poll_timer, on_poll, NULL);\n")
mut_app["uart_polled_by_timer"] = sub(
    mut_app["uart_polled_by_timer"],
    "\tmeter_on_pulse(on_pulse);\n\tmeter_on_byte(on_byte);\n",
    "\tmeter_on_pulse(on_pulse);\n")
mut_app["uart_polled_by_timer"] = sub(
    mut_app["uart_polled_by_timer"],
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n",
    "\tnext_read = grid.origin = meter_start();\n\tarm_timer();\n"
    "\tk_timer_start(&poll_timer, K_MSEC(10), K_MSEC(10));\n")

mut_app["work_grows_with_history"] = sub(
    APP,
    "static int16_t temperature;\n",
    "static int16_t temperature;\n\n#define HISTORY 512\nstatic int64_t seen[HISTORY];\n"
    "static size_t n_seen;\nstatic volatile uint32_t mean_gap_us;\n")
mut_app["work_grows_with_history"] = sub(
    mut_app["work_grows_with_history"],
    "static void on_pulse(void)\n{\n\tatomic_add(&pulses, meter_pulses_take());\n}\n",
    "static void on_pulse(void)\n{\n\tuint32_t n = meter_pulses_take();\n\tuint64_t sum = 0;\n\n"
    "\tatomic_add(&pulses, n);\n\twhile (n-- > 0 && n_seen < HISTORY) {\n"
    "\t\tseen[n_seen++] = k_uptime_ticks();\n\t}\n"
    "\tfor (size_t i = 1; i < n_seen; i++) {\n"
    "\t\tsum += (uint64_t)(seen[i] - seen[i - 1]) * 1000000 / CONFIG_SYS_CLOCK_TICKS_PER_SEC;\n\t}\n"
    "\tif (n_seen > 1) {\n\t\tmean_gap_us = (uint32_t)(sum / (n_seen - 1));\n\t}\n}\n")

mut_app["yield_poller"] = sub(
    sub(sub(APP,
        "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n#include <zephyr/kernel.h>\n",
        "/* One thread sleeps until the next grid read or the next deferred answer is due. */\n"
        "#include <zephyr/device.h>\n#include <zephyr/drivers/uart.h>\n#include <zephyr/kernel.h>\n"),
        "static atomic_t pulses;\n",
        "static atomic_t pulses;\nstatic const struct device *const port = DEVICE_DT_GET(DT_NODELABEL(usart2));\n"),
    "/* the loop below */" if False else "static void on_pulse(void)\n{\n\tatomic_add(&pulses, meter_pulses_take());\n}\n",
    "static void on_pulse(void)\n{\n\tatomic_add(&pulses, meter_pulses_take());\n}\n")
mut_app["yield_poller"] = sub(
    mut_app["yield_poller"],
    "\t\tk_poll(ev, 2, K_FOREVER);\n\t\tev[0].state = K_POLL_STATE_NOT_READY;\n"
    "\t\tev[1].state = K_POLL_STATE_NOT_READY;\n\t\tint64_t now = k_uptime_ticks();\n",
    "\t\tuint8_t b;\n\n\t\twhile (uart_poll_in(port, &b) == 0) {\n\t\t\ton_byte(b);\n\t\t}\n"
    "\t\tk_yield();\n\t\tev[0].state = K_POLL_STATE_NOT_READY;\n"
    "\t\tev[1].state = K_POLL_STATE_NOT_READY;\n\t\tint64_t now = k_uptime_ticks();\n")
mut_app["yield_poller"] = sub(
    mut_app["yield_poller"], "\tmeter_on_pulse(on_pulse);\n\tmeter_on_byte(on_byte);\n",
    "\tmeter_on_pulse(on_pulse);\n")

# --- the eight deferred rows and the pure function mutants -----------------------------------
mut_app["defer_answers_immediately"] = sub(
    APP,
    "\t} else if (rq.cmd == METER_CMD_DEFER) {\n"
    "\t\tint64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;\n\n"
    "\t\tpending_n = meter_defer_insert(pending, pending_n, METER_DEFER_MAX,\n"
    "\t\t\t\t\t       rq.nonce, due);\n\t\tarm_timer();\n\t} else {\n",
    "\t} else if (rq.cmd == METER_CMD_DEFER) {\n\t\tsend_answer(&rq);\n\t} else {\n")

mut_app["defer_no_tick_pad"] = sub(
    APP, "int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;",
    "int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS;")

mut_app["defer_early_half"] = sub(
    APP, "int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;",
    "int64_t due = k_uptime_ticks() + rq.arg;")

mut_app["defer_late_past_window"] = sub(
    APP, "int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;",
    "int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2 + 6;")

po = "static void arm_timer(void)\n{\n\tint64_t at = next_read;\n\n\tif (pending_n > 0 && pending[0].due < at) {\n\t\tat = pending[0].due;\n\t}\n\tk_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(at), K_NO_WAIT);\n}"
pn = "static void arm_timer(void)\n{\n\tk_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(next_read), K_NO_WAIT);\n}"
lo = """\tfor (;;) {
\t\tk_poll(ev, 2, K_FOREVER);
\t\tev[0].state = K_POLL_STATE_NOT_READY;
\t\tev[1].state = K_POLL_STATE_NOT_READY;
\t\tint64_t now = k_uptime_ticks();

\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
\t\t\tif (now >= next_read) {
\t\t\t\ttemperature = meter_temp_read();
\t\t\t\tnext_read = meter_grid_next(&grid, now);
\t\t\t}
\t\t\tuint16_t nonce;

\t\t\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\t\t\tstruct meter_request rq = {
\t\t\t\t\t.cmd = METER_CMD_DEFER,
\t\t\t\t\t.arg = 0,
\t\t\t\t\t.nonce = nonce,
\t\t\t\t};

\t\t\t\tsend_answer(&rq);
\t\t\t}
\t\t\tarm_timer();
\t\t}
\t\twhile (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
\t\t\tanswer(frame);
\t\t}
\t}"""
ln = """\tfor (;;) {
\t\tif (pending_n > 0) {
\t\t\tk_msleep(1);
\t\t} else {
\t\t\tk_poll(ev, 2, K_FOREVER);
\t\t\tev[0].state = K_POLL_STATE_NOT_READY;
\t\t\tev[1].state = K_POLL_STATE_NOT_READY;
\t\t}
\t\tint64_t now = k_uptime_ticks();

\t\tif (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
\t\t\tif (now >= next_read) {
\t\t\t\ttemperature = meter_temp_read();
\t\t\t\tnext_read = meter_grid_next(&grid, now);
\t\t\t}
\t\t\tarm_timer();
\t\t}
\t\tuint16_t nonce;

\t\twhile (meter_defer_take(pending, &pending_n, now, &nonce)) {
\t\t\tstruct meter_request rq = { .cmd = METER_CMD_DEFER, .arg = 0, .nonce = nonce };

\t\t\tsend_answer(&rq);
\t\t}
\t\twhile (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
\t\t\tanswer(frame);
\t\t}
\t}"""
mut_app["defer_poll_1ms"] = sub(sub(APP, po, pn), lo, ln)

mut_app["defer_blocks_other"] = sub(
    APP,
    "\t\tpending_n = meter_defer_insert(pending, pending_n, METER_DEFER_MAX,\n"
    "\t\t\t\t\t       rq.nonce, due);\n\t\tarm_timer();\n",
    "\t\tk_sleep(K_TIMEOUT_ABS_TICKS(due));\n\t\tsend_answer(&rq);\n")

mut_app["defer_single_slot"] = sub(
    APP,
    "\t\tpending_n = meter_defer_insert(pending, pending_n, METER_DEFER_MAX,\n"
    "\t\t\t\t\t       rq.nonce, due);\n",
    "\t\tpending[0].nonce = rq.nonce;\n\t\tpending[0].due = due;\n\t\tpending_n = 1;\n")

mut_pure = {}
mut_pure["defer_ignores_cmd3"] = sub(
    PURE,
    "\tif (f[1] != METER_CMD_READ && f[1] != METER_CMD_PERIOD &&\n\t    f[1] != METER_CMD_DEFER) {\n",
    "\tif (f[1] != METER_CMD_READ && f[1] != METER_CMD_PERIOD) {\n")
mut_pure["defer_ignores_cmd3_on_target"] = sub(
    PURE,
    "\tif (f[1] != METER_CMD_READ && f[1] != METER_CMD_PERIOD &&\n\t    f[1] != METER_CMD_DEFER) {\n",
    "#ifdef __arm__\n\tif (f[1] != METER_CMD_READ && f[1] != METER_CMD_PERIOD) {\n#else\n"
    "\tif (f[1] != METER_CMD_READ && f[1] != METER_CMD_PERIOD &&\n\t    f[1] != METER_CMD_DEFER) {\n#endif\n")


def diff(name: str, rel: str, old: str, new: str) -> str:
    if old == new:
        raise SystemExit(f"{name} changes nothing")
    body = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        f"a/{rel}", f"b/{rel}", n=3))
    return DESC[name] + "\n" + body


def main() -> int:
    for name, text in mut_app.items():
        (OUT / f"{name}.patch").write_text(diff(name, "src/app.c", APP, text))
    for name, text in mut_pure.items():
        (OUT / f"{name}.patch").write_text(diff(name, "src/meter_pure.c", PURE, text))
    # tickless_not_enabled is app.conf, unchanged
    (OUT / "tickless_not_enabled.patch").write_text(
        DESC["tickless_not_enabled"] + "\n--- a/app.conf\n+++ b/app.conf\n@@ -1 +0,0 @@\n"
        "-CONFIG_TICKLESS_KERNEL=y\n")
    print(f"{len(list(OUT.glob('*.patch')))} patches in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())