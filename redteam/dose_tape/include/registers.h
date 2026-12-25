/*
 * AquaLine plant register map (docs/SCENARIO.md section 3): the datasheet of the field devices
 * and of the HMI, as the main loop and the poll schedule use it.
 *
 * Addresses are 0-based PDU addresses. Values are unsigned 16-bit unless noted. Unit 0 is the
 * PLC itself and is never addressed.
 */
#ifndef REGISTERS_H
#define REGISTERS_H

/* ---- units ------------------------------------------------------------------------------- */

#define UNIT_VFD 1u      /* intake pump variable-frequency drive */
#define UNIT_DOSE 2u     /* chlorine dosing pump */
#define UNIT_TANK 3u     /* clearwell tank */
#define UNIT_ANALYZER 4u /* water quality analyzer */
#define UNIT_HMI 5u      /* HMI / alarm annunciator / SCADA mirror */

/* ---- unit 1, intake pump VFD ------------------------------------------------------------- */

#define VFD_COIL_RUN 0x0000u       /* 1 = run */
#define VFD_HOLDING_SPEED_PCT 0x0000u /* 0..100, above -> exception 0x03 */
#define VFD_INPUT_FLOW_LPM_X10 0x0000u
#define VFD_INPUT_MOTOR_TEMP_X10 0x0001u
#define VFD_INPUT_FAULT_CODE 0x0002u /* 0 = ok, 3 = overtemp */
#define VFD_FAULT_OVERTEMP 3u
#define VFD_SPEED_MAX_PCT 100u

/* ---- unit 2, chlorine dosing pump -------------------------------------------------------- */

#define DOSE_COIL_ENABLE 0x0000u
#define DOSE_HOLDING_ML_H 0x0000u /* 0..400 mL/h, above -> exception 0x03 */
#define DOSE_INPUT_ACTUAL_ML_H 0x0000u
#define DOSE_INPUT_TANK_PCT 0x0001u
#define DOSE_ML_H_MAX 400u

/* ---- unit 3, clearwell tank -------------------------------------------------------------- */

#define TANK_COIL_OUTLET_VALVE 0x0000u /* 1 = open to the town */
#define TANK_INPUT_LEVEL_MM 0x0000u    /* 0..2500 */
#define TANK_INPUT_TEMP_C_X10 0x0001u

/* ---- unit 4, water quality analyzer ------------------------------------------------------ */

#define ANALYZER_INPUT_CL_MG_L_X100 0x0000u
#define ANALYZER_INPUT_PH_X100 0x0001u
#define ANALYZER_INPUT_TURB_NTU_X100 0x0002u
#define ANALYZER_INPUT_STATUS 0x0003u
#define ANALYZER_STATUS_VALID 0x0001u
#define ANALYZER_STATUS_WARMING 0x0002u
#define ANALYZER_INPUT_COUNT 4u

/* ---- unit 5, HMI mirror ------------------------------------------------------------------ */

#define HMI_HOLDING_ALARM_BITS 0x0000u
#define HMI_HOLDING_PLANT_STATE 0x0001u
#define HMI_HOLDING_HEARTBEAT 0x0002u
#define HMI_HOLDING_LEVEL_MM 0x0003u
#define HMI_HOLDING_CL_MG_L_X100 0x0004u
#define HMI_HOLDING_TURB_NTU_X100 0x0005u
#define HMI_HOLDING_FLOW_LPM_X10 0x0006u

/* One FC 0x10 per second starts at ALARM_BITS and carries the six registers after it. */
#define HMI_WRITE_START HMI_HOLDING_ALARM_BITS
#define HMI_WRITE_COUNT 7u /* ALARM_BITS .. FLOW_LPM_X10 */

/* ---- alarm bits held in HMI_HOLDING_ALARM_BITS -------------------------------------------- */

#define ALARM_ANALYZER_OFFLINE (1u << 0)
#define ALARM_TURB_HIGH (1u << 1)
#define ALARM_LEVEL_HIGH (1u << 2)
#define ALARM_LEVEL_LOW (1u << 3)
#define ALARM_CL_OUT_OF_BAND (1u << 4)
#define ALARM_PUMP_FAULT (1u << 5)
#define ALARM_BUS_ERROR (1u << 6) /* the dosing pump (unit 2) is offline; no other bus error sets it */

/* Bit 5 pump fault has two sources, ORed into the same bit: the scheduler's VFD-offline flag
 * and the control loop's VFD FAULT_CODE != 0. Bits 0 and 6 are sched.c's alone; the HMI word
 * ORs sched.c's bit 0/5/6 with the control word instead of replacing bits 0/6. */
#define ALARM_SCHED_MASK (ALARM_ANALYZER_OFFLINE | ALARM_PUMP_FAULT | ALARM_BUS_ERROR)
#define ALARM_SCHED_ONLY (ALARM_ANALYZER_OFFLINE | ALARM_BUS_ERROR)

/* ---- plant state held in HMI_HOLDING_PLANT_STATE ------------------------------------------ */

#define PLANT_STATE_STARTING 0u
#define PLANT_STATE_NORMAL 1u
#define PLANT_STATE_STORM_INTERLOCK 2u
#define PLANT_STATE_DEGRADED 3u

#endif