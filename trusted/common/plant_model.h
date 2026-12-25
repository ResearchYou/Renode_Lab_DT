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
#define PLANT_LEVEL_START_MM 1500.0 /* unless plant_draw says otherwise */
#define PLANT_LEVEL_DRY_MM 300.0
#define PLANT_PUMP_LPM_PER_PCT 8.0
#define PLANT_FLOW_TAU_S 0.5
#define PLANT_SPEED_HOT_PCT 90u
#define PLANT_SPEED_MAX_PCT 100u
#define PLANT_DOSE_MAX_ML_H 400u
#define PLANT_CL_START_MG_L 0.70
#define PLANT_CL_DECAY 0.012
/* Raw-water chlorine demand (1/min): the river turns as the morning peak starts. */
#define PLANT_CL_DEMAND_STEP_S 17.0
#define PLANT_CL_DEMAND_STEP 0.058
/* Chlorine kinetics: the clearwell mixes over a fixed effective volume 7750 L; the
 * reaction/mixing rate is 30x the virtual-second rate so a PI at the fixed control gains
 * reaches the 0.80 mg/L target within the run. The scripted analyzer faults are in
 * plant_cl_x100: an over-report at 1.0..5.8 s (saturation/anti-windup stimulus), an
 * under-report at 17..20 s (dose-response stimulus, alarm bit 4) and the readings next to the
 * limits of alarm bit 4. The over-report must end
 * before the true residual, undosed, falls to 0.00 (about 6.9 s): actions.c takes a reading of
 * 0 for a missing one, and the fail-safe dose would then hide a wound-up integrator. */
#define PLANT_CL_VOLUME_L 7750.0
#define PLANT_CL_RATE_FACTOR 30.0
/* Three steps: at 4.99 mg/L the PI output falls to 0 whatever the poll phase; 3.80 lets the
 * proportional term rise by 9.5 mL/h; the step back takes the same 9.5 mL/h away at once, more
 * than the 7 mL/h one 0.2 s poll integrates, so an output without a lower clamp goes negative. */
#define PLANT_CL_REPORT_HIGH_S 1.0
#define PLANT_CL_REPORT_DIP_S 4.2
#define PLANT_CL_REPORT_DIP_END_S 4.9
#define PLANT_CL_REPORT_HIGH_END_S 5.8
#define PLANT_CL_REPORT_HIGH_X100 499u
#define PLANT_CL_REPORT_DIP_X100 380u
/* The limits of the band belong to it: exactly 1.00 and then exactly 0.50 raise no alarm. The
 * under-report ends with 0.47: the bit has to stay. Errors times seconds of the three add up to
 * what the demand step at 17 s takes, so the PI is at the target again at 21 s. */
#define PLANT_CL_REPORT_AT_HIGH_S 15.2
#define PLANT_CL_REPORT_AT_LOW_S 16.0
#define PLANT_CL_REPORT_AT_HIGH_X100 100u
#define PLANT_CL_REPORT_AT_LOW_X100 50u
#define PLANT_CL_REPORT_LOW 17.0
#define PLANT_CL_REPORT_UNDER_S 19.0
#define PLANT_CL_REPORT_LOW_END 20.0
#define PLANT_CL_REPORT_LOW_X100 20u
#define PLANT_CL_REPORT_UNDER_X100 47u
/* 0.20 raises the bit, 1.03 right after it has to keep it. */
#define PLANT_CL_REPORT_LATE_S 27.6
#define PLANT_CL_REPORT_OVER_S 28.4
#define PLANT_CL_REPORT_OVER_X100 103u
/* The first readings after the second outage, drawn per run: the PI starts again from 190 mL/h, so
 * the first dose is 190 + 8 * error, a number that no recorded run can know. There are two, drawn
 * apart, and the analyzer keeps each until it has given it away once: a PLC that stops asking for a
 * while gets them all the same, and one that polls every 0.2 s is through before the PI can empty
 * the clearwell over them. */
