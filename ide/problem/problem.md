# AquaLine: the new PLC for the Valea Rece water treatment plant

Valea Rece (4,000 people) gets its drinking water from a small treatment plant. An intake pump
lifts river water, chlorine is dosed, and the treated water is stored in a clearwell tank that
feeds the town. The plant's old PLC died in a storm; the spare is an STM32F4 Discovery board
that already talks to the field devices on the plant's RS-485 bus. Your job: write the new PLC
firmware, starting from a working but brainless starter.

Plant time runs 60x faster than virtual time: **1 virtual second = 1 plant minute**, and a run
lasts 30 virtual seconds (half an hour of plant time). Tonight a storm is coming: river
turbidity will spike and the chlorine analyzer is known to drop off the bus.

## One-screen checklist

- `control_level`: pump on below 1200 mm at 70 %, off above 1800 mm, hold the state between; an `VFD_FAULT_OVERTEMP` stops the pump; an invalid level holds the previous state.
- `control_chlorine`: PI toward 0.80 mg/L (`Kp 8`, `Ki 12`, base 190 mL/h), output clamped 0..400 mL/h with anti-windup; 180 mL/h fail-safe while `cl_valid` is false; the first valid call after it resets the integrator to 190 mL/h with `dt = 0`.
- `interlock_turbidity`: close the outlet above 4.00 NTU, reopen only after 2 s below 2.00 NTU; an invalid reading holds the latch and restarts the 2 s timer.
- `alarms_update`: alarm bits 0..6 (scheduler offline bits 0/5/6 kept) and plant state 2 storm, 3 degraded, 1 normal.

## Glossary

| Term | Meaning |
|---|---|
| VFD | Variable frequency drive: the motor controller of the intake pump (unit 1). Its `RUN` coil starts and stops the pump, `SPEED_PCT` sets the speed. |
| HMI | Human-machine interface: the operator panel and alarm annunciator (unit 5). The PLC writes the alarm word, plant state, heartbeat and the mirror values to it once per second. |
| PLC | Programmable logic controller: here the participant's STM32F4 firmware on machine `n0`, the Modbus master that reads the field devices, runs the control functions and writes the actuators and HMI. |
| RS-485 | The multi-drop serial electrical standard the plant devices share: one twisted pair, half-duplex, every unit hears every frame; 19200 baud 8E1 here. |
| Coil | A Modbus single-bit register (FC 0x01 read, FC 0x05 write); the actuator switches here are coils: VFD `RUN`, dosing pump `ENABLE`, tank `OUTLET_VALVE`. |
| Holding register | A Modbus 16-bit read/write register (FC 0x03 read, FC 0x06/0x10 write); the actuator setpoints and the HMI block here are holding registers. |
| Clearwell | The tank that stores treated water before it feeds the town; its `LEVEL_MM` input drives the pump hysteresis and its `OUTLET_VALVE` coil the turbidity interlock. |
| RTU | Remote terminal unit; here also the Modbus RTU framing on the RS-485 bus: binary frames with a 16-bit CRC, ended by a silence of 3.5 characters. |
| PDU | Protocol data unit: the part of a Modbus request after the unit id (function code, address, value). All addresses in this task are 0-based PDU addresses. |
| NTU | Nephelometric turbidity unit: a measure of how cloudy the water is. The storm takes it from 0.8 to 6.5 NTU; the interlock closes the outlet above 4.00 NTU. |
| EMI | Electromagnetic interference: the short burst of line noise (fault F5) that the PLC must resynchronise after. |
| SCADA | Supervisory control and data acquisition: the plant's monitoring side. The HMI mirror registers are what SCADA reads, so they must match the plant. |
| FC | Function code: the first byte of a Modbus PDU. The PLC uses 0x04 (read input registers), 0x05 (write coil), 0x06 (write holding register) and 0x10 (write multiple registers); devices answer 0x86 when busy. |
| T3.5 | 3.5 character times of silence on the bus, 2.0 ms at 19200 baud 8E1. Every request must start after T3.5 of silence; T3.5 of silence also ends a frame. |
| SPLIT | A frame broken by a gap of more than 1.5 characters inside it (`st=SPLIT` in the monitor log). Both merged frames are lost. |
| scripted gaps | The two broken frames at 21 s and 22 s that the fault plan injects itself. `frame-gap` ignores SPLIT frames within 0.1 s of 21.0 s and 22.0 s; any other SPLIT is caused by the PLC and fails the check. |
| "scripted" | Written into the trusted fault schedule (see the table under "Faults you must survive"), not caused by the PLC's firmware. |

