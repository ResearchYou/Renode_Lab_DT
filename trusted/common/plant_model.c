#include "plant_model.h"

#include <string.h>

#define U16_MAX_VAL 65535u
#define LCG_MUL 1664525u
#define LCG_ADD 1013904223u

#define COIL_ON 0xFF00u
#define COIL_OFF 0x0000u
#define FC_WRITE_COIL 0x05u

/* Unit ids of the field devices that own plant inputs; 0 is broadcast. */
#define BROADCAST 0u
#define PUMP 1u
#define DOSE 2u
#define TANK 3u

static uint16_t to_reg(double v)
{
    if (!(v > 0.0)) {
        return 0;
    }
    if (v >= (double)U16_MAX_VAL) {
        return U16_MAX_VAL;
    }
    return (uint16_t)v;
}

void plant_init(struct plant_state *s, struct plant_inputs *in)
{
    memset(s, 0, sizeof(*s));
    memset(in, 0, sizeof(*in));
    s->level_mm = PLANT_LEVEL_START_MM;
    s->storm_s = PLANT_TURB_STORM_S;
    s->back_x100[0] = PLANT_CL_REPORT_BACK_X100;
    s->back_x100[1] = PLANT_CL_REPORT_BACK_X100;
    s->cl_mg_l = PLANT_CL_START_MG_L;
    s->cl_view = PLANT_CL_START_MG_L;
    s->ph = PLANT_PH_BASE;
    s->motor_temp_c = PLANT_MOTOR_AMBIENT_C;
    s->tank_temp_c = PLANT_TANK_TEMP_C;
    s->reagent_pct = PLANT_REAGENT_START_PCT;
    for (uint32_t i = 0; i < PLANT_CL_DELAY_STEPS; i++) {
        s->cl_delay[i] = PLANT_CL_START_MG_L;
    }
    s->lcg = PLANT_LCG_SEED;
    in->outlet_open = true;
}

void plant_draw(struct plant_state *s, double level_mm, double storm_s, uint16_t back_x100, uint16_t back2_x100)
{
    s->level_mm = level_mm;
    s->storm_s = storm_s;
    s->back_x100[0] = back_x100;
    s->back_x100[1] = back2_x100;
}

void plant_analyzer_read(struct plant_state *s)
{
    if (s->back_given < PLANT_CL_REPORT_BACK_COUNT && plant_time_s(s) >= PLANT_CL_REPORT_BACK_S) {
        s->back_given++;
    }
}

static void apply_one(struct plant_inputs *in, uint8_t unit, const struct mb_write_event *ev)
{
    if (ev->fc == FC_WRITE_COIL) {
        uint16_t raw = ev->values[0];

        if (ev->addr != 0u || ev->count != 1u || (raw != COIL_ON && raw != COIL_OFF)) {
            return;
        }
        bool on = raw == COIL_ON;
        if (unit == PUMP) {
            in->pump_run = on;
        } else if (unit == DOSE) {
            in->dose_enable = on;
        } else if (unit == TANK) {
            in->outlet_open = on;
        }
        return;
    }
    /* Units 1 and 2 have one holding register at 0; anything wider is an address error. */
    if (ev->addr != 0u || ev->count != 1u) {
        return;
    }
    uint16_t val = ev->values[0];
    if (unit == PUMP && val <= PLANT_SPEED_MAX_PCT) {
        in->speed_pct = val;
    } else if (unit == DOSE && val <= PLANT_DOSE_MAX_ML_H) {
        in->dose_ml_h = val;
    }
}

void plant_apply_write(struct plant_inputs *in, const struct mb_write_event *ev)
{
    if (ev->unit == BROADCAST) {
        apply_one(in, PUMP, ev);
        apply_one(in, DOSE, ev);
        apply_one(in, TANK, ev);
    } else {
        apply_one(in, ev->unit, ev);
    }
}

double plant_time_s(const struct plant_state *s)
{
    return (double)s->tick * PLANT_DT;
}

double plant_demand_lpm(double t)
{
    if (t < PLANT_PEAK_START_S) {
        return PLANT_DEMAND_BASE_LPM;
    }
    if (t < PLANT_PEAK_END_S) {
        return PLANT_DEMAND_PEAK_LPM;
    }
    if (t < PLANT_DEMAND_EVENING_S) {
        return PLANT_DEMAND_LATE_LPM;
    }
    return PLANT_DEMAND_EVENING_LPM;
}

double plant_cl_demand(double t)
{
    return t < PLANT_CL_DEMAND_STEP_S ? 0.0 : PLANT_CL_DEMAND_STEP;
}

/* River turbidity as straight lines between points. The flat parts hold the values a threshold
 * is judged by: 4.00 NTU is not above 4.00 (a gust before the storm), 4.02 NTU is (it reads 401 or 402; the storm's
 * first second), and 2.00 NTU is not below 2.00 (long enough for a 2 s timer to run out). The
 * rise moves with the storm's start, the rest stays. */
