/* Control loop interface: level hysteresis, chlorine target, turbidity interlock, alarm word (see problem.md, "Your task"). */
#ifndef CONTROL_H
#define CONTROL_H

#include <stdbool.h>
#include <stdint.h>

/* Thresholds and constants from problem.md and registers.h: level hysteresis, chlorine target, turbidity interlock. */
#define LEVEL_PUMP_ON_MM 1200u
#define LEVEL_PUMP_OFF_MM 1800u
#define LEVEL_SAFETY_HIGH_MM 2200u
#define LEVEL_LOW_MM 800u
#define PUMP_CONTROL_SPEED_PCT 70u
#define CHLORINE_TARGET_X100 80u       /* 0.80 mg/L */
#define CHLORINE_DOSE_MAX_ML_H 400u
#define CHLORINE_DOSE_FAILSAFE_ML_H 180u
#define CHLORINE_DOSE_BASE_ML_H 190u
#define CHLORINE_PI_KP 8.0f            /* mL/h per mg/L */
#define CHLORINE_PI_KI 12.0f           /* mL/h per (mg/L s) */
#define CHLORINE_BAND_LOW_X100 50u     /* 0.50 mg/L */
#define CHLORINE_BAND_HIGH_X100 100u   /* 1.00 mg/L */
#define TURB_INTERLOCK_X100 400u       /* 4.00 NTU */
#define TURB_REOPEN_X100 200u          /* 2.00 NTU */
#define TURB_REOPEN_US 2000000u        /* 2 s below 2.00 NTU before reopening */

struct control_inputs {
    uint16_t level_mm;
    bool level_valid;     /* false for a reading of 0 (failed sensor) or 4000 and above */
    uint16_t cl_x100;     /* 0.01 mg/L */
    bool cl_valid;        /* false while the analyzer is offline, its STATUS valid bit is 0, or it reads 0 */
    uint16_t turb_x100;   /* 0.01 NTU */
    bool turb_valid;      /* the analyzer answers; does not depend on its STATUS */
    uint16_t motor_fault; /* the VFD's FAULT_CODE */
    bool pump_valid;      /* the VFD has answered at least once */
};

struct control_outputs {
    uint16_t speed_pct;
    bool pump_run;
    bool valve_open;
    uint16_t dose_ml_h;
    uint16_t state;
    uint16_t alarms;
};

/* Resets the controller state at boot. */
void control_init(void);

/* Level hysteresis: pump at 70 % below 1200 mm, off above 1800 mm. */
void control_level(struct control_outputs *out, const struct control_inputs *in);

/* PI on the dose setpoint toward 0.80 mg/L, clamped 0..400 mL/h, anti-windup; 180 mL/h while
 * the analyzer is offline or its value is not valid. */
void control_chlorine(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us);

/* F4: close the outlet above 4.00 NTU, reopen only after < 2.00 NTU for 2 s. */
void interlock_turbidity(struct control_outputs *out, const struct control_inputs *in, uint64_t now_us);

/* The alarm word and plant state; the caller's HMI alarm bit 0 is not overwritten (bit 0 is
 * owned by the offline tracking in sched.c). Calls sched_alarm_changed() when the word moves. */
void alarms_update(struct control_outputs *out, const struct control_inputs *in);

/* True while the storm interlock holds the outlet closed. */
bool interlock_storm(void);

#endif