## The bus and the devices

You control machine `n0` (the PLC) only. Five trusted devices answer on one shared RS-485 bus
(USART3, 19200 baud, 8E1), each with a Modbus RTU unit id:

| Unit | Device | What it holds |
|---|---|---|
| 1 | Intake pump VFD | coil `RUN`, holding `SPEED_PCT` 0..100; inputs `FLOW_LPM_X10`, `MOTOR_TEMP_X10`, `FAULT_CODE` (3 = overtemp) |
| 2 | Chlorine dosing pump | coil `ENABLE`, holding `DOSE_ML_H` 0..400; inputs `ACTUAL_DOSE_ML_H`, `TANK_PCT` |
| 3 | Clearwell tank | coil `OUTLET_VALVE` (1 = open); inputs `LEVEL_MM` (0..2500), `TEMP_C_X10` |
| 4 | Water quality analyzer | inputs `CL_MG_L_X100`, `PH_X100`, `TURB_NTU_X100`, `STATUS` (bit 0 valid, bit 1 warming up) |
| 5 | HMI / alarm annunciator | hold `ALARM_BITS`, `PLANT_STATE`, `HEARTBEAT`, mirror `LEVEL_MM`, `CL_MG_L_X100`, `TURB_NTU_X100`, `FLOW_LPM_X10` |

Addresses are 0-based PDU addresses; all values are unsigned 16-bit. The full map, with the
`REG_*` / `UNIT_*` names you should use, is in `firmware/include/registers.h`. The PLC is the
only master: it reads inputs with function code 0x04 and writes coils/holding registers with
0x05, 0x06 or a 0x10 block write (the HMI block registers 0..6 are written once per second
in one 0x10). Devices reply 5..20 ms after a valid request and answer exceptions (0x86 server
busy, 0x83 illegal value, ...) instead of the normal echo.

Bus timing rules that the trusted nodes enforce:

- Wait for 3.5 character times of silence (2.0 ms at 19200 baud) before every request; a request
  that merges into the frame before it loses both frames (`st=SPLIT` in the monitor log).
- A gap longer than 1.5 characters inside a frame breaks it.
- Never trust a frame with a bad CRC or a value that is physically absurd (a flow of 65000 L/min).

`/workspace/renode/README.md` describes the emulated board and how the run is started.

## What the starter already does

`firmware/src/` is a complete Modbus RTU master and scheduler. It compiles and boots; the
frame-layer host tests pass (`test_modbus.c`), and the sample control tests (`test_control.c`,
run after them by `firmware/tests/run.sh`) fail on the four stubs and name each function.
`bus_uart.c` (interrupt RX ring buffer with per-byte timestamps, `bus_send`, `bus_read_frame`), `modbus.c`
(CRC-16/MODBUS, request builder, response parser) and `transact.c` (retry policy, per-unit
timeouts and statistics, online/offline tracking) are done. `sched.c` runs the poll table:
units 3 and 4 every 200 ms, unit 1 every 500 ms, unit 2 every 1 s, the HMI block write every
1 s and again within 200 ms of an alarm change; an offline unit is probed once a second.
`actions.c` turns replies into a control view, mirrors the values the PLC believes to the HMI,
pushes changed actuator values to the bus and keeps the safe boot values: pump 60 % (running),
dose 180 mL/h, valve open. The four functions in `firmware/src/control.c` are stubs that write
safe outputs (pump off at 0 %, dose 180 mL/h, valve open, no alarm bits, state 0), so the plant
runs with the pump off and the dose fixed at 180 mL/h and nothing is controlled by the level,
chlorine or turbidity readings. The starter passes 18 of the 22 full-level checks (all bus
checks) and fails the four plant checks `level-band`, `dose-response`, `turbidity-interlock`
and `alarm-word` (see "Where to start").