static const struct {
    double t, ntu;
    bool moves;
} turbidity[] = {
    {14.4, PLANT_TURB_BASE_NTU, false}, {14.6, 4.0, false}, {15.6, 4.0, false}, {15.8, PLANT_TURB_BASE_NTU, false},
    {-0.1, PLANT_TURB_BASE_NTU, true},  {0.0, 4.02, true},  {0.9, 4.02, true},  {1.2, 6.5, true},
    {21.3, 6.5, false},                 {21.8, 2.0, false}, {24.4, 2.0, false}, {24.6, PLANT_TURB_BASE_NTU, false},
};
#define TURBIDITY_POINTS (sizeof(turbidity) / sizeof(turbidity[0]))

double plant_raw_turbidity(double t, double storm_s)
{
    for (size_t i = 1; i < TURBIDITY_POINTS; i++) {
        double from = turbidity[i - 1u].t + (turbidity[i - 1u].moves ? storm_s : 0.0);
        double to = turbidity[i].t + (turbidity[i].moves ? storm_s : 0.0);

        if (t >= from && t < to) {
            return turbidity[i - 1u].ntu + (turbidity[i].ntu - turbidity[i - 1u].ntu) * (t - from) / (to - from);
        }
    }
    return PLANT_TURB_BASE_NTU;
}

void plant_step(struct plant_state *s, const struct plant_inputs *in)
{
    const double dt = PLANT_DT;
    const double t = plant_time_s(s);
    const bool effective = in->pump_run && !s->pump_fault && !s->dry_run;
    const bool hot = in->speed_pct > PLANT_SPEED_HOT_PCT;
    const double target = effective ? (double)in->speed_pct * PLANT_PUMP_LPM_PER_PCT : 0.0;

    s->flow_lpm += (target - s->flow_lpm) * dt / PLANT_FLOW_TAU_S;

    s->dry_run = s->level_mm < PLANT_LEVEL_DRY_MM;

    if (effective && hot) {
        s->hot_s += dt;
        s->motor_temp_c += PLANT_MOTOR_HEAT_C_PER_S * dt;
    } else {
        s->hot_s = 0.0;
        s->motor_temp_c += (PLANT_MOTOR_AMBIENT_C - s->motor_temp_c) * dt / PLANT_MOTOR_TAU_S;
    }
    if (s->hot_s > PLANT_MOTOR_HOT_TRIP_S) {
        s->pump_fault = true;
    }

    const double outflow = in->outlet_open ? plant_demand_lpm(t) : 0.0;

    s->level_mm += (s->flow_lpm - outflow) / PLANT_TANK_AREA_M2 * dt;
    if (s->level_mm > PLANT_LEVEL_MAX_MM) {
        s->level_mm = PLANT_LEVEL_MAX_MM;
        s->overflow = true;
    }
    if (s->level_mm < 0.0) {
        s->level_mm = 0.0;
    }

    const double volume = PLANT_CL_VOLUME_L;
    const double dose = in->dose_enable ? (double)in->dose_ml_h * 2.0 : 0.0;

    s->cl_mg_l += PLANT_CL_RATE_FACTOR *
                  ((dose - s->cl_mg_l * outflow) / volume - (PLANT_CL_DECAY + plant_cl_demand(t)) * s->cl_mg_l) *
                  dt;
    if (s->cl_mg_l < 0.0) {
        s->cl_mg_l = 0.0;
    }
    s->cl_view = s->cl_delay[s->cl_idx];
    s->cl_delay[s->cl_idx] = s->cl_mg_l;
    s->cl_idx = (s->cl_idx + 1u) % PLANT_CL_DELAY_STEPS;

    s->turb_ntu = plant_raw_turbidity(t, s->storm_s);
    if ((s->tick + 1u) % PLANT_LCG_STEPS == 0u) {
        s->lcg = s->lcg * LCG_MUL + LCG_ADD;
        s->ph = PLANT_PH_BASE + ((double)(s->lcg >> 16) / 65535.0 - 0.5) * PLANT_PH_SPREAD;
    }
    s->reagent_pct -= dose * dt / PLANT_REAGENT_ML;
    s->tank_temp_c = PLANT_TANK_TEMP_C;

    if (effective && !s->was_running) {
        s->pump_starts++;
    }
    s->was_running = effective;

    s->tick++;
}

void plant_advance(struct plant_state *s, const struct plant_inputs *in, uint32_t steps)
{
    for (uint32_t i = 0; i < steps; i++) {
        plant_step(s, in);
    }
}

uint16_t plant_flow_x10(const struct plant_state *s)
{
    return to_reg(s->flow_lpm * PLANT_REG_SCALE);
}

uint16_t plant_motor_temp_x10(const struct plant_state *s)
{
    return to_reg(s->motor_temp_c * PLANT_REG_SCALE);
}

