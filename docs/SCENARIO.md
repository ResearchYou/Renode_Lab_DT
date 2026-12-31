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

`plant_model.c` is deterministic (`double`, no contraction), stepped every 10 ms of virtual
time. Every trusted node runs a full copy. Its only inputs are the master's write requests
that the node overhears on the bus (RS-485 is multi-drop: every node receives every frame),
plus the fixed disturbance schedule. A copy applies a write only when it also overhears the
addressed unit's normal response (`mb_sniff_confirms`: the echo for 0x05/0x06, the 8-byte
response for 0x10), so a write refused with an exception (F3 busy, a range error) changes no
copy; broadcast writes apply at once. Because every node sees the same frames, every copy
computes the same plant. Each node reports only its own quantities in its registers and
logs.

- Tank: area 6 m^2 (1 mm = 6 L). Level 0..2500 mm, starts at 1440..1560 mm by the seed (1500 with `AQL_PHASE_MS` set).
  `inflow = RUN ? flow(SPEED) : 0`, VFD ramp: flow moves toward `SPEED * 8 L/min per %`
  (800 L/min at 100%) with a 0.5 s first-order ramp.
  `outflow = OUTLET_VALVE ? demand(t) : 0`; demand profile (L/min plant time): 300 for
  t < 8 s, 550 for 8..16 s (morning peak), 280 for 16..28 s and 150 after 28 s (evening
  draw-off falls, so the post-storm reopen does not drain the clearwell too fast for the PI).
  Overflow at 2400 mm (event `OVERFLOW`, level clamps), dry intake at 300 mm (event
  `DRY_RUN`, pump flow forced to 0 while level < 300).
- Chlorine: residual C (mg/L) in the clearwell mixes over a fixed effective volume
  V = 7,750 L. `dC/dt = 30 * ((2 * dose_ml_h - C * outflow) / V - (0.012 + demand(t)) * C)`
  with the 30x rate factor; `demand(t)` steps by 0.058 at t = 17 s. Starts at 0.70 mg/L.
  A PI at the fixed control constants reaches and holds 0.80 mg/L (settled 21.0..24.5 s, true
  and reported), within +-0.01 mg/L; the old plant (level-dependent volume, k=0.02, 0.05 step,
  1.5 s delay) settled near 0.61 mg/L. The analyzer reports C with a 0.2 s transport delay
  (20 samples); section 5 says when it reports something else.
- Turbidity: 0.8 NTU baseline; the storm passes 4.00 NTU at 16.9..18.6 s by the seed (18.1 s with
  `AQL_PHASE_MS` set). It rests at exactly 4.00 before it and at exactly 2.00 after it, so that `>=` for `>`
  shows. pH 7.20 +- 0.05 from a fixed LCG.
- Motor temperature rises while running at > 90% speed; `FAULT_CODE = 3` (overtemp) if the
  pump runs at > 90% for more than 10 s continuously (a trap for naive "full speed" control).

With a correct controller the level stays in 960..1880 mm and the pump starts 3 or 4 times. The storm
closes the outlet and the level climbs about 93 mm/s, so the pump must stop at 1800 mm.

## 5. Fault plan (trusted nodes, fixed virtual times)

The statement lists F1 to F16 with times and the reaction it asks for ([problem.md](../ide/problem/problem.md)).
Bus faults are injected by the nodes ([faults.h](../trusted/field_node/src/faults.h)): F1 and F2 and the
silent half of F10 by the unit that answers, F3 by unit 2, F5 by unit 5. All others are values of the plant
([plant_model.h](../trusted/common/plant_model.h)). The same windows are drawn in the report
(`FAULT_WINDOWS` in [lab_results.py](../trusted/tools/lab_results.py)). F11, F12, F14 and F15 hold the values
on both sides of a limit, so an alarm at the limit itself or 0.03 to 0.05 mg/L beside it shows. Their
windows leave the moments free at which the true level makes the pump switch. The seed draws the start of the storm (F4)
and the first two valid readings from 26.5 s on (F16, 4.00 mg/L twice with `AQL_PHASE_MS` set). The analyzer keeps
each until it was read once, so not asking does not avoid them. There the PI starts again from 190 mL/h, so the
first new dose is a number that only the reading gives, and the next one depends on both readings. How often a
recorded dose passes is in [INSTRUCTOR.md](INSTRUCTOR.md#trees-that-lack-a-required-behaviour).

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

A native sample suite (`firmware/tests/run.sh`, host gcc, not graded) runs `test_modbus.c` (CRC vectors
and frame building/parsing) and `test_control.c` (sample cases for the four control
functions: level thresholds, one PI step with numbers, the interlock latch and 2 s reopen,
each alarm bit). It is the fast loop before a twin run.

Variants: `LAB_LEVEL=core` (course lab: the same four control functions, with faults F1, F3,
F5 off, so their checks `corrupt-frame-rejected`, `busy-retry` and `noise-resync` are absent
from the core level's results) and `LAB_LEVEL=full` (hackathon, everything).

## Levels

- **Level 1, control (`LEVEL=1`, the default).** The bus master is given; the participant writes the
  four control functions. The starter passes 18 of the 30 checks.
- **Level 2, bus master (`docker build --build-arg LEVEL=2`).** The control functions are given; the
  participant writes `transact.c` (exchange, retries, time-outs) and `sched.c` (poll table, probes,
  offline tracking, alarm write). [levels/2](../levels/2) replaces those files of the starter and the
  statement. The starter passes 19 of the 30 checks, on some draws 20 or 21.

Sizes and what each starter fails: [INSTRUCTOR.md](INSTRUCTOR.md).

## 8. Checks

30 checks, total weight 47. Each rule stands in the statement
([level 1](../ide/problem/problem.md), [level 2](../levels/2/problem/problem.md)); group and weight are in
`CHECKS` of [lab_results.py](../trusted/tools/lab_results.py) and in [scenario.yaml](../scenario.yaml);
evidence, limits and margins are in [INSTRUCTOR.md](INSTRUCTOR.md).

## 9. Trust and anti-cheat

- Evidence of a run comes only from the logs of n1 to n5. The PLC's console is shown, not graded.
- The PLC can put any frame on the bus. A frame counts as a device's answer only if that device
  logged that it sent it; any other is the PLC's and fails `register-map`.
- A run counts only if it finished: Renode reached its end marker and n1 to n5 logged STATE until 30 s
  (`run-completes`, labkit.completion). A platform that failed makes the run void; a firmware that
  stopped a node, made one lose bytes, jumped out of its memory or never sleeps fails; one that used up the
  processor budget although it sleeps, or after half of the run, is void ([INSTRUCTOR.md](INSTRUCTOR.md)).
- The participant's build and host suite run in the kit's sandbox as another user, before the draw
  ([build_plc.py](../trusted/tools/build_plc.py)). The harness is closed to that user, and the
  image holds no mutant and no reference.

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
