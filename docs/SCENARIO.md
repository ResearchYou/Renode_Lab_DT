# AquaLine: Modbus RTU water treatment plant (design spec)

Branch: `stm32f4-multi/modbus-water-plant`. Image tag: `stm32f4-multi-modbus-water-plant`.
Status: spec. Bus timing confirmed by the Renode UART-hub spike (renode-factory
`factory/spikes/uart-bus/FINDINGS.md`, 2026-12-14).

## 1. Story

Valea Rece, a mountain town of 4,000 people, gets its drinking water from a small treatment
plant: an intake pump lifts river water, chlorine is dosed, and treated water is stored in a
clearwell tank that feeds the town. The plant's 20-year-old PLC died during a storm. The spare
is an STM32F4 board. The field devices are fine and still talk Modbus RTU over the plant's
RS-485 bus (19200 baud, 8E1). The participant writes the new PLC firmware. Tonight a storm is
coming: river turbidity will spike and the chlorine analyzer is known to drop off the bus.

Plant time runs 60x faster than virtual time: 1 virtual second is 1 plant minute. The run
lasts 30 virtual seconds (half an hour of plant time).

## 2. Topology

Six Renode machines (`stm32f4_discovery-kit.repl`), Zephyr 4.4.1, board `stm32f4_disco`.
USART3 of every machine joins one UART hub `rs485`. USART2 of every machine goes to its own
log file. The participant only controls `n0`.

| Machine | Unit id | Role | Firmware |
|---|---|---|---|
| n0 | (master) | PLC | participant |
| n1 | 1 | Intake pump variable-frequency drive (VFD) | trusted |
| n2 | 2 | Chlorine dosing pump | trusted |
| n3 | 3 | Clearwell tank (level, outlet valve) | trusted |
| n4 | 4 | Water quality analyzer (chlorine, pH, turbidity) | trusted |
| n5 | 5 | HMI / alarm annunciator / SCADA mirror | trusted |

All trusted machines run the same ELF (`field_node.elf`); the role word at flash
`0x080FC000` (written by the `.resc` after `LoadELF`) selects unit id, role and fault plan.

## 3. Register map (the participant's "datasheet", copied into `include/registers.h`)

Addresses are 0-based PDU addresses. Values are unsigned 16-bit unless noted.

**Unit 1, intake pump VFD**
- Coil 0x0000 `RUN` (1 = run).
- Holding 0x0000 `SPEED_PCT` 0..100 (values above 100 -> exception 0x03).
- Input 0x0000 `FLOW_LPM_X10` (actual flow, L/min x10, ramps 0.5 virtual s after a change).
- Input 0x0001 `MOTOR_TEMP_X10` (degC x10). Input 0x0002 `FAULT_CODE` (0 = ok).

**Unit 2, chlorine dosing pump**
- Coil 0x0000 `ENABLE`.
- Holding 0x0000 `DOSE_ML_H` 0..400 (mL/h of 120 g/L sodium hypochlorite).
- Input 0x0000 `ACTUAL_DOSE_ML_H`. Input 0x0001 `TANK_PCT` (reagent left, %).

**Unit 3, clearwell tank**
- Coil 0x0000 `OUTLET_VALVE` (1 = open to the town; starts open).
- Input 0x0000 `LEVEL_MM` (0..2500). Input 0x0001 `TEMP_C_X10`.

**Unit 4, water quality analyzer**
- Input 0x0000 `CL_MG_L_X100`. Input 0x0001 `PH_X100`. Input 0x0002 `TURB_NTU_X100`.
- Input 0x0003 `STATUS` (bit 0 = measurement valid; bit 1 = warming up).

**Unit 5, HMI**
- Holding 0x0000 `ALARM_BITS` (bit 0 analyzer offline, bit 1 turbidity high, bit 2 level
  high, bit 3 level low, bit 4 chlorine out of band, bit 5 pump fault, bit 6 bus error).
- Holding 0x0001 `PLANT_STATE` (0 starting, 1 normal, 2 storm interlock, 3 degraded).
- Holding 0x0002 `HEARTBEAT` (PLC increments once per virtual second).
- Holding 0x0003..0x0006 SCADA mirror: `LEVEL_MM`, `CL_MG_L_X100`, `TURB_NTU_X100`,
  `FLOW_LPM_X10` (what the PLC believes; written with one FC 0x10 per second).