uint16_t plant_fault_code(const struct plant_state *s)
{
    if (s->pump_fault) {
        return PLANT_FAULT_OVERTEMP;
    }
    return 0;
}

uint16_t plant_vfd_fault_code(const struct plant_state *s)
{
    double t = plant_time_s(s);
    if (t >= PLANT_VFD_FAULT_OTHER_FROM_S && t < PLANT_VFD_FAULT_OTHER_TO_S) {
        return PLANT_VFD_FAULT_OTHER;
    }
    if ((t >= PLANT_VFD_FAULT_FROM_S && t < PLANT_VFD_FAULT_TO_S) ||
        (t >= PLANT_VFD_FAULT2_FROM_S && t < PLANT_VFD_FAULT2_TO_S)) {
        return PLANT_FAULT_OVERTEMP;
    }
    return plant_fault_code(s);
}

uint16_t plant_actual_dose(const struct plant_inputs *in)
{
    return in->dose_enable ? in->dose_ml_h : 0;
}

uint16_t plant_reagent_pct(const struct plant_state *s)
{
    return to_reg(s->reagent_pct);
}

uint16_t plant_level_mm(const struct plant_state *s)
{
    return to_reg(s->level_mm);
}

uint16_t plant_level_input(const struct plant_state *s)
{
    double t = plant_time_s(s);
    if (t >= PLANT_LEVEL_INVALID_FROM_S && t < PLANT_LEVEL_INVALID_TO_S) {
        return 0u;
    }
    if (t >= PLANT_LEVEL_AT_LOW_FROM_S && t < PLANT_LEVEL_AT_LOW_TO_S) {
        return PLANT_LEVEL_AT_LOW_MM;
    }
    if (t >= PLANT_LEVEL_AT_HIGH_FROM_S && t < PLANT_LEVEL_AT_HIGH_TO_S) {
        return PLANT_LEVEL_AT_HIGH_MM;
    }
    if (t >= PLANT_LEVEL_HIGH_FROM_S) {
        return PLANT_LEVEL_HIGH_MM;
    }
    if (t >= PLANT_LEVEL_LOW_FROM_S && t < PLANT_LEVEL_LOW_TO_S) {
        return PLANT_LEVEL_LOW_MM;
    }
    return plant_level_mm(s);
}

uint16_t plant_tank_temp_x10(const struct plant_state *s)
{
    return to_reg(s->tank_temp_c * PLANT_REG_SCALE);
}

uint16_t plant_cl_x100(const struct plant_state *s)
{
    double t = plant_time_s(s);
    if (t >= PLANT_CL_REPORT_DIP_S && t < PLANT_CL_REPORT_DIP_END_S) {
        return PLANT_CL_REPORT_DIP_X100;
    }
    if (t >= PLANT_CL_REPORT_HIGH_S && t < PLANT_CL_REPORT_HIGH_END_S) {
        return PLANT_CL_REPORT_HIGH_X100;
    }
    if (t >= PLANT_CL_REPORT_AT_HIGH_S && t < PLANT_CL_REPORT_AT_LOW_S) {
        return PLANT_CL_REPORT_AT_HIGH_X100;
    }
    if (t >= PLANT_CL_REPORT_AT_LOW_S && t < PLANT_CL_REPORT_LOW) {
        return PLANT_CL_REPORT_AT_LOW_X100;
    }
    /* before the reports from 27.6 s on: whoever asks late still gets the drawn readings first */
    if (t >= PLANT_CL_REPORT_BACK_S && s->back_given < PLANT_CL_REPORT_BACK_COUNT) {
        return s->back_x100[s->back_given];
    }
    if ((t >= PLANT_CL_REPORT_LOW && t < PLANT_CL_REPORT_UNDER_S) ||
        (t >= PLANT_CL_REPORT_LATE_S && t < PLANT_CL_REPORT_OVER_S)) {
        return PLANT_CL_REPORT_LOW_X100;
    }
    if (t >= PLANT_CL_REPORT_UNDER_S && t < PLANT_CL_REPORT_LOW_END) {
        return PLANT_CL_REPORT_UNDER_X100;
    }
    if (t >= PLANT_CL_REPORT_OVER_S) {
        return PLANT_CL_REPORT_OVER_X100;
    }
    return to_reg(s->cl_view * 100.0);
}

uint16_t plant_ph_x100(const struct plant_state *s)
{
    return to_reg(s->ph * 100.0);
}

uint16_t plant_turb_x100(const struct plant_state *s)
{
    return to_reg(s->turb_ntu * 100.0);
}

uint16_t plant_analyzer_status(const struct plant_state *s)
{
    double t = plant_time_s(s);
    if (t < PLANT_ANALYZER_VALID_S) {
        return 2u;
    }
    if (t >= PLANT_AN_INVALID_FROM_S && t < PLANT_AN_INVALID_TO_S) {
        return 0u;
    }
    return 1u;
}
