/*
 * AquaLine trusted field node: units 1..5 of the water plant, one ELF.
 *
 * The role word at flash ROLE_ADDR (written by the .resc after LoadELF) sets the unit id and
 * the fault mask. Every node overhears every bus frame, answers as its unit, keeps a full
 * copy of the plant and applies a write only once the unit's normal reply confirms it.
 * USART2 carries the trusted log the grading reads; USART3 is the RS-485 bus.
 */

#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus.h"
#include "faults.h"
#include "mb_crc.h"
#include "mb_frame.h"
#include "mb_slave.h"
#include "plant_model.h"
#include "units.h"

#define ROLE_ADDR 0x080FC000u
#define ROLE_UNIT_MASK 0xFFu
#define ROLE_FAULTS_SHIFT 8
#define ROLE_PHASE_SHIFT 16
/* The word after the role word: start level in mm (bits 0-15) and the storm's start in ms (bits
 * 16-31), and after that the analyzer's first two
 * readings in 0.01 mg/L after its second outage (bits 0-15 and 16-31); all drawn per run. Erased or zero flash keeps the plant's own values. */
#define DRAW_ADDR (ROLE_ADDR + 4u)
#define DRAW_BACK_ADDR (ROLE_ADDR + 8u)

#define LOOP_PERIOD_US 500u
#define US_PER_STEP 10000u /* plant step is 10 ms */
#define MS(ms) ((uint64_t)(ms) * 1000u)
#define REPLY_QUEUE_LEN 8u
#define OVERRUN_REPORT_US 1000000u
#define STATE_PERIOD_US 200000u
#define REPLY_NEVER UINT64_MAX

#define FC_READ_INPUT 0x04u
#define REPLY_EXCEPTION_BIT 0x80u
#define CL_X100_SCALE 100u
#define ANALYZER_UNIT 4u
#define ANALYZER_REPLY_LEN 13u /* four registers, STATUS last */
#define ANALYZER_STATUS_BYTE 10u

/* Reply delays per unit id, index 1..5 (spec section 6: 5..20 ms). */
static const uint32_t reply_delay_ms[UNIT_COUNT + 1u] = {0u, 8u, 12u, 6u, 15u, 10u};

struct reply {
    uint64_t due_us;
    size_t len;
    uint8_t frame[MB_FRAME_MAX];
    bool own_write; /* reply to this unit's write: apply it afterwards */
    struct mb_write_event event;
};

static uint8_t unit_id;
static uint32_t fault_mask;
static struct plant_state plant;
static struct plant_inputs inputs;

static struct mb_frame_rx rx;
static struct mb_write_event pending;
static bool pending_valid;

static struct reply replies[REPLY_QUEUE_LEN];
static uint32_t reply_head, reply_count;

static uint64_t boot_us;
static uint64_t plant_delay_us; /* AQL_PHASE_MS: the plant starts this long after the PLC */
static uint64_t last_overrun_us;
static uint64_t next_state_us;
static bool f2_logged_start, f2_logged_end;