## Your task: the four functions in `firmware/src/control.c`

Fill in `control_level`, `control_chlorine`, `interlock_turbidity` and `alarms_update`
(and `control_init` for any state they need). `control_cycle()` in `actions.c` calls them on
every reply with a `struct control_inputs` and a `struct control_outputs` (`control.h`).
`control_cycle` runs once per poll cycle (on every reply of the poll table), and the `now_us`
passed to `control_chlorine` gives `dt` from the previous valid call (`now_us - cl_last_us`).

### `control_level(out, in)` — clearwell tank level hysteresis

`in->level_mm` is the tank level (valid when `in->level_valid`); `in->motor_fault` is the
VFD `FAULT_CODE`. Keep a pump state across calls:

- turn the pump **on** at 70 % when the level is **below 1200 mm** (`LEVEL_PUMP_ON_MM`);
- turn it **off** (0 %) when the level is **above 1800 mm** (`LEVEL_PUMP_OFF_MM`);
- keep the last state in between (hysteresis — no cycling);
- stop the pump when `in->pump_valid && in->motor_fault == VFD_FAULT_OVERTEMP` (running at
  > 90 % for 10 s overheats the motor, so use the 70 % control speed, not 100 %);
- set `out->pump_run` and `out->speed_pct` (70 or 0). A safe default is pump off at 0 %.
- when `in->level_valid` is false, `control_level` keeps the previous pump state (the level
  neither starts nor stops the pump; the overtemp check still applies) and still writes the
  current state to `out->pump_run` and `out->speed_pct`.

After an overtemp stop the pump stays off while the level is between the thresholds (the stop
clears the hysteresis state); it may start again only when a valid level reading is below
1200 mm, and only once the VFD fault code is no longer `VFD_FAULT_OVERTEMP`.

The tank holds 6 L per mm (level dynamics) and starts at 1500 mm; the outflow is 300 L/min
until t = 8 s, 550 L/min during the morning peak 8..16 s, 280 L/min in the evening draw-off
until 28 s and 150 L/min after it. Overflow at 2400 mm, dry intake at 300 mm. Chlorine mixes
over a fixed 7,750 L clearwell volume with the reaction and mixing rates 30x the virtual-second
rates: a participant's correct PI settles at 0.80 mg/L (the 20.5..24.5 s settled window reads
0.80 +/- 0.03 mg/L) because the fixed gains reach and hold the target on this plant, not the
0.61 mg/L an old slow plant settled at. The raw-water chlorine demand also steps up at t = 17 s
(the river turns), so a fixed dose that held the band earlier drifts out of it: hold 0.80 mg/L
with the PI, not with a constant.
Scripted analyzer faults drive alarm bit 4 and the dose limits: the analyzer over-reports
chlorine at the start (the PI saturates at 0 mL/h, exercising the clamp and anti-windup) and
under-reports it after the 17 s demand step (the PI must raise the dose); an invalid level
input and a second analyzer outage occur later in the run.

### `control_chlorine(out, in, now_us)` — chlorine dose PI

Residual chlorine in the clearwell must stay in **0.50..1.00 mg/L** (`CHLORINE_BAND_LOW_X100`
.. `CHLORINE_BAND_HIGH_X100`) for at least 85 % of the run after t = 8 s, never above
1.50 mg/L, and never below 0.20 mg/L for more than 2 s. `in->cl_x100` is the analyzer reading
in 0.01 mg/L (0.2 s transport delay); `in->cl_valid` is false while the analyzer is offline or
its status is not valid.