Supported function codes: 0x01, 0x03, 0x04, 0x05, 0x06, 0x10. Exceptions: 0x01 illegal
function, 0x02 illegal data address, 0x03 illegal data value, 0x04 server device failure,
0x06 server busy.

## 4. Plant model (trusted, replicated)

`plant_model.c` is deterministic integer/fixed-point code, stepped every 10 ms of virtual
time. Every trusted node runs a full copy. Its only inputs are the master's write requests
that the node overhears on the bus (RS-485 is multi-drop: every node receives every frame),
plus the fixed disturbance schedule. A copy applies a write only when it also overhears the
addressed unit's normal response (`mb_sniff_confirms`: the echo for 0x05/0x06, the 8-byte
response for 0x10), so a write refused with an exception (F3 busy, a range error) changes no
copy; broadcast writes apply at once. Because every node sees the same frames, every copy
computes the same plant. Each node reports only its own quantities in its registers and
logs.

- Tank: area 6 m^2 (1 mm = 6 L). Level 0..2500 mm, starts at 1500 mm.
  `inflow = RUN ? flow(SPEED) : 0`, VFD ramp: flow moves toward `SPEED * 8 L/min per %`
  (800 L/min at 100%) with a 0.5 s first-order ramp.
  `outflow = OUTLET_VALVE ? demand(t) : 0`; demand profile (L/min plant time): 300 for
  t < 8 s, 550 for 8..16 s (morning peak), 280 for 16..28 s and 150 after 28 s (evening
  draw-off falls, so the post-storm reopen does not drain the clearwell too fast for the PI).
  Overflow at 2400 mm (event `OVERFLOW`, level clamps), dry intake at 300 mm (event
  `DRY_RUN`, pump flow forced to 0 while level < 300).
- Chlorine: residual C (mg/L) in the clearwell mixes over a fixed effective volume
  V = 7,750 L. `dC/dt = 30 * ((2 * dose_ml_h - C * outflow) / V - (0.012 + demand(t)) * C)`
  with the 30x rate factor; `demand(t)` steps by 0.060258 at t = 17 s. Starts at 0.70 mg/L.
  A PI at the fixed control constants reaches and holds 0.80 mg/L (settled 20.5..24.5 s, true
  and reported), within +-0.03 mg/L; the old plant (level-dependent volume, k=0.02, 0.05 step,
  1.5 s delay) settled near 0.61 mg/L. The analyzer reports C with a 0.2 s transport delay
  (20 samples) and has scripted report faults: over-report 4.42/4.99 mg/L at 1.5..7.0 s and
  under-report 0.20 mg/L at 17..20 s; STATUS is invalid at 25.5..26.5 s (second analyzer
  outage) and LEVEL_MM reads 0 at 16..17 s.
- Turbidity: 0.8 NTU baseline; storm from t = 18.0 s to 23.0 s at 6.5 NTU (rises over 0.3 s,
  falls over 1.0 s). pH 7.20 +- 0.05 from a fixed LCG.
- Motor temperature rises while running at > 90% speed; `FAULT_CODE = 3` (overtemp) if the
  pump runs at > 90% for more than 10 s continuously (a trap for naive "full speed" control).

Expected dynamics with a correct controller: the level falls from 1500 mm at 50 mm/s
until the pump starts near 1200 mm (about t = 6 s); the morning peak (8..16 s) nearly
cancels the 70% pump; the storm closes the outlet valve and the level climbs about 90 mm/s,
so the pump must stop at 1800 mm, or a 70% pump takes the tank to 2200 mm (the safety
limit) around t = 22.3 s and to overflow at about 24.5 s. A pump left at 100% overheats after 10 s.

## 5. Fault plan (trusted nodes, fixed virtual times)

The problem statement lists the kinds of faults, not the times.

