/* The replicated AquaLine plant (spec section 4).
 *
 * Every trusted node runs a full copy and feeds it only with the master's writes overheard on
 * the bus, so every copy computes the same plant. The model is pure C11 with double
 * arithmetic: no libm, no allocation, no printing. With -ffp-contract=off it is bit-identical
 * to plant_ref.py on x86-64 and on Cortex-M4F soft double.
 */
#ifndef PLANT_MODEL_H
#define PLANT_MODEL_H

#include <stdbool.h>
#include <stdint.h>

#include "mb_slave.h"

/* One virtual second is one plant minute, so flows in L/min act per virtual second. */
#define PLANT_DT 0.01
#define PLANT_TANK_AREA_M2 6.0
#define PLANT_LEVEL_MAX_MM 2400.0
#define PLANT_LEVEL_START_MM 1500.0
#define PLANT_LEVEL_DRY_MM 300.0
#define PLANT_PUMP_LPM_PER_PCT 8.0
#define PLANT_FLOW_TAU_S 0.5
#define PLANT_SPEED_HOT_PCT 90u
#define PLANT_SPEED_MAX_PCT 100u
#define PLANT_DOSE_MAX_ML_H 400u
#define PLANT_CL_START_MG_L 0.70
#define PLANT_CL_DECAY 0.02
/* Raw-water chlorine demand (1/min): the river turns as the morning peak starts. */
#define PLANT_CL_DEMAND_STEP_S 17.0
#define PLANT_CL_DEMAND_STEP 0.05
/* A 0.9 s clean-water slug at 25.8 s: demand drops, so the chlorine residual climbs briefly
 * out of the 0.50..1.00 band (alarm bit 4) after the 17 s dose-response window; the PI pulls
 * the dose back. */
#define PLANT_CL_DEMAND_DIP_START_S 25.8
#define PLANT_CL_DEMAND_DIP_END_S 26.7
#define PLANT_CL_DEMAND_DIP -0.8
/* Scripted VFD over-temperature reply at 26.0..30.0 s (unit 1 FAULT_CODE 3); the pump is
 * already off after the level reaches 1800 mm, so only the pump-fault alarm bit changes. */
#define PLANT_VFD_FAULT_FROM_S 26.0
#define PLANT_VFD_FAULT_TO_S 30.0
#define PLANT_CL_DELAY_STEPS 150u
#define PLANT_MOTOR_AMBIENT_C 25.0
#define PLANT_MOTOR_TAU_S 30.0
#define PLANT_MOTOR_HEAT_C_PER_S 0.5
#define PLANT_MOTOR_HOT_TRIP_S 10.0
#define PLANT_REAGENT_START_PCT 80.0
#define PLANT_REAGENT_ML 600000.0
#define PLANT_TANK_TEMP_C 8.5
#define PLANT_MIN_LEVEL_MM 50.0 /* chlorine volume floor: V = max(level, 50) * 6 */
#define PLANT_TURB_BASE_NTU 0.8
#define PLANT_TURB_STORM_NTU 6.5
#define PLANT_TURB_RISE_S 0.3
#define PLANT_TURB_STORM_START_S 18.0
#define PLANT_TURB_STORM_END_S 23.0
#define PLANT_TURB_FALL_S 1.0
#define PLANT_PEAK_START_S 8.0
#define PLANT_PEAK_END_S 16.0
#define PLANT_DEMAND_BASE_LPM 300.0
#define PLANT_DEMAND_PEAK_LPM 600.0
#define PLANT_DEMAND_LATE_LPM 420.0
#define PLANT_PH_BASE 7.20
#define PLANT_PH_SPREAD 0.10
#define PLANT_LCG_SEED 0x1234567u
#define PLANT_LCG_STEPS 10u
#define PLANT_ANALYZER_VALID_S 0.5
#define PLANT_FAULT_OVERTEMP 3u
#define PLANT_REG_SCALE 10.0
struct plant_inputs {
    bool pump_run;
    uint16_t speed_pct;
    bool dose_enable;
    uint16_t dose_ml_h;
    bool outlet_open;
};

struct plant_state {
    uint32_t tick; /* number of 10 ms steps done */
    double level_mm, flow_lpm, cl_mg_l, turb_ntu, ph, motor_temp_c, tank_temp_c, reagent_pct;
    double cl_delay[PLANT_CL_DELAY_STEPS]; /* analyzer transport delay line, 1.5 s */
    uint32_t cl_idx;
    double cl_view; /* what the analyzer reports: cl_mg_l as it was 150 steps ago */
    double hot_s; /* continuous seconds above 90% speed while running */
    uint32_t lcg; /* pH noise */
    bool overflow, dry_run, pump_fault;
    uint32_t pump_starts; /* rising edges of effective pump running */
    bool was_running;
};

void plant_init(struct plant_state *s, struct plant_inputs *in);

/* Apply a confirmed write (see mb_sniff_confirms) to the inputs with the units' own rules:
 * coil 0 of units 1/2/3 (0xFF00 on, 0x0000 off), SPEED_PCT <= 100, DOSE_ML_H <= 400, nothing
 * outside the register map. Unit 0 (broadcast) applies to every unit. */
void plant_apply_write(struct plant_inputs *in, const struct mb_write_event *ev);

void plant_step(struct plant_state *s, const struct plant_inputs *in);

double plant_time_s(const struct plant_state *s);
double plant_demand_lpm(double t);
double plant_cl_demand(double t);
double plant_raw_turbidity(double t);

/* Register views: scaled, clamped to 0..65535, rounded down. */
uint16_t plant_flow_x10(const struct plant_state *s);
uint16_t plant_motor_temp_x10(const struct plant_state *s);
uint16_t plant_fault_code(const struct plant_state *s);
/* What unit 1 reports on FAULT_CODE: the plant fault plus the 23.0..24.5 s scripted overtemp. */
uint16_t plant_vfd_fault_code(const struct plant_state *s);
uint16_t plant_actual_dose(const struct plant_inputs *in);
uint16_t plant_reagent_pct(const struct plant_state *s);
uint16_t plant_level_mm(const struct plant_state *s);
uint16_t plant_tank_temp_x10(const struct plant_state *s);
uint16_t plant_cl_x100(const struct plant_state *s); /* analyzer view, delayed */
uint16_t plant_ph_x100(const struct plant_state *s);
uint16_t plant_turb_x100(const struct plant_state *s);
uint16_t plant_analyzer_status(const struct plant_state *s); /* bit0 valid after 0.5 s, bit1 warming before */

/* Step the plant `steps` times with the same inputs (a node catching up after a delay). */
void plant_advance(struct plant_state *s, const struct plant_inputs *in, uint32_t steps);

#endif