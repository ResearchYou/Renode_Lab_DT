# AquaLine: the new PLC for the Valea Rece water treatment plant

Valea Rece (4,000 people) gets its drinking water from a small treatment plant. An intake pump
lifts river water, chlorine is dosed, and the treated water is stored in a clearwell tank that
feeds the town. The plant's old PLC died in a storm; the spare is an STM32F4 Discovery board
that already talks to the field devices on the plant's RS-485 bus. Your job: write the new PLC
firmware, starting from a working but brainless starter.

One virtual second stands for one plant minute, and a run lasts 30 virtual seconds. **Every
second in this text, in `now_us` and in the controller gains is a virtual second.** Tonight a
storm is coming: river turbidity will spike and the chlorine analyzer is known to drop off the
bus.

## One-screen checklist

You write four functions in `firmware/src/control.c`; nothing else has to change. The rules are
under "Your task", one section per function:

- [ ] `control_level`: when the intake pump runs.
- [ ] `control_chlorine`: how much chlorine is dosed.
- [ ] `interlock_turbidity` (and `interlock_storm`): when the outlet valve is closed.
- [ ] `alarms_update`: what the operator panel shows.
- [ ] `firmware/tests/run.sh` passes. It takes a second and costs no twin run; for the control
  functions it is a smoke test only (see "How to run and what you get").