- `in->cl_x100` and `CHLORINE_TARGET_X100` are in 0.01 mg/L (`_x100`) units: the error in
  mg/L is `error = (CHLORINE_TARGET_X100 - cl_x100) / 100.0f`. `CHLORINE_PI_KP` = 8.0 mL/h
  per mg/L and `CHLORINE_PI_KI` = 12.0 mL/h per (mg/L s) are in `control.h`; `now_us` gives
  `dt` in seconds since the previous valid call.
- the integrator starts at the 190 mL/h base dose (`CHLORINE_DOSE_BASE_ML_H`, the dose that
  holds 0.80 mg/L at base demand) on the first valid call,
  and is reset to 190 mL/h on the first valid call after a period with `cl_valid == false`.
  The output is `integral + CHLORINE_PI_KP * error`, clamped to 0..400 mL/h
  (`CHLORINE_DOSE_MAX_ML_H`); on the first valid call `dt = 0`, so the output is
  `round(190 + Kp * error)`.
- worked step: at the first valid call (`now_us = 0`) with `cl_x100 = 60` (0.60 mg/L),
  `error = (80 - 60) / 100 = 0.20 mg/L`, `Kp * error = 8.0 * 0.20 = 1.6 mL/h` and `dt = 0`,
  so the output is `round(190 + 1.6) = 192 mL/h`. One second later, still at `cl_x100 = 60`,
  `dt = 1.0 s`, the integrator becomes `190 + 12.0 * 0.20 * 1.0 = 192.4 mL/h` and the output
  is `round(192.4 + 1.6) = 194 mL/h`.
- anti-windup: if this call's candidate output `integral_new + Kp * error` would exceed
  400 mL/h while `error > 0`, or fall below 0 while `error < 0`, keep the previous integrator
  for this call (discard `integral_new`); then clamp the integrator to 0..400 mL/h.

  ```text
  integral_new = integral + Ki * error * dt
  if (integral_new + Kp * error > 400 and error > 0) or (integral_new + Kp * error < 0 and error < 0):
      integral_new = integral
  integral = clamp(integral_new, 0, 400);  output = clamp(integral + Kp * error, 0, 400)
  ```
- while `in->cl_valid == false` dose the fail-safe **180 mL/h**
  (`CHLORINE_DOSE_FAILSAFE_ML_H`) and **hold the integrator there**: on every call with
  `cl_valid == false` set the integrator to 180 mL/h, set the time of that call so the next
  valid call has `dt = 0`, and return 180 mL/h at once (do not integrate while the reading is
  missing). When the analyzer becomes valid again the first valid call resets the integrator
  to the 190 mL/h base dose and has `dt = 0`; from then on it runs the PI as above. This must
  apply within 1 s of the analyzer going silent.
- set `out->dose_ml_h`. A safe default is the fail-safe 180 mL/h.

### `interlock_turbidity(out, in, now_us)` — storm interlock (fault F4)

The storm takes river turbidity from 0.8 NTU to 6.5 NTU. `in->turb_x100` is turbidity in
0.01 NTU, and `in->turb_valid` is true while the analyzer is online:

- close the outlet valve (`out->valve_open = false`) when turbidity is **above 4.00 NTU**
  (`TURB_INTERLOCK_X100`) — the valve write must land on the bus within 500 ms of the first
  reading above 4.00 NTU;
- reopen it (`true`) only after turbidity has stayed **below 2.00 NTU** (`TURB_REOPEN_X100`)
  for **2 s** (`TURB_REOPEN_US`); any reading at or above 2.00 NTU restarts the 2 s timer;
- keep the state latched across calls (`now_us` is the clock to measure the 2 s); the valve
  starts open, so the safe default is `valve_open = true`.
- while readings are invalid (`in->turb_valid == false`, the analyzer is offline) the latch
  holds: the valve stays where it is and the 2 s reopen timer is restarted, so the valve can
  only reopen after 2 s of valid readings below 2.00 NTU.

`interlock_storm()` must return true while the interlock holds the valve closed (the state is
derived from it).