| Id | Time | Node | Fault | Expected PLC behaviour |
|---|---|---|---|---|
| F1 | first response after 5.0 s | n1 | One reply has a corrupted CRC and an absurd flow (65000) | Discard, retry within 300 ms, never mirror 65000 to the HMI |
| F2 | 9.0..12.0 s | n4 | Analyzer silent (no replies) | 2 retries with 50..200 ms timeout, mark offline (alarm bit 0 within 1 s), fail-safe dose 180 mL/h, keep probing at >= 1 Hz, clear alarm within 1.5 s after recovery |
| F3 | first 2 writes after 14.0 s | n2 | Exception 0x06 server busy | Retry after >= 50 ms, do not mark offline, final setpoint applied |
| F4 | 18.0..23.0 s | plant | Turbidity storm | Close outlet valve within 500 ms of the analyzer value exceeding 4.00 NTU, alarm bit 1, state 2; reopen only after < 2.00 NTU for 2 s |
| F5 | first idle bus moment after 25.0 s | n5 | 7 bytes of garbage (EMI burst) | Resynchronise on silence, keep polling, next valid request within 500 ms |
| F6 | 13.0..15.5 and 27.0..30.0 s | plant unit 1 reply | `FAULT_CODE` 3 (overtemp), first window while the pump runs | Stop the pump and set alarm bit 5 (two sources ORed) while the fault is reported; pump stays off until level < 1200 mm after the fault clears |
| F6b | 25.0..26.0 s replies silent, 25.5..26.5 s STATUS invalid | n4 | second analyzer outage while the storm latch holds | Hold the valve latch and restart the 2 s reopen timer |
| F7 | 1.5..7.0 s | plant unit 4 reply | analyzer over-reports chlorine (4.42, then 4.99 mg/L) | PI clamps dose at 0 mL/h inside 0..400, anti-windup holds the integrator, dose recovers >= 30 mL/h after 7.0 s |
| F8 | 16.0..17.0 s | plant unit 3 reply | invalid `LEVEL_MM` input (0) while the pump runs | Hold the previous pump state (RUN on at 70 %) |
| F9 | 17.0..20.0 s | plant unit 4 reply | analyzer under-reports chlorine (0.20 mg/L) | PI raises dose >= 20 mL/h above its value before 17 s within 10 s |

## 6. Bus timing rules (enforced by every trusted node)

Character time at 19200 baud 8E1 = 11 bits = 573 us. Each trusted node timestamps every
received byte in its RX interrupt with its own virtual clock. Measured in the spike (quantum
100 us, `SetGlobalSerialExecution true`): delivery latency 4 us median (-27..43 us), gaps the
sender creates arrive within 15 us (500 -> 514 us, 2000 -> 2014 us), runs are byte-identical.
Renode does **not** emulate the baud rate: back-to-back bytes arrive at the same instant, so
gaps inside a frame only appear when the sender's firmware stalls, and bus utilisation is
computed from byte counts (11 bits each), never from airtime. Simultaneous senders
interleave byte by byte (a CRC failure for every receiver).
- A gap > 1.5 characters (860 us) inside what the bus sees as one frame breaks it: the bytes
  up to the next 3.5 characters of silence form one broken frame, which the addressed node
  discards and logs as `GAP_SPLIT`; the HMI's monitor logs the frame as `st=SPLIT`.
- A request started less than 3.5 characters (2005 us) after the previous frame on the bus
  (any sender) leaves a gap under T3.5, so it merges with the frame before it and both are
  lost (two broken frames on the wire). A sender waits 3.5 characters of silence before
  every request.
- Nodes reply 5..20 ms after a valid request (fixed per unit), never to broadcasts (unit 0)
  except writes, which they apply silently.

## 7. What the participant builds (starter TODOs)

Provided and complete at the current control level: `bus_uart.c` (interrupt RX ring buffer
with per-byte timestamps, `bus_send`, `bus_read_frame` that returns a frame after
3.5-character silence or a timeout), `modbus.c` (CRC-16/MODBUS, request builder, response
parser), `transact.c` (retry policy, per-unit timeouts and statistics, online/offline
tracking), `sched.c` (poll table: units 3 and 4 every 200 ms, unit 1 every 500 ms, unit 2
every 1 s, the HMI block write every 1 s and within 200 ms of an alarm change, offline
probing), `actions.c` (register map view, HMI mirror, actuator writes) and `main.c` (boot,
console, main loop calling the scheduler every 10 ms) and `registers.h`.