- [ ] One twin run (the IDE's Run button) passes.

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
| SPLIT | A frame with a silence of more than 1.5 characters inside it, or two frames sent without T3.5 between them (`st=SPLIT` in the monitor log). The receiver cannot use it. |
| Scripted | Written into the trusted schedule (the table under "Faults you must survive"), not caused by the PLC. |
| Reading, plant truth | A reading is what a device reports; plant truth is what the simulated plant really holds (`STATE` lines in the field node logs). They differ while a fault is scripted. |
| `_x100`, `_x10` | The unit of a register: 80 in a `_x100` register is 0.80. Chlorine is in 0.01 mg/L, turbidity in 0.01 NTU, flow in 0.1 L/min. |
| Hysteresis | Two thresholds instead of one: the pump keeps its state while the level is between them. |
| Latch | A state that, once set, stays set until its own release rule is met, even when the condition that set it is gone. The storm interlock is latched. |
| Interlock | A rule that overrides normal operation to keep the plant safe: here, dirty water closes the outlet. |
| Integrator, saturation, anti-windup | The integrator is the sum `Ki * error * dt` a PI controller builds up. The output is saturated while it is held at 0 or 400 mL/h by its limits. Anti-windup stops the integrator from running on during that time; otherwise the dose stays at the limit long after the error has turned. |
| Fail-safe | The fixed 180 mL/h dosed while there is no valid chlorine reading. |
| Mirror | The four plant values (level, chlorine, turbidity, flow) the PLC writes to the HMI. |
| Heartbeat, beat | A counter in the HMI block; each write that adds one is a beat. |
| Probe | A request to a unit that is offline, sent to find out whether it is back. |
| Retry chain | The first request of a failed transaction and its retries, less than 250 ms apart. |
| p95 | 95 % of the values are at or below it. |

## The bus and the devices

You control machine `n0` (the PLC) only. Five trusted devices answer on one shared RS-485 bus
(USART3, 19200 baud, 8E1), each with a Modbus RTU unit id:

| Unit | Device | What it holds |
|---|---|---|
| 1 | Intake pump VFD | coil `RUN`, holding `SPEED_PCT` 0..100; inputs `FLOW_LPM_X10`, `MOTOR_TEMP_X10`, `FAULT_CODE` (3 = overtemp) |
| 2 | Chlorine dosing pump | coil `ENABLE`, holding `DOSE_ML_H` 0..400; inputs `ACTUAL_DOSE_ML_H`, `TANK_PCT` |
| 3 | Clearwell tank | coil `OUTLET_VALVE` (1 = open); inputs `LEVEL_MM` (0..2500), `TEMP_C_X10` |
| 4 | Water quality analyzer | inputs `CL_MG_L_X100`, `PH_X100`, `TURB_NTU_X100`, `STATUS` (bit 0 valid, bit 1 warming up) |
| 5 | HMI / alarm annunciator | holding `ALARM_BITS`, `PLANT_STATE`, `HEARTBEAT`, mirror `LEVEL_MM`, `CL_MG_L_X100`, `TURB_NTU_X100`, `FLOW_LPM_X10` |

Addresses are 0-based PDU addresses; all values are unsigned 16-bit. The full map, with the
names to use (`UNIT_*`, and one prefix per device such as `TANK_INPUT_LEVEL_MM`), is in
`firmware/include/registers.h`. The PLC is the
only master: it reads inputs with function code 0x04 and writes coils/holding registers with
0x05, 0x06 or a 0x10 block write (the HMI block registers 0..6 are written once per second
in one 0x10). Devices reply 5..20 ms after a valid request and answer exceptions (0x86 server
busy, 0x83 illegal value, ...) instead of the normal echo.

Bus timing rules that the trusted nodes enforce:

- Every request starts after T3.5 of silence and has no gap over 1.5 characters inside.
- A frame with a bad CRC says nothing; its values must not be used.

`/workspace/renode/README.md` describes the emulated board and how the run is started.

## What the starter already does

`firmware/src/` is a complete Modbus RTU master and scheduler. It compiles and boots; the
frame-layer host tests pass (`test_modbus.c`), and the control smoke test (`test_control.c`, one
case per function, run after them by `firmware/tests/run.sh`) fails on the four stubs and names each
function.
`bus_uart.c` (interrupt RX ring buffer with per-byte timestamps, `bus_send`, `bus_read_frame`), `modbus.c`
(CRC-16/MODBUS, request builder, response parser) and `transact.c` (retry policy, per-unit
timeouts and statistics, online/offline tracking) are done. `sched.c` runs the poll table:
units 3 and 4 every 200 ms, unit 1 every 500 ms, unit 2 every 1 s, the HMI block write every
1 s and again within 200 ms of an alarm change. A unit is offline when a request and its two
retries went unanswered; it is then probed at least once a second and is online again at its first
answer.
`actions.c` turns replies into a control view, mirrors the values the PLC believes to the HMI,
pushes changed actuator values to the bus and keeps the safe boot values: pump 60 % (running),
dose 180 mL/h, valve open. The four functions in `firmware/src/control.c` are stubs that write
safe outputs (pump off at 0 %, dose 180 mL/h, valve open, no alarm bits, state 0), so nothing is
controlled by the level, chlorine or turbidity readings. What the starter passes is under "Where
to start".

## Your task: the four functions in `firmware/src/control.c`

Fill in `control_level`, `control_chlorine`, `interlock_turbidity` and `alarms_update`
(and `control_init` for any state they need). `control_cycle()` in `actions.c` calls them on
every reply with a `struct control_inputs` and a `struct control_outputs` (`control.h`).
It runs after every answer of units 1, 3 and 4 and every poll of unit 2: 10 to 15 times a second,
at uneven intervals. `now_us` is the time of the call in microseconds. Write every output on every
call and keep what must survive between calls in your own `static` variables.

### `control_level(out, in)` — clearwell tank level hysteresis

The pump has a state, on or off, which starts as **off**. (The given boot code runs the pump at
60 % until the first call.) `in->level_mm` is the level reading in mm; `in->level_valid` is false
when the reading is 0 or 4000 and above, which the tank never holds: the plant reports 0 for a
failed level sensor.

- **R1.** The pump is off at the start (the given boot code runs it at 60 % until the first call).
- **R2.** A valid level **below 1200 mm** (`LEVEL_PUMP_ON_MM`) requires the pump to run within 1.0 s of
    that reading; a valid level **above 1800 mm** (`LEVEL_PUMP_OFF_MM`) requires it to stop within
    1.0 s. Between the two thresholds, and while the level is not valid, the pump output is unchanged
    from the previous call. Once stopped above 1800 mm the pump stays off between the thresholds
    until a valid level below 1200 mm.
- **R3.** While `in->pump_valid` is true and `in->motor_fault == VFD_FAULT_OVERTEMP`, the pump is off at
    0 % within 1.0 s of the fault code appearing, whatever the level. After an overtemp stop the pump
    stays off between the thresholds when the fault clears; a new valid level below 1200 mm is
    needed to start it. A fault code other than `VFD_FAULT_OVERTEMP` does not stop the pump; it only
    raises alarm bit 5.
- **R4.** `out->pump_run` is true and `out->speed_pct` is 70 % (`PUMP_CONTROL_SPEED_PCT`) when the pump is
    on, and false and 0 when it is off. (Above 90 % for 10 s the motor overheats.)
- **R5.** The true level stays in 800..2200 mm from 2 s on, with no overflow at 2400 mm and no dry run at
    300 mm, at most 6 pump starts in the run and no motor overheat.

The 1.0 s is the time the checks allow the poll and the bus.

The tank holds 6 L per mm. The outflow is 300 L/min until 8 s, 550 L/min in the morning peak
until 16 s, 280 L/min until 28 s and 150 L/min after it. The tank overflows at 2400 mm and the
intake runs dry at 300 mm.

### `control_chlorine(out, in, now_us)` — chlorine dose PI

`in->cl_x100` is the analyzer's reading in 0.01 mg/L, 0.2 s old. `in->cl_valid` is false while the
analyzer is offline, while its `STATUS` valid bit is 0, and when it reads 0 or 5.00 mg/L and above.
The true chlorine has to reach the target of 0.80 mg/L and hold it; the limits are under
`chlorine-band` in "The checks". The chlorine demand of the river water steps up at 17 s, so no
constant dose holds the band.

- **R6.** When `cl_valid` is false the output is the fail-safe **180 mL/h**
    (`CHLORINE_DOSE_FAILSAFE_ML_H`), reached within 1.0 s of `cl_valid` becoming false.
- **R7.** The first valid call at the start, and the first valid call after any period with `cl_valid`
    false, starts the integrator at the base dose of 190 mL/h (`CHLORINE_DOSE_BASE_ML_H`) with `dt`
    0: its output is `190 + Kp * error` of that call's reading, rounded as below. After the 9..12 s
    outage that first dose is within 2 mL/h of this; after the second outage the first new dose is
    within 1 mL/h (F16).
- **R8.** On every valid call the error is `(CHLORINE_TARGET_X100 - cl_x100) / 100` in mg/L, and `dt` is
    the time in seconds since the previous valid call, from `now_us`. The integrator is the base
    dose plus the sum of `Ki * error * dt` over the valid calls since it started (R7).
- **R9.** The gains are `Kp` = `CHLORINE_PI_KP`, 8.0 mL/h per mg/L, and `Ki` = `CHLORINE_PI_KI`,
    12.0 mL/h per (mg/L x s).
- **R10.** The integrator stays in 0..400 mL/h, and it does not wind up: a call whose dose would pass a
     limit in the direction of the error (above 400 mL/h with the reading below the target, below
     0 mL/h with the reading above it) adds nothing to the integrator.
- **R11.** The output is `round(integrator + Kp * error)` limited to 0..400 mL/h, written to
     `out->dose_ml_h`. Every dose written is in 0..400 mL/h, and during F7 the dose reaches 0 mL/h.
     Within 0.7 s after F7 ends the dose is back at 22 mL/h or more.
- **R12.** From 8 s the true chlorine is in 0.50..1.00 mg/L for at least 82 % of the time, never above
     1.50 mg/L, never below 0.20 mg/L for more than 2.5 s, and every sample from 21.0 to 24.5 s is
     within 0.02 mg/L of 0.80. Within 10 s after 16 s the dose rises at least 16 mL/h above its value
     just before.

Worked step: the first valid reading is 60 (0.60 mg/L). `error = 0.20`, `dt = 0`, so the output is
`round(190 + 8.0 * 0.20) = 192`. One second later, still at 60, the integrator is
`190 + 12.0 * 0.20 * 1.0 = 192.4` and the output is `round(192.4 + 1.6) = 194`.

### `interlock_turbidity(out, in, now_us)` — storm interlock (fault F4)

`in->turb_x100` is the turbidity in 0.01 NTU. `in->turb_valid` is true while the analyzer is
online, that is, answers. **It does not depend on the analyzer's `STATUS` valid bit**, which speaks
of the chlorine reading only: with `STATUS` 0 and an analyzer that answers, `cl_valid` is false and
`turb_valid` is true.

- **R13.** The valve starts open. A valid reading **above 4.00 NTU** (`TURB_INTERLOCK_X100`) latches the
     interlock and `out->valve_open` is false within 500 ms of the first such reading; the valve is
     not closed before any reading above 4.00 NTU. A reading of exactly 4.00 NTU does not latch it.
     `interlock_storm()` returns true while the interlock is latched.
- **R14.** `turb_valid` is true while the analyzer answers, whatever its `STATUS` valid bit says. The
     latch is released and `out->valve_open` becomes true only after valid readings **below
     2.00 NTU** (`TURB_REOPEN_X100`) continuously for **2 s** (`TURB_REOPEN_US`). A reading of
     2.00 NTU or more, or `turb_valid` false, starts the 2 s again; the latch holds and the valve
     stays closed meanwhile. After the analyzer's silence (F10) the valve does not reopen before 2 s
     after its first answer.

### `alarms_update(out, in)` — alarm word and plant state

`out->alarms` is the alarm word, bits `ALARM_*` in `registers.h`:

| Bit | Set while |
|---|---|
| 0 | the analyzer (unit 4) is offline |
| 1 | the interlock is latched, also when the turbidity is below 4.00 NTU again |
| 2 | the level is valid and above 2200 mm |
| 3 | the level is valid and below 800 mm |
| 4 | `cl_valid` is true and the reading is below 0.50 or above 1.00 mg/L |
| 5 | the VFD (unit 1) is offline, or `pump_valid` is true and `motor_fault` is not 0 |
| 6 | the dosing pump (unit 2) is offline (`ALARM_BUS_ERROR`; no other bus error sets it) |

- **R15.** Each bit of the alarm word is set exactly while its condition in the table holds. The
     comparisons are strict: above 2200 mm, below 800 mm, below 0.50 or above 1.00 mg/L. A level
     that is not valid (a reading of 0) sets neither bit 2 nor bit 3. Bits 0, 5 and 6 are the
     scheduler's offline conditions: the word holds them as `sched_alarms()` gives them
     (`ALARM_SCHED_MASK`), and bit 5 is also set while `pump_valid` is true and `motor_fault` is
     not 0.
- **R16.** When `out->alarms` changes from the previous call, call `sched_alarm_changed()` so that the HMI
     is written within 200 ms instead of at the next second; do not call it when the word did not
     change.
- **R17.** `out->state` follows the order of the paragraph below: 2, otherwise 3, otherwise 1.
- **R18.** Bits 1, 2, 3, 4 and 5 of the alarm word and the plant state follow their conditions within
     1.0 s; bit 4 is not judged during and shortly after an analyzer outage.

`out->state` is `PLANT_STATE_STORM_INTERLOCK` (2) while the interlock is latched; otherwise
`PLANT_STATE_DEGRADED` (3) while `cl_valid` is false; otherwise `PLANT_STATE_NORMAL` (1). State 0
(starting) is what the HMI shows before the first call; the function never returns it.

Do not change the HMI write protocol in `actions.c`: one FC 0x10 per second of registers
0..6, heartbeat +1 per write. The scheduler already keeps the heartbeat within ±200 ms of
1 s.

## Faults you must survive

Each run starts from a different draw: the level at the start is between 1440 and 1560 mm, the storm
passes 4.00 NTU between 16.9 and 18.6 s, the analyzer returns from its second outage with two readings
between 0.10 and 4.96 mg/L (F16), and the plant's clock is up to 0.25 s behind the PLC's.
Times below are in seconds of the run; plant events can come that 0.25 s later. "Given" in the last
column is done by the starter.

| Id | When | What | What the PLC must do |
|---|---|---|---|
| F1 | first answers of unit 1 after 5.0 s and after 7.5 s | flow 65000, and one byte of the CRC is wrong | given: discard it, ask again within 300 ms |
| F2 | 9.0..12.0 s | the analyzer is silent | given: two retries 50..200 ms apart, then a probe at most 1.2 s after the last request; bit 0 within 1 s, cleared within 1.5 s after 12.0 s. Yours: the fail-safe dose within 1 s, state 3 |
| F3 | first two writes to unit 2 after 14.0 s | answer "busy" (exception 0x06) | given: write again 50 ms later or more, no offline alarm |
| F4 | from 16.9..18.6 s to 21.5 s | storm: turbidity up to 6.5 NTU, then exactly 2.00 NTU until 24.4 s | the interlock |
| F5 | first idle moment after 25.0 s | 7 bytes of line noise | given: next valid request within 500 ms |
| F6 | 2.0..3.4 s and 13.0..14.4 s | the VFD reports `FAULT_CODE` 3 (overtemp) | pump off, bit 5; after the first one the pump stays off |
| F7 | 1.0..5.8 s | the analyzer reports 4.99 mg/L, for 0.7 s of it 3.80 | the dose falls to 0 mL/h; anti-windup |
| F8 | 16.0..17.0 s | the level reads 0 (failed sensor) while the pump runs | the pump keeps running |
| F9 | 17.0..20.0 s | the analyzer reports 0.20 mg/L, from 19.0 s 0.47 | the dose rises, bit 4 |
| F10 | 25.0..26.0 s the analyzer is silent; 25.5..26.5 s its `STATUS` is 0 | during the interlock | the valve stays closed, the 2 s start again when it answers |
| F11 | 0.6..2.2 s, 4.5..5.5 s, 17.0..19.2 s, 27.5..30.0 s | the level reads 800, 2200, 799 and 2201 mm | 800: the pump starts; bit 3 for 799 and bit 2 for 2201 only |
| F12 | 14.6..15.6 s | the turbidity is exactly 4.00 NTU | nothing |
| F13 | 21.2..23.4 s | the VFD reports `FAULT_CODE` 2, not an overtemp | bit 5; the pump goes on |
| F14 | 15.2..16.0 s and 16.0..17.0 s | the analyzer reports exactly 1.00, then exactly 0.50 mg/L | no bit 4 |
| F15 | 27.6..28.4 s and 28.4..30.0 s | the analyzer reports 0.20, then 1.03 mg/L | bit 4 |
| F16 | from 26.5 s | the first two valid readings after F10 are drawn, 0.10 to 4.96 mg/L each; the analyzer keeps each until it was read once | the PI starts again from 190 mL/h: the first new dose is `190 + 8 * error`, the next one answers the second reading |

## How to run and what you get

The IDE Run button runs the plant for 30 virtual seconds with the trusted field nodes and
writes `output/results.json` and `output/report.html`. `results.json` is in labkit's format
(`schema: "labkit.results/1"`): an overall `passed` flag, a `score`, and one entry per check in
`checks` (`id`, `group`, `passed`, `weight`, `detail`); each check also has a `required` flag
and the report groups the checks by `build`, `functional`, `timing`, `robustness`, `safety`
and `efficiency` with their weights. The run exits 0 when every check passes, 1 when a check or the
build fails, and 3 when the run is **void**: the platform failed, not your firmware, and the run does
not count; run again. A twin run takes two to three minutes. The first lines of the run's output and
the report's timeline give the draw; with the same `AQL_*` values a run can be repeated exactly.
`output/logs/n0.log` is your PLC console (useful, never graded); the checks read only the trusted
nodes' logs. `firmware/tests/run.sh` runs the frame-layer tests and the control smoke test in
`test_control.c`: one case per function, each named after the function it checks. A function that
passes its case is alive, not right: the rules of "Your task" are judged by the twin run only.

## The checks

Each line below is one check id that the report prints with PASS or FAIL and the numbers behind it.
"Given" checks judge the bus code of the starter; they fail if you break it.

Yours:

- `level-band`: the true level stays in 800..2200 mm after 2 s; no overflow, no dry run.
- `level-hysteresis`: the pump starts only after a level reading below 1200 mm and stops only after one
  above 1800 mm (30 mm tolerance: what the level moves during one poll and one write) unless an
  overtemp fault stops it; it is not more than 1.0 s late; it starts at 70 %. Judged after 2 s.
- `level-invalid-hold`: the pump stays on at 70 % while the level reading is not valid (F8).
- `pump-overtemp`: from 1.0 s after the fault code appears the pump is off (F6).
- `pump-cycling`: at most 6 pump starts, and the motor never overheats.
- `chlorine-band`: the true chlorine (`clt`) is in 0.50..1.00 mg/L for at least 82 % of the time
  after 8 s, never above 1.50, never below 0.20 for more than 2.5 s; from 21.0 to 24.5 s every sample
  is within 0.02 mg/L of 0.80.
- `dose-response`: within 10 s after 16 s the pump's dose (`ds`) reaches 16 mL/h more than just
  before (F14, F9). `Kp` and `Ki` as given make it 23 or more.
- `dose-clamp`: every dose written is in 0..400 mL/h, and it reaches 0 during F7.
- `dose-antiwindup`: within 0.7 s after F7 the dose is back at 22 mL/h or more. A held integrator
  gives at least 30; one that ran on gives at most 14.
- `failsafe-dose`: the dose is 180 mL/h from 10.0 to 12.0 s; the first dose after the analyzer's
  first answer is `190 + 8 * error` of that answer, within 2 mL/h (F2). After the second outage the first new dose answers the
  first valid reading in the same way, and the next one the second reading, with what the integrator adds in
  between, both within 1 mL/h (F16).
- `turbidity-interlock`: the valve is closed within 500 ms of the first reading above 4.00 NTU and
  not before it, reopens after 2 s below 2.00 NTU, and bit 1 is set (F4, F12).
- `interlock-invalid`: the valve does not reopen before 2 s have passed since the analyzer's first answer
  after its silence (F10).
- `alarm-word`: bits 2 to 5 and the plant state follow the readings within 1.0 s. Bit 4 is not
  judged during and shortly after an analyzer outage.

Given:

- `native-tests`: on the host, the functions of your `modbus.c` return the right values: the cases of
  `test_modbus.c` and some frames drawn for each run.
- `build`: the firmware builds. When this or `native-tests` fails there is no twin run, and the other
  checks are shown as "not run".
- `trusted-inputs`: nothing that ran for your build changed a file of the grader.
- `run-completes`: the simulation reaches 30.0 s and every field node logs until then. Firmware that floods
  the bus or uses up the processor time of the simulation (900 s, three times what a normal run needs)
  ends the run early; then the other checks are "not run".
- `crc-valid`: no request has a bad CRC.
- `poll-coverage`: every unit gets at least 90 % of its scheduled requests over the whole run. Units 3 and
  4 are still read in the last 0.5 s of it.
- `register-map`: every frame the PLC sends is a request the register map allows. A frame that
  imitates a device's answer fails.
- `hmi-heartbeat`: the heartbeat goes up by one per HMI write; the mean gap is at most 1.15 s and no
  gap is over 1.5 s.
- `scada-mirror`: every mirrored value the HMI gets was true, within a tolerance (level 20 mm,
  chlorine 0.05 mg/L, turbidity 0.20 NTU, flow 5 %), at some moment of the allowed age before the
  write: 0.31 s for level, chlorine and turbidity, 0.70 s for flow (one poll period, 30 % slack and
  50 ms for the exchange), and 0.6 s more while a faulty unit holds the bus. Values of a device that
  is silent or reports a scripted invalid value are not compared.
- `frame-gap`: the PLC causes no SPLIT frame.
- `poll-period`: units 3 and 4 are read every 200 ms (median within 10 %, p95 at most 60 ms late),
  not counting F2, F10 and the 0.4 s after a corrupted (F1) or busy (F3) answer.
- `response-timeout`: during F2 the retries are 50..200 ms apart and the probes at most 1.2 s.
- `corrupt-frame-rejected`: 65000 never reaches a register or the mirror; unit 1 is asked again
  within 300 ms (F1).
- `offline-detected`: bit 0 is set within 1 s of 9.0 s, cleared within 1.5 s of 12.0 s, and not set
  before or later.
- `busy-retry`: each busy write is repeated 50 ms later or more, the setpoint is in within 1.0 s and
  bit 6 is not set (F3).
- `noise-resync`: the next valid request comes within 500 ms after the noise and polling goes on
  (F5).
- `bus-utilization`: the bus is busy for less than 50 % of the run.

## Where to start

1. Run `firmware/tests/run.sh`: the frame tests pass, the control smoke test fails and names the
   four functions. The untouched starter passes 18 of the
   30 checks of a twin run: `native-tests`, `build`, all other "given" checks and `pump-cycling`.
2. Write `control_level`, then `interlock_turbidity` and `alarms_update`, then `control_chlorine`.
   Run the host tests after each.
3. Run the twin when the frame tests and the smoke test pass. If a check fails, read its detail and
   the times in it, find the fault in the table above, and look at the logs before you change
   anything. The `hint` command prints the hints one by one.