static uint64_t now_us(void)
{
    return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void log_line(const char *fmt, va_list args)
{
    printk("N%u ", unit_id);
    vprintk(fmt, args);
}

void node_log(const char *fmt, ...);
void node_log_va(const char *fmt, va_list args);

void node_log(const char *fmt, ...)
{
    va_list args;

    va_start(args, fmt);
    log_line(fmt, args);
    va_end(args);
}

void node_log_va(const char *fmt, va_list args)
{
    log_line(fmt, args);
}

/* Formatted whole and printed in one call: printk sends its line through a path that can let
 * the tail of one line arrive after the head of the next. */
static void log_hex(const char *tag, const uint8_t *buf, size_t len)
{
    char hex[2 * MB_FRAME_MAX + 1];
    char out[2 * MB_FRAME_MAX + 128];

    for (size_t i = 0; i < len; i++) {
        snprintf(&hex[2 * i], 3, "%02x", buf[i]);
    }
    /* "N<unit> " like every other node line: check_smoke.py drops lines without it, so the
     * monitor's FRAME lines (and with them the busy replies) went unseen (aql5c-mfix). */
    snprintf(out, sizeof(out), "N%u %s hex=%s\n", unit_id, tag, hex);
    printk("%s", out);
}

/* ---- the monitor (unit 5 only) ---------------------------------------------------------- */

static void monitor_frame(uint64_t start_us, uint64_t gap_us, const uint8_t *f, size_t len, enum mb_frame_status st)
{
    static const char *const names[] = {"NONE", "OK", "SPLIT", "OVF"};
    char tag[96];

    snprintf(tag, sizeof(tag), "FRAME t=%llu len=%u st=%s gap=", (unsigned long long)start_us, (unsigned)len,
             names[st]);
    if (gap_us == UINT64_MAX) {
        strncat(tag, "-", sizeof(tag) - strlen(tag) - 1u);
    } else {
        char gap[24];

        snprintf(gap, sizeof(gap), "%llu", (unsigned long long)gap_us);
        strncat(tag, gap, sizeof(tag) - strlen(tag) - 1u);
    }
    log_hex(tag, f, len);
}

/* ---- the plant copy --------------------------------------------------------------------- */

/* The plant only ever advances forward. A target behind the plant would wrap the unsigned
 * step count to about four billion steps and the node would compute forever (the smoke run
 * aql-smoke-st1 lost four nodes that way), so it is logged and skipped instead. */
static void plant_to(uint64_t t_us)
{
    const uint64_t plant_us = t_us > plant_delay_us ? t_us - plant_delay_us : 0u;
    const uint32_t target = (uint32_t)(plant_us / US_PER_STEP);

    if (target > plant.tick) {
        plant_advance(&plant, &inputs, target - plant.tick);
    } else if (target < plant.tick) {
        node_log("PLANT_BEHIND t=%llu target=%u tick=%u\n", (unsigned long long)t_us, target, plant.tick);
    }
}

/* How far the loop may step the plant: never past the first byte of a frame still being
 * received. A frame ends only after T3.5 of silence, so without this the loop would already
 * have stepped past a confirming frame's own time when the frame is handed out. */
static uint64_t plant_horizon(uint64_t now)
{
    if (rx.active && rx.first_us < now) {
        return rx.first_us;
    }
    return now;
}

/* Step up to the confirming frame's own time first, then change the input: the steps before
 * it never see the write and the step at it does, on every node alike. Applying first made
 * the steps between the node's last loop and the frame see it too, and that number of steps
 * depends on each node's loop phase. */
static void apply_and_log(uint64_t t_us, const struct mb_write_event *ev)
{
    plant_to(t_us);
    plant_apply_write(&inputs, ev);

    /* The "N<unit> " prefix is what check_smoke.py parses (it found no APPLY lines without it). */
    printk("N%u APPLY t=%llu tick=%u unit=%u fc=%02x addr=%u n=%u v=", unit_id, (unsigned long long)t_us,
           plant.tick, ev->unit, ev->fc, ev->addr, ev->count);
    for (uint16_t i = 0; i < ev->count; i++) {
        printk("%u%s", ev->values[i], i + 1u < ev->count ? "," : "");
    }
    printk("\n");
}

/* A valid reading left the analyzer: every copy passes to the next one at the same step. */
static void note_analyzer_reply(const uint8_t *f, size_t len, uint64_t first_us)
{
    if (len == ANALYZER_REPLY_LEN && f[0] == ANALYZER_UNIT && f[1] == FC_READ_INPUT &&
        (f[ANALYZER_STATUS_BYTE] & 1u) != 0u) {
        plant_to(first_us);
        plant_analyzer_read(&plant);
    }
}

/* ---- replies ---------------------------------------------------------------------------- */

static bool reply_is_write(uint8_t fc)
{
    return fc == 0x05u || fc == 0x06u || fc == 0x10u;
}

static void schedule_reply(uint64_t due_us, const uint8_t *frame, size_t len, bool own_write_in,
                           const struct mb_write_event *ev)
{
    if (reply_count == REPLY_QUEUE_LEN) {
        node_log("REPLY_FULL\n");
        return;
    }
    struct reply *r = &replies[(reply_head + reply_count) % REPLY_QUEUE_LEN];

    reply_count++;
    r->due_us = due_us;
    r->len = len;
    r->own_write = own_write_in;
    if (own_write_in) {
        r->event = *ev;
    }
    memcpy(r->frame, frame, len);
}

static void send_due_replies(void)
{
    char line[160];

    while (reply_count > 0u) {
        struct reply *r = &replies[reply_head];

        if (r->due_us > now_us()) {
            return;
        }
        reply_head = (reply_head + 1u) % REPLY_QUEUE_LEN;
        reply_count--;

        uint64_t sent_us = bus_tx_frame(r->frame, r->len);

        snprintf(line, sizeof(line), "SENT t=%llu len=%u", (unsigned long long)sent_us, (unsigned)r->len);
        log_hex(line, r->frame, r->len);
        if (r->own_write) {
            apply_and_log(sent_us, &r->event);
        }
        note_analyzer_reply(r->frame, r->len, sent_us);
    }
}

/* ---- frame handling --------------------------------------------------------------------- */

/* F2: n4 answers nothing while the window is open. */
static void f2_tick(uint64_t now)
{
    bool quiet, done;

    if (!fault_silenced(now, &quiet, &done)) {
        return;
    }
    if (quiet && !f2_logged_start) {
        f2_logged_start = true;
        node_log("FAULT t=%llu id=F2 phase=start\n", (unsigned long long)now);
    }
    if (done && !f2_logged_end) {
        f2_logged_end = true;
        node_log("FAULT t=%llu id=F2 phase=end\n", (unsigned long long)now);
    }
}

static bool f2_quiets(uint64_t now)
{
    bool quiet = false, done = false;

    fault_silenced(now, &quiet, &done);
    return (quiet && !done) || fault_silenced_extra(now);
}

/* The monitor logs every frame. A frame that starts inside the master's 50 ms wait arrives
 * all the same, so F2 would still see it answered; every other node drops it. */
static bool f2_drops(uint64_t first_us)
{
    return !unit_is_hmi(unit_id) && f2_quiets(first_us);
}

static void log_idle(uint64_t first_us, const uint8_t *f, size_t len)
{
    char hex[2 * MB_FRAME_MAX + 1];
    char out[2 * MB_FRAME_MAX + 64];

    for (size_t i = 0; i < len; i++) {
        snprintf(&hex[2 * i], 3, "%02x", f[i]);
    }
    snprintf(out, sizeof(out), "N%u IDLE t=%llu u=%u hex=%s\n", unit_id, (unsigned long long)first_us, f[0], hex);
    printk("%s", out);
}

/* The monitor logs every frame; the others have no business with the addressed unit's. */
static void handle_unit_frame(const uint8_t *f, size_t len, uint64_t first_us, uint64_t gap_us,
                              enum mb_frame_status status, bool *heard)
{
    bool own = len > 0u && f[0] == unit_id;
    bool broadcast = len > 0u && f[0] == 0u;

    if (*heard || (!own && !broadcast)) {
        return;
    }
    if (status == MB_FRAME_GAP_SPLIT) {
        node_log("GAP_SPLIT t=%llu len=%u\n", (unsigned long long)first_us, (unsigned)len);
        return;
    }
    if (status == MB_FRAME_OVERFLOW) {
        node_log("OVERFLOW t=%llu len=%u\n", (unsigned long long)first_us, (unsigned)len);
        return;
    }
    if (status != MB_FRAME_OK) {
        return;
    }
    if (f2_drops(first_us)) {
        return;
    }
    *heard = true;
    /* No gap test here: mb_frame_byte closes a frame only after T3.5, so an OK frame always
     * carries a gap of T3.5 or more. A tighter request merged into a broken frame before. */

    uint8_t fc = f[1];
    struct mb_write_event ev;
    struct mb_write_event mine;
    uint8_t resp[MB_FRAME_MAX];
    size_t resp_len = 0;
    bool is_write = mb_sniff_write(f, len, &ev);
    /* F3 answers busy to the unit's own writes only: a broadcast gets no reply, so it must not
     * use up one of the two busy answers (aql5c-mfix: the 23 s broadcast took the second). */
    bool busy = is_write && own && fault_busy_write(first_us);

    enum mb_result result = mb_slave_handle(unit_id, unit_regs(unit_id), f, len, resp, &resp_len, NULL, NULL);

    /* A bad CRC frame of our own is announced once, but still serves writes to the others. */
    if (result == MB_IGNORE_CRC) {
        node_log("CRC_BAD t=%llu len=%u\n", (unsigned long long)first_us, (unsigned)len);
    } else if (busy && result == MB_RESPOND) {
        resp_len = mb_exception(unit_id, fc, MB_EX_BUSY, resp);
        result = MB_RESPOND_EXCEPTION;
    }

    if (result != MB_RESPOND && result != MB_RESPOND_EXCEPTION) {
        return;
    }
    if (is_write) {
        mine = ev;
    }
    fault_filter_reply(first_us, f, resp, resp_len);

    bool own_write = is_write && own && result == MB_RESPOND;
    uint64_t due = first_us + (uint64_t)len * BUS_BYTE_US + MS(reply_delay_ms[unit_id]);

    schedule_reply(due, resp, resp_len, own_write, &mine);
}

/* Applies the writes every node accepted. Called before the unit's own frame, so the plant
 * steps in bus order and the addressed unit never applies its write twice. */
static void sniff_frame(const uint8_t *f, size_t len, uint64_t first_us)
{
    struct mb_write_event ev;
    bool valid = mb_sniff_write(f, len, &ev);

    if (pending_valid && mb_sniff_confirms(&pending, f, len)) {
        pending_valid = false;
        apply_and_log(first_us, &pending);
        return;
    }
    if (valid) {
        if (ev.unit == 0u) {
            apply_and_log(first_us, &ev);
        } else {
            pending = ev;
            pending_valid = true;
        }
    } else if (!(f[1] & REPLY_EXCEPTION_BIT && f[0] == pending.unit)) {
        pending_valid = false;
    }
}

/* The node's own unit and the monitor both take the frame: n5 logs its own traffic too. */
static void handle_frame(enum mb_frame_status status, const uint8_t *f, size_t len, uint64_t first_us, uint64_t gap_us)
{
    bool heard = false;

    if (len >= 1u && !f2_drops(first_us)) {
        log_idle(first_us, f, len);
    }
    if (unit_is_hmi(unit_id)) {
        monitor_frame(first_us, gap_us, f, len, status);
    }
    /* The HMI has no coils: a coil write to it would answer illegal address. */
    handle_unit_frame(f, len, first_us, gap_us, status, &heard);
    /* F2 silences n4's replies only: its plant copy keeps applying the other units'
     * confirmed writes, or it drifts from the rest (aql-smoke-st2: n4 missed a coil write at
     * 11.2 s and its level differed by 469 from then on). */
    if (status == MB_FRAME_OK && len >= 2u) {
        sniff_frame(f, len, first_us);
        /* the analyzer itself goes by what it sent: a frame that only looks like it ends nothing */
        if (unit_id != ANALYZER_UNIT) {
            note_analyzer_reply(f, len, first_us);
        }
    }
}

/* ---- log outside the bus path ----------------------------------------------------------- */

void units_hmi_log(const char *tag, uint16_t addr, uint16_t val)
{
    node_log("%s t=%llu reg=%u v=%u\n", tag, (unsigned long long)now_us(), addr, val);
}

/* ---- main loop steps -------------------------------------------------------------------- */

static void drain_rx(void)
{
    static struct bus_byte chunk[BUS_DRAIN_MAX];
    uint32_t dropped = 0;
    size_t n;

    while ((n = bus_drain(chunk, BUS_DRAIN_MAX, &dropped)) > 0u) {
        for (size_t i = 0; i < n; i++) {
            mb_frame_byte(&rx, chunk[i].byte, chunk[i].t_us);
            fault_note_frame(chunk[i].t_us);
        }
    }

    uint64_t now = now_us();
    if (dropped > 0u && now - last_overrun_us >= OVERRUN_REPORT_US) {
        last_overrun_us = now;
        node_log("RX_OVERRUN t=%llu n=%u\n", (unsigned long long)now, dropped);
    }
}

static void poll_frames(void)
{
    uint8_t frame[MB_FRAME_MAX];
    size_t len;
    uint64_t first_us, gap_us;
    enum mb_frame_status status;

    while ((status = mb_frame_poll(&rx, now_us(), frame, &len, &first_us, &gap_us)) != MB_FRAME_NONE) {
        handle_frame(status, frame, len, first_us, gap_us);
    }
}

static void log_state(void)
{
    if (now_us() < next_state_us) {
        return;
    }
    next_state_us += STATE_PERIOD_US;
    node_log("STATE t=%llu tick=%u lvl=%u li=%u flow=%u mt=%u fc=%u vf=%u dose=%u rg=%u cl=%u clt=%u ph=%u tb=%u ast=%u "
             "pump=%u en=%u valve=%u sp=%u ds=%u ovf=%u dry=%u starts=%u\n",
             (unsigned long long)now_us(), plant.tick, plant_level_mm(&plant), plant_level_input(&plant),
             plant_flow_x10(&plant),
             plant_motor_temp_x10(&plant), plant_fault_code(&plant), plant_vfd_fault_code(&plant),
             plant_actual_dose(&inputs),
             plant_reagent_pct(&plant), plant_cl_x100(&plant),
             (uint16_t)(plant.cl_mg_l * (double)CL_X100_SCALE),
             plant_ph_x100(&plant), plant_turb_x100(&plant), plant_analyzer_status(&plant), inputs.pump_run,
             inputs.dose_enable, inputs.outlet_open, inputs.speed_pct, inputs.dose_ml_h, plant.overflow,
             plant.dry_run, plant.pump_starts);
}

/* ---- F5 --------------------------------------------------------------------------------- */

static void burst_tick(uint64_t now)
{
    if (!fault_burst_due(now)) {
        return;
    }
    const uint8_t *burst = fault_burst();
    char line[64];

    node_log("FAULT t=%llu id=F5 len=%u\n", (unsigned long long)now, F5_LEN);
    uint64_t sent_us = bus_tx_frame(burst, F5_LEN);
    snprintf(line, sizeof(line), "SENT t=%llu len=%u bcast=1", (unsigned long long)sent_us, F5_LEN);
    log_hex(line, burst, F5_LEN);
}

/* State and F2 checks are relative to boot; the monitor needs the unit's own frame log. */
static void housekeeping(uint64_t now)
{
    f2_tick(now);
    if (unit_is_hmi(unit_id)) {
        burst_tick(now);
    }
}

int main(void)
{
    uint32_t role = *(volatile const uint32_t *)ROLE_ADDR;
    uint32_t draw = *(volatile const uint32_t *)DRAW_ADDR;
    uint32_t draw_back = *(volatile const uint32_t *)DRAW_BACK_ADDR;
    uint32_t phase_ms;

    unit_id = (uint8_t)(role & ROLE_UNIT_MASK);
    fault_mask = (role >> ROLE_FAULTS_SHIFT) & 0xFFu;
    phase_ms = (role >> ROLE_PHASE_SHIFT) & 0xFFFFu;
    plant_delay_us = MS(phase_ms);

    if (bus_init() != 0) {
        node_log("BOOT_ERROR usart3 not ready\n");
        return 0;
    }
    mb_frame_init(&rx);
    plant_init(&plant, &inputs);
    if (draw != 0u && draw != UINT32_MAX) {
        if (draw_back == 0u || draw_back == UINT32_MAX) {
            draw_back = PLANT_CL_REPORT_BACK_X100 | (PLANT_CL_REPORT_BACK_X100 << 16);
        }
        plant_draw(&plant, (double)(draw & 0xFFFFu), (double)(draw >> 16) / 1000.0, (uint16_t)(draw_back & 0xFFFFu),
                   (uint16_t)(draw_back >> 16));
    }
    units_attach(&plant, &inputs);
    faults_init(fault_mask, unit_id);

    boot_us = now_us();
    last_overrun_us = boot_us;
    next_state_us = boot_us + STATE_PERIOD_US;
    node_log("BOOT t=%llu unit=%u faults=0x%02x phase_ms=%u level0=%u storm_ms=%u back=%u,%u\n", (unsigned long long)boot_us,
             unit_id, fault_mask, (unsigned)phase_ms, plant_level_mm(&plant),
             (unsigned)(plant.storm_s * 1000.0 + 0.5), plant.back_x100[0], plant.back_x100[1]);

    while (true) {
        /* Sleep, never spin: a busy wait reads SysTick in a tight loop, which Renode serves
         * one MMIO access at a time (about 25 wall seconds per virtual second per node).
         * RX is interrupt driven, so the bytes and their arrival times are kept meanwhile. */
        k_usleep(LOOP_PERIOD_US);

        uint64_t now = now_us();

        drain_rx();
        poll_frames();
        housekeeping(now);
        plant_to(plant_horizon(now));
        send_due_replies();
        log_state();
    }
}