#include "units.h"

#include <zephyr/kernel.h>

#include "plant_model.h"

#define NO_CALLBACK NULL

void units_hmi_log(const char *tag, uint16_t addr, uint16_t val);

static struct {
    uint16_t holding[HOLDING_HMI];
    struct mb_regs regs;
} hmi;

/* Filled by main() once the role word is known. */
static struct plant_state *plant;
static struct plant_inputs *inputs;

void units_attach(struct plant_state *s, struct plant_inputs *in)
{
    plant = s;
    inputs = in;
}

/* ---- unit 1, intake pump VFD ------------------------------------------------------------ */

static enum mb_exc vfd_read_coil(void *ctx, uint16_t addr, bool *val)
{
    ARG_UNUSED(ctx);
    if (addr != 0u) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    *val = inputs->pump_run;
    return MB_EX_NONE;
}

static enum mb_exc vfd_read_holding(void *ctx, uint16_t addr, uint16_t *val)
{
    ARG_UNUSED(ctx);
    if (addr != 0u) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    *val = inputs->speed_pct;
    return MB_EX_NONE;
}

static enum mb_exc vfd_read_input(void *ctx, uint16_t addr, uint16_t *val)
{
    ARG_UNUSED(ctx);
    switch (addr) {
    case 0u:
        *val = plant_flow_x10(plant);
        return MB_EX_NONE;
    case 1u:
        *val = plant_motor_temp_x10(plant);
        return MB_EX_NONE;
    case 2u:
        *val = plant_vfd_fault_code(plant);
        return MB_EX_NONE;
    default:
        return MB_EX_ILLEGAL_ADDRESS;
    }
}

static enum mb_exc vfd_write_coil(void *ctx, uint16_t addr, bool val)
{
    ARG_UNUSED(ctx);
    ARG_UNUSED(val);
    return addr == 0u ? MB_EX_NONE : MB_EX_ILLEGAL_ADDRESS;
}

static enum mb_exc vfd_write_holding(void *ctx, uint16_t addr, uint16_t val)
{
    ARG_UNUSED(ctx);
    if (addr != 0u) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    return val <= SPEED_MAX_PCT ? MB_EX_NONE : MB_EX_ILLEGAL_VALUE;
}

static const struct mb_regs vfd_regs = {
    NULL, COILS_PUMP, HOLDING_VFD, INPUT_PUMP, vfd_read_coil, vfd_read_holding, vfd_read_input,
    vfd_write_coil, vfd_write_holding,
};

/* ---- unit 2, chlorine dosing pump ------------------------------------------------------- */

static enum mb_exc dose_read_coil(void *ctx, uint16_t addr, bool *val)
{
    ARG_UNUSED(ctx);
    if (addr != 0u) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    *val = inputs->dose_enable;
    return MB_EX_NONE;
}

static enum mb_exc dose_read_holding(void *ctx, uint16_t addr, uint16_t *val)
{
    ARG_UNUSED(ctx);
    if (addr != 0u) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    *val = inputs->dose_ml_h;
    return MB_EX_NONE;
}

static enum mb_exc dose_read_input(void *ctx, uint16_t addr, uint16_t *val)
{
    ARG_UNUSED(ctx);
    switch (addr) {
    case 0u:
        *val = plant_actual_dose(inputs);
        return MB_EX_NONE;
    case 1u:
        *val = plant_reagent_pct(plant);
        return MB_EX_NONE;
    default:
        return MB_EX_ILLEGAL_ADDRESS;
    }
}

static enum mb_exc dose_write_coil(void *ctx, uint16_t addr, bool val)
{
    ARG_UNUSED(ctx);
    ARG_UNUSED(val);
    return addr == 0u ? MB_EX_NONE : MB_EX_ILLEGAL_ADDRESS;
}

static enum mb_exc dose_write_holding(void *ctx, uint16_t addr, uint16_t val)
{
    ARG_UNUSED(ctx);
    if (addr != 0u) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    return val <= DOSE_MAX_ML_H ? MB_EX_NONE : MB_EX_ILLEGAL_VALUE;
}