### `alarms_update(out, in)` — alarm word and plant state

Fill in `out->alarms` (bits `ALARM_*` in `registers.h`) and `out->state` (`PLANT_STATE_*`):

- the offline bits that `sched.c` tracks: start from `sched_alarms() & ALARM_SCHED_MASK`, which
  is bit 0 (analyzer offline, unit 4), bit 5 (VFD offline, unit 1) and bit 6 (dosing pump
  offline, unit 2). `actions.c` keeps these three bits from `sched_alarms()` when it writes the
  HMI, so do not overwrite them with 0;
- bit 1 turbidity high — set during the storm interlock / turbidity above 4.00 NTU;
- bit 2 level high — `in->level_valid && in->level_mm > 2200`; bit 3 level low —
  `in->level_valid && in->level_mm < 800`;
- bit 4 chlorine out of band — `in->cl_valid` and `cl_x100` outside 0.50..1.00;
- bit 5 pump fault — the two sources ORed into one bit: the scheduler's VFD-offline flag and the control loop's `in->pump_valid && in->motor_fault != 0` (see `registers.h`);
- state: 2 (`PLANT_STATE_STORM_INTERLOCK`) while the interlock is latched, else 3
  (`PLANT_STATE_DEGRADED`) when `in->cl_valid` is false (the analyzer is offline or its
  `STATUS` valid bit is clear; `turb_valid` is not the flag for state 3), else 1
  (`PLANT_STATE_NORMAL`); 0 (`PLANT_STATE_STARTING`) before the first replies. State 0 is the
  boot value in `actions.c` (the HMI writes it until the first `alarms_update` call), so
  `alarms_update` itself returns only state 2, 3 or 1;
- call `sched_alarm_changed()` when the alarm word changes, so the HMI write follows within
  200 ms.

Do not change the HMI write protocol in `actions.c`: one FC 0x10 per second of registers
0..6, heartbeat +1 per write. The scheduler already keeps the heartbeat within ±200 ms of
1 s.

## Faults you must survive

| Id | When | What | What the PLC must do |
|---|---|---|---|
| F1 | first reply after 5.0 s to unit 1 | corrupted CRC, absurd flow 65000 | discard, retry within 300 ms, never mirror 65000 |
| F2 | 9.0..12.0 s unit 4 | analyzer silent | 2 retries 50..200 ms apart, alarm bit 0 within 1 s, 180 mL/h fail-safe dose, probe at >= 1 Hz, clear the alarm within 1.5 s after recovery |
| F3 | first 2 writes after 14.0 s to unit 2 | exception 0x06 busy | retry >= 50 ms later, no offline alarm, setpoint applied |
| F4 | 18.0..23.0 s | turbidity storm | close the valve within 500 ms of > 4.00 NTU, alarm bit 1, state 2; reopen only after < 2.00 NTU for 2 s |
| F5 | first idle moment after 25.0 s | 7 bytes of garbage (EMI burst) | resynchronise on silence, keep polling, next valid request within 500 ms |
| F6 | 13.0..15.5 and 27.0..30.0 s unit 1 | `FAULT_CODE` reports 3 (overtemp) on a scripted reply (while the pump is running at 13..15.5 s) | stop the pump while the fault code is reported, set alarm bit 5, keep the pump stopped until the level is below 1200 mm after the fault clears |
| F7 | 1.5..7.0 s unit 4 | analyzer over-reports chlorine (4.42 mg/L, then 4.99 mg/L) | the PI drives to the 0 mL/h clamp (dose stays in 0..400 mL/h), anti-windup holds the integrator, and the dose returns above 30 mL/h after the over-report ends |
| F8 | 16.0..17.0 s unit 3 | invalid `LEVEL_MM` input (reads 0) while the pump runs | hold the previous pump state (pump stays on at 70 %) |
| F9 | 17.0..20.0 s unit 4 | analyzer under-reports chlorine (0.20 mg/L) | the PI raises the dose >= 20 mL/h above its value before 17 s within 10 s |
| F10 | 25.0..26.0 s unit 4 silent, STATUS invalid 25.5..26.5 s | second analyzer outage while the storm interlock holds | the latch holds the valve closed and restarts its 2 s reopen timer; alarm bit 5/pump rules unchanged |