The four open TODOs (one function each, named in the problem statement, all in
`firmware/src/control.c`):
1. `control_level`: hysteresis (pump on below 1200 mm at 70 %, off above 1800 mm, keep the
   state in between) and the overtemp stop.
2. `control_chlorine`: PI on the dose setpoint toward 0.80 mg/L from the 190 mL/h base dose,
   clamped 0..400 mL/h, anti-windup; fail-safe 180 mL/h when the analyzer is offline or its
   reading is not valid.
3. `interlock_turbidity` (and `interlock_storm`): latch above 4.00 NTU, reopen only after
   2 s below 2.00 NTU.
4. `alarms_update`: alarm bits 1..5, the plant state, the scheduler's offline bits kept, and
   `sched_alarm_changed()` on a change.

A native sample gate (`firmware/tests/run.sh`, host gcc) runs `test_modbus.c` (CRC vectors
and frame building/parsing) and `test_control.c` (sample cases for the four control
functions: level thresholds, one PI step with numbers, the interlock latch and 2 s reopen,
each alarm bit). It is the fast loop before a twin run.

Variants: `LAB_LEVEL=core` (course lab: the same four control functions, with faults F1, F3,
F5 off, so their checks `corrupt-frame-rejected`, `busy-retry` and `noise-resync` are absent
from the core level's results) and `LAB_LEVEL=full` (hackathon, everything).

## Levels

- **Control level (built, this image).** The Modbus RTU master, poll scheduler, fault
  handling and HMI mirror are given and complete in the starter; the participant writes the
  four control functions in `firmware/src/control.c` and reads the bus evidence
  (`output/logs/n0.log`, the trusted node logs in the report) and the timing/check report
  to debug them. The starter passes the bus-level checks and 18 of the 27 full-level checks.
- **Bus level (planned, not built).** A separate level where the Modbus framing
  (`mb_crc16`, `mb_build_request`, `mb_parse_response` in `modbus.c`) and the scheduler
  (`sched.c`, including retries, T3.5 timing and offline tracking) are stubbed for the
  participant to implement, with the control functions given. It is planned work; this tree
  builds only the control level.

## 8. Checks (labkit ids, group, weight)

| Id | Group | W | Pass condition (from trusted logs only) |
|---|---|---|---|
| `native-tests` | build | 1 | host tests pass |
| `build` | build | 1 | PLC ELF builds |
| `crc-valid` | functional | 2 | no PLC request with a bad CRC |
| `poll-coverage` | functional | 1 | every unit polled at >= 90% of its scheduled rate (outside F2) |
| `register-map` | functional | 1 | no illegal function/address/value exceptions caused by the PLC |
| `hmi-heartbeat` | functional | 1 | heartbeat advances by one on every HMI write, mean gap <= 1.15 s and no gap > 1.5 s (alarm writes add beats) |
| `scada-mirror` | functional | 2 | a mirror value at time t equals within tolerance (level +-20 mm, Cl +-0.05, turbidity +-0.20, flow +-5%) some plant value in the window [t - allowed age, t], in 100% of 1 s samples; the allowed age is one poll period of the source unit plus 30% timing slack and 50 ms exchange/HMI write: 0.31 s for level, Cl and turbidity (units 3/4 polled every 200 ms) and 0.70 s for flow (unit 1 polled every 500 ms) (level not compared in the invalid-level window; Cl not compared in analyzer silence/invalid windows and 0.5 s after) |
| `frame-gap` | timing | 2 | zero broken frames (`st=SPLIT` in the HMI's monitor log) that the PLC caused |
| `poll-period` | timing | 1 | units 3/4: median interval 200 ms +- 10%, p95 <= 260 ms (outside F2) |
| `response-timeout` | timing | 1 | during F2, retries spaced 50..200 ms |
| `corrupt-frame-rejected` | robustness | 2 | F1 value never mirrored; unit 1 re-polled within 300 ms |
| `offline-detected` | robustness | 2 | alarm bit 0 set within 1 s of F2 start, cleared within 1.5 s after F2 end |
| `busy-retry` | robustness | 1 | F3: retry >= 50 ms later, setpoint applied, no offline alarm for unit 2 |
| `noise-resync` | robustness | 1 | F5: next valid request within 500 ms, polling continues |
| `level-band` | safety | 2 | 800 <= level <= 2200 mm after 2 s; no OVERFLOW or DRY_RUN |
| `chlorine-band` | safety | 2 | true clearwell residual `clt`: 0.50..1.00 mg/L for >= 85% of t >= 8 s; never > 1.50; never < 0.20 for > 2 s; settled 20.5..24.5 s every sample within +-0.03 of 0.80 and mean within 0.04 of 0.80 |
| `turbidity-interlock` | safety | 3 | valve closed within 500 ms; reopened only after < 2.00 NTU for 2 s; alarm bit 1 set |
| `failsafe-dose` | safety | 1 | during F2 the dose is 180 mL/h within 1 s |
| `alarm-word` | safety | 2 | alarm bits 2-5 set while the condition holds and clear within 1 s (bit 4 not graded while analyzer silent/invalid); state 2 storm, 3 degraded, 1 normal |
| `bus-utilization` | efficiency | 1 | < 50% of bus time |
| `pump-cycling` | efficiency | 1 | <= 6 pump starts and no overtemp fault |
| `dose-clamp` | safety | 2 | dose writes in 0..400 mL/h and reach the 0 mL/h clamp under the analyzer over-report |
| `dose-antiwindup` | safety | 2 | dose recovers >= 30 mL/h within 0.7 s after the over-report ends (integrator held, not wound to 0) |
| `pump-overtemp` | safety | 2 | pump RUN off and 0 % while VFD `FAULT_CODE` 3 is reported in the running window |
| `level-invalid-hold` | safety | 2 | pump held on at 70 % while `LEVEL_MM` input is invalid |
| `interlock-invalid` | safety | 2 | valve stays closed through the invalid analyzer reading (latch holds, quiet timer restarts) |

The report shows series for level, chlorine (true and analyzer), turbidity, flow, dose,
valve and pump state, with bands for the safe ranges, and a timeline of faults, alarms,
exceptions and retries.

## 9. Trust and anti-cheat

- Graded evidence comes only from the trusted nodes' own UART logs (n1..n5). The PLC
  console is shown in the report but never graded.
- The harness, trusted ELF, plant model and `.resc` live in `/workspace/harness`; the
  participant's `renode/` folder is documentation only.
- The PLC cannot write to another machine's log or memory. Frames it forges on the bus are
  just more master traffic, which the replicated model treats as commands (that is the
  physics of a real bus too).

## 10. Implementation tasks (DeepSeek)

1. `04-aqualine-plant`: `plant_model.c/.h` + `mb_slave.c/.h` (slave stack and timing rules)
   as host-testable C with unit tests (native gcc in the base image).
2. `05-aqualine-field-node`: Zephyr `field_node` app (roles, sniffing, faults, logs),
   `gen_resc.py`, a test-only scripted master firmware, smoke runs with logs.
3. `06-aqualine-reference`: reference PLC firmware passing everything; then the starter.
4. `07-aqualine-harness`: validator with labkit, entrypoint, Dockerfile, problem.md, hints,
   renode README, instructor notes.
5. `08-aqualine-matrix`: mutation matrix (at least 10 mutations), determinism, measurements.
Then persona sessions (Ioana, Mihai, Elena, Andrei, Radu, Alex, Sofia) and fixes.

## 11. Platform integration facts (from the platform runner, verified 2026-12-14)

- The IDE's Run button creates a Job with the scenario image, `command: ["/bin/bash", "-lc"]`,
  `args: ["exec /workspace/scripts/entrypoint.sh"]`, 4 CPU / 4096 MiB requests = limits,
  `imagePullPolicy: Always`, no extra environment variables, no network.
- Mounts from the user's PVC: `/workspace/firmware` (read-only), `/workspace/renode`
  (read-only), `/workspace/output` (writable). Build in a copy under `/tmp`.
- The variant (`LAB_LEVEL=core|full`) is chosen by the organiser per image tag
  (`stm32f4-multi-modbus-water-plant` = full, `...-core` = course lab) through a build arg,
  never by a participant-editable file.
- Tests must run the image the same way: `./.lab run ... --cmd 'bash -lc "exec /workspace/scripts/entrypoint.sh"'`.
