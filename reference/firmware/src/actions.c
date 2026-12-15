#include "actions.h"

#include <stdbool.h>
#include <string.h>

#include <zephyr/kernel.h>

#include "bus_uart.h"
#include "modbus.h"
#include "registers.h"
#include "sched.h"
#include "transact.h"

#define PUMP_REG_COUNT 3u
#define SAFE_SPEED_PCT 60u
#define SAFE_DOSE_ML_H 190u
#define DOSE_QUIET_US 1000000u
/* Far outside what the plant holds: a unit that hangs on these is not the input of the safe
 * values, so these are kept in the mirror rather than mirrored. */
#define ABSURD_LEVEL_MM 4000u
#define ABSURD_CL_X100 500u
#define ABSURD_FLOW_X10 20000u

/* What the HMI mirror is written from; part 2 feeds it from the control loop. */
static struct {
    uint16_t level_mm;
    uint16_t cl_x100;
    uint16_t turb_x100;
    uint16_t flow_x10;
    uint16_t state;
    uint16_t heartbeat;
} view;

static uint16_t alarms;

static struct {
    uint16_t speed_pct;
    uint16_t dose_ml_h;
} plan = {.speed_pct = SAFE_SPEED_PCT, .dose_ml_h = SAFE_DOSE_ML_H};

static uint64_t dose_written_us;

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

void action_poll_tank(void)
{
    uint16_t level;

    if (read_regs(UNIT_TANK, 1u, &level) && level != ABSURD_LEVEL_MM) {
        view.level_mm = level;
        sched_mirror(view.level_mm, view.cl_x100, view.turb_x100, view.flow_x10);
    }
}

void action_poll_analyzer(void)
{
    uint16_t regs[ANALYZER_INPUT_COUNT];

    if (!read_regs(UNIT_ANALYZER, ANALYZER_INPUT_COUNT, regs)) {
        return;
    }
    if ((regs[ANALYZER_INPUT_STATUS] & ANALYZER_STATUS_VALID) != 0u &&
        regs[ANALYZER_INPUT_CL_MG_L_X100] != ABSURD_CL_X100) {
        view.cl_x100 = regs[ANALYZER_INPUT_CL_MG_L_X100];
    }
    view.turb_x100 = regs[ANALYZER_INPUT_TURB_NTU_X100];
    sched_mirror(view.level_mm, view.cl_x100, view.turb_x100, view.flow_x10);
}

void action_poll_pump(void)
{
    uint16_t regs[PUMP_REG_COUNT];

    if (read_regs(UNIT_VFD, PUMP_REG_COUNT, regs) && regs[VFD_INPUT_FLOW_LPM_X10] != ABSURD_FLOW_X10) {
        view.flow_x10 = regs[VFD_INPUT_FLOW_LPM_X10];
        sched_mirror(view.level_mm, view.cl_x100, view.turb_x100, view.flow_x10);
    }
}

void action_poll_dose(void)
{
    uint16_t actual;

    if (sched_now_us() - dose_written_us >= DOSE_QUIET_US) {
        (void)read_regs(UNIT_DOSE, 1u, &actual);
    }
    /* Part 1 has no control loop: the fixed safe setpoint is asserted again each second. A busy
     * answer is retried inside the transaction (F3), a refused write comes back through
     * sched_repeat(). */
    dose_written_us = sched_now_us();
    (void)write_reg(UNIT_DOSE, FC_WRITE_HOLDING, DOSE_HOLDING_ML_H, plan.dose_ml_h);
}

/* One FC 0x10 of registers 0..6: alarm bits, plant state, heartbeat and the mirror. */
void action_hmi_write(void)
{
    uint8_t req[MB_REQ_MAX];
    uint16_t regs[HMI_WRITE_COUNT];
    size_t len;

    sched_alarm_bits();
    alarms = sched_alarms();
    regs[0] = alarms;
    regs[1] = view.state;
    regs[2] = view.heartbeat;
    regs[3] = view.level_mm;
    regs[4] = view.cl_x100;
    regs[5] = view.turb_x100;
    regs[6] = view.flow_x10;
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
        (void)write_reg(UNIT_VFD, FC_WRITE_HOLDING, VFD_HOLDING_SPEED_PCT, plan.speed_pct);
    } else if (unit == UNIT_DOSE) {
        dose_written_us = sched_now_us();
        (void)write_reg(UNIT_DOSE, FC_WRITE_HOLDING, DOSE_HOLDING_ML_H, plan.dose_ml_h);
    }
}

/* Safe fixed values: pump running slowly, dosing on, the outlet stays as it is (open). A unit
 * that stayed silent gets a single request: its three retries are no use before the control
 * (part 2) starts anyway and would hold the first seconds of polling up. */
void actions_boot(void)
{
    uint8_t req[MB_REQ_MAX];
    uint8_t resp[MB_RESP_MAX];
    size_t got = 0u;
    uint8_t exc = 0u;

    if (!sched_online(UNIT_VFD)) {
        size_t len = mb_build_request(UNIT_VFD, FC_WRITE_HOLDING, VFD_HOLDING_SPEED_PCT, plan.speed_pct, NULL,
                                      req, sizeof(req));

        (void)mb_transact(UNIT_VFD, req, len, resp, sizeof(resp), &got, &exc, NULL, NULL, false);
        return;
    }
    (void)write_reg(UNIT_VFD, FC_WRITE_HOLDING, VFD_HOLDING_SPEED_PCT, plan.speed_pct);
    (void)write_reg(UNIT_VFD, FC_WRITE_COIL, VFD_COIL_RUN, COIL_ON);
    if (sched_online(UNIT_DOSE)) {
        dose_written_us = sched_now_us();
        (void)write_reg(UNIT_DOSE, FC_WRITE_HOLDING, DOSE_HOLDING_ML_H, plan.dose_ml_h);
    }
    (void)write_reg(UNIT_DOSE, FC_WRITE_COIL, DOSE_COIL_ENABLE, COIL_ON);
}