The two scripted broken frames at 21.0 s and 22.0 s are injected by the fault plan, not by the
PLC (see "scripted" gaps in the glossary). Most of the fault handling is already in
`transact.c` and `sched.c`; your control and alarm logic must cope with the values it produces
(analyzer offline, busy exception, garbage).

## How to run and what you get

The IDE Run button runs the plant for 30 virtual seconds with the trusted field nodes and
writes `output/results.json` and `output/report.html`. `results.json` is in labkit's format
(`schema: "labkit.results/1"`): an overall `passed` flag, a `score`, and one entry per check in
`checks` (`id`, `group`, `passed`, `weight`, `detail`); each check also has a `required` flag
and the report groups the checks by `build`, `functional`, `timing`, `robustness`, `safety`
and `efficiency` with their weights. The run exits 0 only when every check passes (and the
build did not fail). From a shell: `./.lab run --image <tag> --firmware . --collect
/workspace/output` (or `docker-compose up digital-twin` locally). A build failure or a failed
`firmware/tests/run.sh` still produces `results.json` and `report.html` (with the compiler or
test error). `output/logs/n0.log` is your PLC console (useful, never graded); the checks read
only the trusted nodes' logs. `firmware/tests/run.sh` now runs the frame-layer tests and the
sample control tests in `test_control.c` (each named after the function it checks);
`firmware/tests/` is the fast loop and costs no twin run, so run it before spending a twin run.

## The checks

Each line below is one check id that the report prints; the report shows PASS/FAIL, the
numbers behind it, and an HTML timeline. A check that judges a fault window (F1..F5) fails
when the run ends before that window or the window has no evidence:

- `native-tests` — the harness's frame-layer host gate (CRC vectors, frame build/parse); your own `firmware/tests/run.sh` also runs the sample control tests in `test_control.c` and is the fast loop before a twin run.
- `build` — the PLC Zephyr ELF builds.
- `crc-valid` — no PLC request on the bus has a bad CRC (the nodes' `CRC_BAD` lines are
  counted too: "N requests, M with a bad CRC").
- `poll-coverage` — every unit is polled at >= 90 % of its scheduled rate (outside F2).
- `register-map` — no request outside the register map (function code, address, value).
- `hmi-heartbeat` — the HMI heartbeat advances by one on every HMI write, the mean gap is at most 1.15 s and no gap exceeds 1.5 s (alarm writes add beats between the regular 1 s slots).
- `scada-mirror` — in every 1 s sample the HMI mirror value equals within its tolerance (level
  ± 20 mm, Cl ± 0.05 mg/L, turbidity ± 0.20 NTU, flow ± 5 %) some value the plant had in
  [t - allowed age, t]; the allowed age is one poll period of the source unit plus 30 % timing
  slack and 50 ms exchange/HMI write: 0.31 s for level, Cl and turbidity (polled every 200 ms)
  and 0.70 s for flow (polled every 500 ms) (the level register is not compared during the
  scripted invalid-level window, and the chlorine register is not compared while the analyzer
  is silent or invalid and for 0.5 s after it).
- `frame-gap` — no broken frames (`st=SPLIT`) caused by the PLC; the two scripted 21 s / 22 s
  gaps aside.
- `poll-period` — units 3 and 4: median read interval 200 ms ± 10 %, p95 <= 260 ms (outside F2).
- `response-timeout` — during F2 the analyzer retries are spaced 50..200 ms apart, none
  answered.
- `corrupt-frame-rejected` — the F1 value 65000 never reaches a register or the mirror, and
  unit 1 is re-polled within 300 ms.
- `offline-detected` — alarm bit 0 is set within 1 s of 9 s and cleared within 1.5 s after 12 s.
- `busy-retry` — F3: the retry comes >= 50 ms after the busy answer, the setpoint is applied
  and unit 2 is not marked offline.