static const struct mb_regs dose_regs = {
    NULL, COILS_DOSE, HOLDING_DOSE, INPUT_DOSE, dose_read_coil, dose_read_holding, dose_read_input,
    dose_write_coil, dose_write_holding,
};

/* ---- unit 3, clearwell tank ------------------------------------------------------------- */

static enum mb_exc tank_read_coil(void *ctx, uint16_t addr, bool *val)
{
    ARG_UNUSED(ctx);
    if (addr != 0u) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    *val = inputs->outlet_open;
    return MB_EX_NONE;
}

static enum mb_exc tank_read_input(void *ctx, uint16_t addr, uint16_t *val)
{
    ARG_UNUSED(ctx);
    switch (addr) {
    case 0u:
        *val = plant_level_input(plant);
        return MB_EX_NONE;
    case 1u:
        *val = plant_tank_temp_x10(plant);
        return MB_EX_NONE;
    default:
        return MB_EX_ILLEGAL_ADDRESS;
    }
}

static enum mb_exc tank_write_coil(void *ctx, uint16_t addr, bool val)
{
    ARG_UNUSED(ctx);
    ARG_UNUSED(val);
    return addr == 0u ? MB_EX_NONE : MB_EX_ILLEGAL_ADDRESS;
}

static const struct mb_regs tank_regs = {
    NULL, COILS_TANK, 0u, INPUT_TANK, tank_read_coil, NO_CALLBACK, tank_read_input, tank_write_coil, NO_CALLBACK,
};

/* ---- unit 4, water quality analyzer (read-only) ----------------------------------------- */

static enum mb_exc analyzer_read_input(void *ctx, uint16_t addr, uint16_t *val)
{
    ARG_UNUSED(ctx);
    switch (addr) {
    case 0u:
        *val = plant_cl_x100(plant);
        return MB_EX_NONE;
    case 1u:
        *val = plant_ph_x100(plant);
        return MB_EX_NONE;
    case 2u:
        *val = plant_turb_x100(plant);
        return MB_EX_NONE;
    case 3u:
        *val = plant_analyzer_status(plant);
        return MB_EX_NONE;
    default:
        return MB_EX_ILLEGAL_ADDRESS;
    }
}

static const struct mb_regs analyzer_regs = {
    NULL, 0u, 0u, INPUT_ANALYZER, NO_CALLBACK, NO_CALLBACK, analyzer_read_input, NO_CALLBACK, NO_CALLBACK,
};

/* ---- unit 5, HMI (read/write holding image) --------------------------------------------- */

static enum mb_exc hmi_read_holding(void *ctx, uint16_t addr, uint16_t *val)
{
    ARG_UNUSED(ctx);
    if (addr >= HOLDING_HMI) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    *val = hmi.holding[addr];
    return MB_EX_NONE;
}

static enum mb_exc hmi_write_holding(void *ctx, uint16_t addr, uint16_t val)
{
    ARG_UNUSED(ctx);
    if (addr >= HOLDING_HMI) {
        return MB_EX_ILLEGAL_ADDRESS;
    }
    hmi.holding[addr] = val;
    units_hmi_log("HMI", addr, val);
    return MB_EX_NONE;
}

const struct mb_regs *unit_regs(unsigned unit)
{
    static bool ready;

    if (!ready) {
        hmi.regs = (struct mb_regs){NULL, 0u, HOLDING_HMI, 0u, NO_CALLBACK, hmi_read_holding, NO_CALLBACK,
                                    NO_CALLBACK, hmi_write_holding};
        ready = true;
    }
    switch (unit) {
    case 1u:
        return &vfd_regs;
    case 2u:
        return &dose_regs;
    case 3u:
        return &tank_regs;
    case 4u:
        return &analyzer_regs;
    case UNIT_HMI:
        return &hmi.regs;
    default:
        return NULL;
    }
}

bool unit_is_hmi(unsigned unit)
{
    return unit == UNIT_HMI;
}