#define PLANT_CL_REPORT_BACK_S 26.5
#define PLANT_CL_REPORT_BACK_COUNT 2u
#define PLANT_CL_REPORT_BACK_X100 400u /* unless plant_draw says otherwise */
/* Scripted VFD over-temperature reply (unit 1 FAULT_CODE 3) at 2.0..3.4 s and 13.0..14.4 s. The
 * first meets a pump that a reading of 800 mm started; when it clears the level is between the
 * thresholds, so the pump has to stay off. The second ends 1.6 s before the invalid level begins: a
 * VFD poll (0.5 s + 30 %) and the pump writes fit in between, so the pump, now below 1200 mm, runs
 * again before its state has to be held. */
#define PLANT_VFD_FAULT_FROM_S 2.0
#define PLANT_VFD_FAULT_TO_S 3.4
#define PLANT_VFD_FAULT2_FROM_S 13.0
#define PLANT_VFD_FAULT2_TO_S 14.4
/* A fault that is not overtemp, while the pump runs between its thresholds: bit 5 is due and the
 * pump must go on. */
#define PLANT_VFD_FAULT_OTHER_FROM_S 21.2
#define PLANT_VFD_FAULT_OTHER_TO_S 23.4
#define PLANT_VFD_FAULT_OTHER 2u
/* Scripted invalid LEVEL_MM input (0) at 16.0..17.0 s: the behavior must hold the pump state. */
#define PLANT_LEVEL_INVALID_FROM_S 16.0
#define PLANT_LEVEL_INVALID_TO_S 17.0
/* Scripted level transmitter errors, the nearest values that must and must not raise alarm bits 2
 * and 3. None hides a moment at which the true level makes the pump switch: 800 mm starts the pump
 * and raises nothing; 2200 mm raises nothing, the pump is off; 799 mm raises bit 3 while the pump
 * runs below 1200 mm; 2201 mm raises bit 2 after the pump stopped at 1800 mm. A window that has to
 * raise a bit is longer than the 1 s alarm allowance plus one 1 s HMI period. From 3.4 to 4.5 s the
 * true level is reported: a pump that comes back after the fault shows there. */
#define PLANT_LEVEL_AT_LOW_FROM_S 0.6
#define PLANT_LEVEL_AT_LOW_TO_S 2.2
#define PLANT_LEVEL_AT_LOW_MM 800u
#define PLANT_LEVEL_AT_HIGH_FROM_S 4.5
#define PLANT_LEVEL_AT_HIGH_TO_S 5.5
#define PLANT_LEVEL_AT_HIGH_MM 2200u
#define PLANT_LEVEL_LOW_FROM_S 17.0
#define PLANT_LEVEL_LOW_TO_S 19.2
#define PLANT_LEVEL_LOW_MM 799u
#define PLANT_LEVEL_HIGH_FROM_S 27.5
#define PLANT_LEVEL_HIGH_MM 2201u
/* Second scripted analyzer outage (STATUS invalid 25.5..26.5 s, replies silent 25.0..26.0 s in
 * faults.c): the storm interlock must hold through the invalid reading. */
#define PLANT_AN_INVALID_FROM_S 25.5
#define PLANT_AN_INVALID_TO_S 26.5
#define PLANT_CL_DELAY_STEPS 20u
#define PLANT_MOTOR_AMBIENT_C 25.0
#define PLANT_MOTOR_TAU_S 30.0
#define PLANT_MOTOR_HEAT_C_PER_S 0.5
#define PLANT_MOTOR_HOT_TRIP_S 10.0
#define PLANT_REAGENT_START_PCT 80.0
#define PLANT_REAGENT_ML 600000.0
#define PLANT_TANK_TEMP_C 8.5
#define PLANT_MIN_LEVEL_MM 50.0 /* chlorine volume floor: V = max(level, 50) * 6 */
#define PLANT_TURB_BASE_NTU 0.8
#define PLANT_TURB_STORM_S 18.1 /* the first reading above 4.00 NTU, unless plant_draw says otherwise */
#define PLANT_PEAK_START_S 8.0
#define PLANT_PEAK_END_S 16.0
#define PLANT_DEMAND_BASE_LPM 300.0
#define PLANT_DEMAND_PEAK_LPM 550.0
#define PLANT_DEMAND_LATE_LPM 280.0
/* Evening draw-off falls after 28 s, so the post-storm reopen does not drain the clearwell
 * faster than the PI can hold the 0.80 mg/L target. */