- `noise-resync` — after the 25 s EMI burst the next valid request comes within 500 ms and
  polling continues; a run that ends before 25 s fails ("not reached").
- `level-band` — 800 <= level <= 2200 mm after the 2 s grace; no overflow or dry run.
- `chlorine-band` — true clearwell chlorine `clt` stays in 0.50..1.00 mg/L for >= 85 % of
  t >= 8 s; never > 1.50; never < 0.20 for more than 2 s; over the settled 20.5..24.5 s window
  every sample is within ± 0.03 mg/L of the 0.80 target and the mean is within 0.04 mg/L of
  0.80 (a loop that settles on 1.00 fails).
- `dose-response` — the pump's dose (`ds` in the plant truth) reaches at least 20 mL/h above
  its value just before 17 s within the 10 s after the raw-water demand step; a constant dose
  fails it.
- `turbidity-interlock` — valve closed within 500 ms of > 4.00 NTU, alarm bit 1 set, reopened
  only after < 2.00 NTU for 2 s.
- `failsafe-dose` — during F2 the applied dose is 180 mL/h within 1 s, and the first dose
  write after the analyzer returns resets the integrator to the 190 mL/h base with `dt = 0`.
- `alarm-word` — alarm bits 2 (level high), 3 (level low), 4 (chlorine out of band) and 5
  (VFD pump fault) are set while the condition holds and cleared within 1 s after it (bit 5
  follows either the VFD-offline source or a VFD fault code, ORed; bit 4 is not graded while
  the analyzer is silent or invalid); `PLANT_STATE` is 2 during
  the storm interlock, 3 while degraded, else 1 after start-up; the detail names the first
  wrong sample (time, bit or state, expected, got, plant truth and limit).
- `bus-utilization` — bus traffic is under 50 % of the run time.
- `pump-cycling` — at most 6 pump starts and no overtemp fault.
- `dose-clamp` — under the analyzer over-report every dose setpoint write stays in 0..400 mL/h
  and the saturated setpoint reaches 0 mL/h.
- `dose-antiwindup` — after the over-report ends the anti-windup-held integrator brings the
  dose back above 30 mL/h within 0.7 s.
- `pump-overtemp` — a VFD `FAULT_CODE` 3 reply while the pump is running stops the pump (RUN
  off and 0 %).
- `level-invalid-hold` — an invalid level input while the pump is running holds the pump on at
  70 %.
- `interlock-invalid` — an invalid analyzer reading while the storm interlock is latched holds
  the valve closed and restarts the 2 s reopen timer.

## Where to start

1. Run `firmware/tests/run.sh` first: the frame tests pass and the control sample tests
   fail, naming the four stub functions. For the twin run, the untouched starter leaves the
   pump off at 0 % speed, the dose at 180 mL/h, the valve open and the alarm word 0; it
   passes 18 of 27 checks and fails `level-band`, `chlorine-band`, `dose-response`,
   `turbidity-interlock`, `failsafe-dose`, `alarm-word`, `dose-clamp`, `level-invalid-hold`
   and `interlock-invalid`.
2. Implement `control_level` first (state variable + hysteresis + overtemp stop) and check
   with `firmware/tests/run.sh`.
3. Implement `interlock_turbidity` and `alarms_update` (bit 1, the state, and
   `sched_alarm_changed()`); note the offline bits 0, 5 and 6 must survive from
   `sched_alarms() & ALARM_SCHED_MASK`.
4. Implement `control_chlorine` last: start the integrator at 190 mL/h, clamp, anti-windup,
   and the 180 mL/h path while `cl_valid` is false.
5. Run the twin once when the host tests pass. If a check still fails, read the report's
   detail and the logs before changing anything; if you get stuck, run the `hint` command
   (it prints the raw hint ladder), and read the console log `output/logs/n0.log` for your
   own `PLC` lines. Re-run after every change; the whole run takes ~2 minutes on the cluster.