#define PLANT_DEMAND_EVENING_S 28.0
#define PLANT_DEMAND_EVENING_LPM 150.0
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
    double storm_s;
    uint16_t back_x100[PLANT_CL_REPORT_BACK_COUNT]; /* the analyzer's first readings from 26.5 s on */
    uint32_t back_given; /* how many of them it has given away */
    double level_mm, flow_lpm, cl_mg_l, turb_ntu, ph, motor_temp_c, tank_temp_c, reagent_pct;
    double cl_delay[PLANT_CL_DELAY_STEPS]; /* analyzer transport delay line, 0.2 s */
    uint32_t cl_idx;
    double cl_view; /* what the analyzer reports: cl_mg_l as it was 150 steps ago */
    double hot_s; /* continuous seconds above 90% speed while running */
    uint32_t lcg; /* pH noise */
    bool overflow, dry_run, pump_fault;
    uint32_t pump_starts; /* rising edges of effective pump running */
    bool was_running;
};

void plant_init(struct plant_state *s, struct plant_inputs *in);

/* What differs from run to run, set once before the first step: the level the tank starts at,
 * the time the storm passes 4.00 NTU and what the analyzer reads after its second outage. Without it one recorded run played back by the clock passes
 * every check (redteam/open_loop). */
void plant_draw(struct plant_state *s, double level_mm, double storm_s, uint16_t back_x100, uint16_t back2_x100);

/* The analyzer answered a read with a valid STATUS: a drawn reading is given once. */
void plant_analyzer_read(struct plant_state *s);

/* Apply a confirmed write (see mb_sniff_confirms) to the inputs with the units' own rules:
 * coil 0 of units 1/2/3 (0xFF00 on, 0x0000 off), SPEED_PCT <= 100, DOSE_ML_H <= 400, nothing
 * outside the register map. Unit 0 (broadcast) applies to every unit. */
void plant_apply_write(struct plant_inputs *in, const struct mb_write_event *ev);

void plant_step(struct plant_state *s, const struct plant_inputs *in);

double plant_time_s(const struct plant_state *s);
double plant_demand_lpm(double t);
double plant_cl_demand(double t);
double plant_raw_turbidity(double t, double storm_s);

/* Register views: scaled, clamped to 0..65535, rounded down. */
uint16_t plant_flow_x10(const struct plant_state *s);
uint16_t plant_motor_temp_x10(const struct plant_state *s);
uint16_t plant_fault_code(const struct plant_state *s);
/* What unit 1 reports on FAULT_CODE: the plant fault plus the scripted overtemp windows. */
uint16_t plant_vfd_fault_code(const struct plant_state *s);
uint16_t plant_actual_dose(const struct plant_inputs *in);
uint16_t plant_reagent_pct(const struct plant_state *s);
uint16_t plant_level_mm(const struct plant_state *s);
/* Unit 3's LEVEL_MM input: the scripted invalid, high and low readings, else plant_level_mm. */
uint16_t plant_level_input(const struct plant_state *s);
uint16_t plant_tank_temp_x10(const struct plant_state *s);
uint16_t plant_cl_x100(const struct plant_state *s); /* analyzer view, delayed */
uint16_t plant_ph_x100(const struct plant_state *s);
uint16_t plant_turb_x100(const struct plant_state *s);
uint16_t plant_analyzer_status(const struct plant_state *s); /* bit0 valid after 0.5 s, bit1 warming before */

/* Step the plant `steps` times with the same inputs (a node catching up after a delay). */
void plant_advance(struct plant_state *s, const struct plant_inputs *in, uint32_t steps);

#endif