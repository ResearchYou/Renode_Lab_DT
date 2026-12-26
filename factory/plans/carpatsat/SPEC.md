# CarpatSat: the on-board computer of a student CubeSat (design spec)

Branch: `stm32f4-multi/cubesat-obc` (roadmap row 6). Image tags `...-l1` (course lab) and
`...-l2` (hackathon), one tree, build argument `LAB_LEVEL`. Status: spec.

**Corrections of 25 December 2026, accepted by the orchestrator** (from the review of build step 2,
`~/lab-reports/20261225/C1.md`; the sections below still carry the old text, these lines win; build
status: step 2 done on `carpatsat/scenario` 5c3af09, steps 3 and 4 briefed as `w18-cs03`, `w19-cs04`):

- **Section 4, draws.** Old: half-life 1.5 to 2.5 s with ADCS on. New: 5.0 to 7.0 s; when a rate script ends, the true rate continues from its last value.
- **Section 4, table, first row.** Old: 0, power on. New: 0, power on; the nodes' first log line is at 10 ms (boot).
- **Section 4, mode commands.** Old: no time for the repeat of the refused command. New: 150 ms after it, before the first 55.0.
- **Section 4, cuts.** Old: cut 1 at about 62 s, the same command +1.5 s. New: cut 1 at about 61 s, the same command +2.5 s and the next +3.2 s after the cut. R13 gives the computer 2 s from power, and power returns after 0.3 s.
- **Section 4, bit flip.** Old: copy A or B, order drawn. New: the newer copy at one cut, the older at the other, order drawn.
- **Section 4, command set B.** Old: in NOMINAL. New: it starts while the computer is still in DETUMBLE after rate script 2 (all 1000 draws); no expected answer changes.
- **Section 4, rate script 1 (25 Dec, after cs03).** Old: one spoiled report. New: two. With one, a computer that counts ten reports in total is ahead by 0.9 s only and the 1 Hz housekeeping packet missed it in 21 of 200 native flights; with two, 200 of 200 (worker's twin copy; to be shown on twin and bus node in cs04).
- **Section 4, latch-up (25 Dec, after cs03).** Old: silent on the level. New: the bus injects the payload latch-up at level 2 only. At level 1 nothing answers it (`fault.c` is a given file that does nothing there) and it fired in 16 of 40 flights.
- **Section 3, R5 and R6.** Old: silent on the counter of a command with code 5. New: codes 5 and 6 both use the counter. The bench accepts either, but the last accepted counter in HK depends on it.
- **Section 3, opcodes.** Old: 0 to 2 accepted. New: say what opcode 2 does; today the plan expects code 0 and no effect.
- **Section 3, R14 and R15.** Old: the board needs 2 s and 0.5 s off. New: the board accepts 1.9 s and 0.45 s, the tolerance the checks give.
- **Section 5, void rule.** Old: replay from the seed and the logged switches. New: also from the logged report times and the order of the lines.
- **Section 8, wall time.** Old: level 2, 150 to 175 s. New: 207 s measured with 1 CPU (187 s of processor time), without builds.
- **Section 8, wall time (25 Dec, after cs04): compress the orbit to 150:1.** Measured on `cs04-l2-ref` with the plan loaded as data and one computer build: Renode 236 and 241 s of wall (197 and 198 s of processor) at seeds 1 and 6, with the build 269 and 274 s of the contract's 300 s, on one processor of a full cluster, before validator and host suite. Section 8 said beforehand: above 175 s of Renode wall, compress to 150:1 and rerun `budget.py`. That rule is applied (worker `cs05`); the quantum stays. Goal: level 2 at or below 200 s of Renode wall on one processor of a busy cluster.
- **Section 3, R13, and section 7, the record (25 Dec, after cs04).** Old: silent on how the two copies are written. New: both copies hold the acknowledged state before the ACK leaves; one flipped bit in either copy loses nothing. A computer that writes the copies in turn loses its last accepted counter when the newer copy is hit and then accepts a replayed command: that is the fault R13 is there to find, so the statement has to ask for it in words. Section 6 gets the mutant `copies_in_turn` (L2, killed by `power-cut`).
- **Section 5, `latch-up`, the two transients (25 Dec, after cs04).** Old: silent on how "must not act" is judged. New: a planner may switch the payload off at any moment, so a switch-off during a transient proves nothing unless the planner had no reason. The stimulus puts at least one transient of each kind where the reported charge is 5 points or more above the level at which the best schedule of the draw would switch off, in sun; there a switch-off within 500 ms of the transient fails R14. Elsewhere a transient is not judged. Today a computer that reacts to transients only sometimes passes (cs04, OPEN 3).
- **Compression costs charge margins (25 Dec 23:35, after cs05; the sections below still say 100:1).** The scenario branch plays the orbit at 150:1 since `4e492936`: level 2 takes 82 virtual s and 106 to 162 s of Renode wall (137 to 195 s with one build, was 269 and 274). Every bench-time delay now costs 1.5 times the charge, and three margins are gone: (1) the reference's true charge falls to 49.82 % at seed 660 of 1000 native seeds (R11 floor 50.0; worst of 40 seeds 51.24, was 53.78); (2) 39.5 % is reported for 0.38 s, under R7's 400 ms, so mutant 16 `trip_at_39` passes 8 of 100 seeds; (3) with the worker's patch for this file applied, `test_budget.py` fails: the first eclipse's bottom is 34.99 %, under the 35 % that R7's reason rests on. A reference that fails one draw in 1000 is not a reference. Decision: keep 150:1 and restore the margins with ONE model parameter, the battery's capacity (13.8 Wh gives every load the charge rate per bench second it had at 100:1), found with `budget.py` and predictions first (worker `cs06`). The patch `~/lab-reports/20261225/cs05-proposals/hub-150-to-1.patch` is held until then; it applies to a9475012.
- **Section 5, `latch-up`, reading of "the best schedule" (25 Dec, after cs05).** The level below which a transient is not judged is that of the predictive schedule without reserve, not of the draw's best schedule (often a fixed threshold of 64 to 70 %, which left 22 and 31 of 40 seeds without a judged transient). With this reading every one of 1000 seeds has a judged transient of each kind. Open: an allowed planner with a threshold of its own (`gate`) must pass R14 too; `cs06` flies it.

**The orbit at 110:1 (26 Dec, `cs07`; replaces the decisions on 150:1 above).** The ratio was chosen by
native flights of 100, 110, 120, 125, 130, 140 and 150 (`docs/cs07-ratio-table.md` of the scenario
branch): 110 is the largest at which the reference passes 1000 of 1000 seeds at both levels with R11 at
least 51.5 % and R12 at least 60 %, `trip_at_39` and the wrong planners fail on every seed and the first
eclipse stays above 35 %. From 120 up the first eclipse goes below 35 % (34.75 % at seed 64). No
reserve, limit or load changed. The latch-up now comes in sun 2 or later (section 4), and "the level at
which the best schedule would switch off" (section 5) is the level of the predictive schedule without
reserve; with it `budget.py`'s gate(4) passes R1 to R15 on 200 of 200 native seeds. Sections 1, 3
(R7, R11, R12), 4, 6 and 8 below carry the numbers of 110:1.

The central design decision: **every decision of the participant's computer has an effect at a
trusted node**: a load switched at the power board, a packet received by the ground, a battery
that ends the eclipse above or below its floor. Nothing is graded from what the computer
says about itself unless it is compared with what the trusted nodes know.

Numbers come from `budget.py` (offline power model, this directory; it leaves out the seconds in DETUMBLE,
the ADCS switch-off and the power cuts, which only save energy or cost payload time: task 2 adds them)
and from the probe `s1-probe-4` (`probe/`). "Not checked" marks a citation nobody has compared with its text yet.

## 1. Story, goals, what the student writes

CarpatSat-1 is a (fictional) 2U satellite built by students in Bucharest. It leaves the deployer
in the Earth's shadow, tumbling, with a battery less than half full. Its on-board computer (OBC)
has to keep it alive on its own until the ground station at Magurele can help: shed loads when
the battery is low, stop the tumble, report its state in standard packets, obey only the real
ground station, and take pictures with the energy that is left. Tonight is the last bench
test before the flight model is closed. The OBC firmware is the student's.

The bench plays the orbit 110 times faster than real: one second on the bench is 110 s of orbit, so a
95-minute orbit takes 51.8 s (36.8 s of sun, 15.0 s of eclipse). Only the battery, the sun and the eclipse are compressed; packets,
timeouts and commands run in real time. The statement says this on its first page.

Learning goals:
1. pack and parse CCSDS space packets: bit fields, big-endian, the 14-bit sequence count that
   wraps, the "length minus one" field;
2. authenticate commands: a MAC over the right bytes, a counter window against replay, checks in
   the right order, a counter that a forged command cannot move;
3. write a mode state machine with hysteresis and debounce from a written rule set;
4. plan energy: turn watts, hours and a gauge error into a decision to run a payload (level 2);
5. keep state over a power cut with two protected copies, written before the promise (level 2);
6. detect and clear faults of other units without reacting to normal transients (level 2).

New against the existing ten: energy planning, space packets, autonomous mode logic. Command
authentication is near YubiKey's (there: HMAC challenge-response on one device; here: counter
window, check order, persistence); the MAC function itself is given.

## 2. Topology and models

Three Renode machines (STM32F4, Zephyr 4.4.1, `stm32f4_disco`), one CAN hub at 500 kbit/s nominal,
quantum 100 us, serial execution on, fixed 2 kHz tick.

| Machine | Role | Firmware | Evidence |
|---|---|---|---|
| `obc` | on-board computer | participant `obc.elf` | USART2 is a debug log, never graded |
| `bus` | power board (EPS), battery and orbit physics, attitude unit (ADCS), payload: three logical units with their own ids | trusted | `bus.log` on its USART2: true state of charge, true load switches and currents, sun, every report sent, every OBC frame received |
| `radio` | radio and ground station | trusted | `radio.log`: every command sent with its expected answer, every telemetry packet received, raw bytes |

| Model | Needed for | State |
|---|---|---|
| `CAN.LabSTMCAN` (C#, five fixes over the stock `CAN.STMCAN`) | the bus | CONFIRMED: `factory/spikes/can-probe/model/LabSTMCAN.cs` (`cz-can-model7`, `cz-can2-fmi3`), five machines in VanGate |
| `CreateCANHub`, `sysbus WriteDoubleWord 0x40006400 0x10000` after every `LoadELF` | the bus | CONFIRMED: same README; **also needed inside the `reset` macro**: RISK A |
| `fsmcBank1: Memory.MappedMemory @ sysbus 0x60000000` (stock platform file) as the 8 KiB MRAM | persistence | CONFIRMED by `s1-probe-4`: the counter there went 1, 2, 3 over two `machine Reset` while `.bss` and `.noinit` started from zero |
| `machine Reset` with `macro reset "sysbus LoadELF ..."` | power cut | **NOT ENOUGH** (corrected 25 Dec, K1b): `machine Reset` keeps the RAM on Renode 1.16.1. `s1-probe-4` saw `.bss` and `.noinit` at zero only because `LoadELF` zero-fills the ELF's own segments; RAM above `_end` survives (inferred, run wanted). The cut must be `labkit.resc.Resc.power_cut` with a RAM fill, as SkyPatch does (`gen_resc_run.py:600`). Mutant 30 `counter_in_ram` must keep its counter where the fill reaches |
| `sysbus.usart2 AddLineHook` calling Python that resets another machine | cut anchored to an acknowledgement | CONFIRMED in SkyPatch (`trusted/tools/gen_resc_run.py:636`); with CAN: RISK A |
| `Timers.STM32_IndependentWatchdog` | not used by the design | exists and resets the machine, MRAM kept (`s1-probe-4`); a student may use it |

## 3. Interface and requirements

CAN ids (the DBC of the statement; little-endian signals, DLC 8, no CRC because the bus is
inside the satellite; no check depends on arbitration, which the model does not have):

| Id | From | Period | Content |
|---|---|---|---|
| 0x100 EPS_STATUS | bus | 100 ms | state of charge in 0.5 % (u8), sun (bit), true switch states (3 bits), payload power in 0.1 W (u8), array power 0.1 W (u8) |
| 0x101 ORBIT | bus | 500 ms | seconds (bench) to the next eclipse entry and exit, 0.1 s (u16, u16) |
| 0x110 ADCS_RATE | bus | 100 ms | body rate in 0.01 deg/s (u16), counter |
| 0x200 OBC_SWITCH | obc | on change and every 500 ms | ADCS, HEATER, PAYLOAD (3 bits); the board keeps the last value |
| 0x300/0x301 | radio -> obc | event | telecommand segments; `link_rx()` in the given code reassembles them |
| 0x310/0x311 | obc -> radio | event | telemetry segments; `link_tx()` in the given code sends them |

Telecommand: 6-byte CCSDS primary header (type 1, APID 0x2A), `counter` u32, `opcode` u8, `arg`
u8, `mac` 8 bytes = first half of HMAC-SHA-256(key, header..arg). Telemetry: primary header
(type 0, APID 0x2A), service byte, then either ACK {counter u32, code u8} or HK {mode u8, SoC u8,
rate u16, switches u8, sun u8, last accepted counter u32}. Key, last accepted counter and last
sequence count are in the MRAM configuration page, written by the bench before the first boot.

Modes: SAFE 0, DETUMBLE 1 (state at first boot), NOMINAL 2.

| Mode | ADCS | HEATER | PAYLOAD |
|---|---|---|---|
| SAFE | off | on in eclipse | off |
| DETUMBLE | on | on in eclipse | off |
| NOMINAL | on | on in eclipse | by the planner, only in sun |

**Failure rates.** "0 by construction": the rule is on integers the OBC receives, or the time
chain is bounded: report period 100 ms + a loop of at most 100 ms + 5 frames and one quantum
(below 2 ms) + tick rounding 0.5 ms. "0 of 2000": `budget.py --runs 2000`, 95 % upper bound 0.15 % per run.

| # | Requirement | Number | Source of the number | Correct solution at that number |
|---|---|---|---|---|
| R1 | HK packet period | 1 s +- 0.1 s | telemetry plan: 24 bytes/s is 2 % of a 9600 bit/s downlink; +-10 % is the ground's gap detector | 0 by construction: jitter below 3 ms with a sleep, below 100 ms with a 100 ms polling loop |
| R2 | Packet header: version 0, type, APID, sequence flags 3, count +1 modulo 16384 over all packets, length field = data bytes - 1 | exact | CCSDS 133.0-B (from memory, not checked against the text); the statement restates it | 0 by construction |
| R3 | HK content equals a value the unit sent within the last 300 ms; a silent unit's repeated last value is not aged past the report chain | 300 ms | three report periods | 0 by construction: age at most 202 ms while units report; a value that differs from the newest report is aged from the first differing report |
| R4 | ACK for every telecommand | within 250 ms | the ground's repeat timer is 500 ms; half of it | 0 by construction: 102 ms |
| R5 | Accept only if length, APID, MAC, counter and opcode are right, checked in this order; code 1..5 names the first that is wrong, code 6 = refused in this state, 0 = done | exact | the order protects the counter: nothing may depend on unauthenticated data | 0 by construction; a forged MAC passes with 2^-64 per try |
| R6 | Counter window: last + 1 to last + 64 | 64 | loss: with one command in ten lost, 64 lost in a row has probability 1e-64; a window at all, so that a stolen far-future command does not lock the ground out. Principle of CCSDS 355.0-B (not checked) | 0 by construction |
| R7 | Any mode -> SAFE when reported SoC is below 40.0 % | act within 400 ms | worst eclipse in SAFE: (0.9 + 0.7) W x 1.04 x 0.4583 h / 7.6 Wh = 10.0 %; + 20 % cell cut-off + 1 % gauge = 31.0 %; 40 % leaves 9.0 points. 400 ms is twice the 202 ms chain and shorter than the 0.52 s for which 39.5 is reported at the fastest drain | 0 by construction: 202 ms. `budget.py` at 110:1: battery bottom 31.0 % or more in 2000 draws |
| R8 | SAFE -> DETUMBLE only by command, refused with code 6 below 55.0 % reported | exact | one eclipse in SAFE costs 10.0 points, so 55.0 leaves 5.0 points before the 40.0 % trip; leaving earlier could trip again in the next eclipse | 0 by construction |
| R9 | DETUMBLE -> NOMINAL after 10 consecutive rate reports below 2.00 deg/s; NOMINAL -> DETUMBLE after 3 consecutive above 5.00 | exact; act within 500 ms | 10 reports = 1 s; one report spoiled by a flexing antenna must not count. The camera smears above 2 deg/s: 1 ms exposure x 2 deg/s = 0.002 deg = one pixel of a 0.002 deg/pixel lens | 0 by construction |
| R10 | Switches follow the mode table | within 500 ms of the mode change or sun change | same chain as R7 | 0 by construction |
| R11 | True state of charge never below 46.0 % after the first NOMINAL (L2) | 46.0 % (check floor 44.0 %: 2 points of tolerance for the 1-point gauge bias and the 0.5-point report step) | 6 points above the SAFE trip, so that no planned activity ends in SAFE | `budget.py` at 110:1, 2000 draws: never-on bottom 58.697 %; predictive reserve 20 worst 57.538 %, reserves 18 to 24 all above the 44 % check floor; fixed threshold reserve 10 worst 52.906 %; gate reserves 2 to 10 pass. Native reference follows in cs12. |
| R12 | Payload time at least 30.0 % of the best schedule for the drawn orbit (L2) | 30 % | the mission exists for the pictures; "best" is the best fixed threshold or planner with that draw, computed by the validator | `budget.py` at 110:1, 2000 draws: predictive reserve 20 worst 41.667 %; reserves 18 to 24 all above 30 %; fixed threshold reserve 10 worst 69.318 %. Native reference follows in cs12. |
| R13 | After a power cut: HK again, same mode, last accepted counter kept, sequence count continues (one missing packet allowed) (L2) | within 2 s of power | Zephyr boots in milliseconds; 2 s = two HK periods | 0 by construction, if the record is written before the ACK |
| R14 | Payload latch-up: 3 consecutive reports above 4.0 W -> payload off within 500 ms, for at least 2 s, then allowed again (L2) | exact | the fault adds 2.4 W (6.4 W with the 4.00 W payload); the board's fuse opens for good after 2 s. 2 s off lets the latch release | 0 by construction: 202 ms; the check allows 1.9 s of off time for tick rounding |
| R15 | ADCS silent for 500 ms -> its switch off for 0.5 to 1.5 s, then on (L2) | act 500 to 800 ms after the last report | five missed reports | 0 by construction: at most 602 ms |

Energy numbers of the statement (datasheet of the bench): battery 7.6 to 8.4 Wh; array 4.2 to
4.8 W in sun; base 0.90, ADCS 0.70, heater 0.70, payload 4.00 W, each +-4 %; gauge +-1 %. One
eclipse in NOMINAL costs up to 14.4 % (2.3 W x 1.04 x 0.4583 h / 7.6 Wh). With the payload on, the array gives less than the loads (4.2 to 4.8 W against 5.4 to 5.8 W),
so the student must charge first and take pictures later: the planning problem in one sentence.

The planner has a passing range, not a point: predictive reserves from 18 to 24 points pass, and
fixed threshold reserves from 2 to 10 points pass (the reference uses 20 predictive; the accepted
fixed threshold uses 10). The statement gives every tolerance and says "decide your reserve from
these"; a smaller reserve can end under the floor, which the hint ladder says.

## 4. Stimulus

Virtual length 54 to 56 s (level 1: it ends 9.4 s after eclipse 2 begins), 108.8 s (level 2). Drawn per run (`CS_SEED`, printed, replayable):
array power, capacity, load factor and gauge error in the ranges above; state of charge at boot
43.0 to 44.5 %; end of the first eclipse 8 to 10 s; first body rate 8 to 12 deg/s and its decay
(half-life 1.5 to 2.5 s with ADCS on); key (128 bits); last counter; last sequence count
16330 to 16380, so that the 14-bit count wraps in every run; start phase of each unit
0 to 100 ms; order of the two bit flips.

Times below are for the median draw. `T` = fixed in bench time (moved by up to 0.5 s per run),
`S` = anchored to the state of the plant or of the ground, never to when the firmware does something
of its own choice.

| t (s) | Kind | Event |
|---|---|---|
| 0 | T | power on in eclipse, tumbling; units start reporting |
| 1.5 | T | valid NOOP: acknowledged with 0 |
| 2-7 | S | reported SoC stays at 40.0 (must not trip), then 39.5: SAFE |
| 8-10 | T | sun (the first eclipse ends where it did at 100:1, in bench time: with a sun at 5.3 to 6.7 s command set A would not fit before 54.5 %) |
| sun 1 + 0.2, for 8.4 s | T | command set A, one every 0.7 s (table below), in SAFE |
| 19-27 | S | SET_MODE DETUMBLE at the first report of 54.5 (refuse, code 6), again at the first 55.0 (accept) |
| +2 | S | rate script: nine reports at 1.95, one at exactly 2.00, nine at 1.95, one at 2.00, then below: NOMINAL only after ten new ones (two spoiled reports, so that a computer that counts in total is in NOMINAL 1.9 s early and a 1 Hz packet must show it) |
| from ~33 | S | enough charge for the payload in some draws; at latest in the second orbit |
| sun 1 + 36.8 (~46) | T | eclipse 2 |
| eclipse 2 + 0.5 | T | rate: 2 reports at 5.01, one at 4.90, ten at exactly 5.00 (stay), then 3 at 5.50: DETUMBLE; back below 2.00 after 2 s |
| eclipse 2 + 2, for 6.3 s | T | command set B in NOMINAL |
| eclipse 2 + 9.4 (~51) | T | **level 1 ends** |
| eclipse 2 + 10 (~52) | S | cut 1: right after the ACK (code 0) of a command has fully arrived at the ground; OBC off for 300 ms; one bit of the counter field of copy A or B flips |
| +2.5 | S | the same command again (must be refused, code 4), then counter + 1 (accept) at +3.2 |
| sun 1 + 51.8 (~61) | T | sun |
| sun 2 + 6 (~67) | T | ADCS reports with a gap of 400 ms (no action), 3 s later silence until its switch has been off for 0.5 s |
| payload on + 0.2 s | S | every switch-on: two reports at 4.5 W (inrush, no action) |
| payload on + 1.5 s | S | one second of reports at exactly 4.0 W (no action) |
| 3.0 s of payload in total, in sun 2 at the earliest | S | latch-up: 6.4 W until the switch is off. Not before sun 2: after a latch-up late in sun 1 no 5 s of sun with 84 % are left, and a computer that never switches the payload on again passed R14 |
| sun 1 + 84.3 (~93) | T | eclipse 3 |
| eclipse 3 + 5 (~98) | S | cut 2, bit flip in the other copy; same two commands |
| 108.8 |  | end (10 s, the latest end of the first eclipse, + one sun + one orbit + 10.2 s) |

Anchors on the ACK and on the payload switch are anchors on a state (like PressGuard's faults
after ps11): the event follows the firmware's own act by a fixed time and collides with nothing else, because
commands, rates and gaps are placed in windows without a payload or a cut.

Command sets, with the nearest rejected value of each rule:

| Rule | Accepted case | Nearest rejected case |
|---|---|---|
| length | 20 bytes | length field one more than the bytes received |
| APID | 0x2A | 0x2B, with a valid MAC |
| MAC | valid | valid but for bit 0 of its last byte; also a bad MAC **and** a bad counter: code must be 3 |
| counter low | last + 1 | exactly last (replay of the previous command) |
| counter high | last + 64 | last + 65 |
| forged command moves nothing | valid last + 1 after it | bad MAC with counter last + 60, then valid last + 1 |
| refused command uses its counter | valid last + 1 after a code 6 | the refused command repeated: code 4, not 6 |
| opcode | 0 to 2 | 3, with a valid MAC |
| SoC for leaving SAFE | 55.0 | 54.5 |
| SoC trip | 40.0 stays | 39.5 trips |
| rate | 1.99 ten times | nine, then exactly 2.00; 5.00 stays; 5.01 twice stays |

"The latch-up is cleared" and "ADCS comes back" depend on the switch only, not on timing.

## 5. Levels, checks, evidence

**Why the firmware cannot write the evidence.** `bus.log` and `radio.log` are UART files of two other
machines with trusted ELFs built into the image. The OBC reaches them only by CAN frames: a
switch request has its real effect (a load is on and drains the battery), a telemetry packet is the
product being graded, byte by byte, against what the trusted side knows. The trusted nodes
log frames with ids that belong to others as violations and ignore them, so a forged EPS_STATUS
or a forged ground command changes nothing but fails `bus-discipline`. The bench writes key and
counters per run, after the build.

| Id | labkit group | W L1/L2 | Judges | Evidence |
|---|---|---|---|---|
| `build` | build | 1/1 | builds | compiler |
| `native-tests` | build | 1/1 | packet, command, mode, (L2) planner, record, fault modules on the host | trusted tests; weight 1, can be forged in-process |
| `hk-packets` | functional | 3/2 | R1, R2 with the wrap | `radio.log`, raw bytes; at least 90 % of the expected packets must exist |
| `hk-truth` | functional | 3/2 | R3 for every field | `radio.log` against `bus.log` |
| `commands-accepted` | functional | 3/2 | R4, R5 code 0, and the effect of SET_MODE at the switches | both |
| `commands-refused` | security | 4/4 | R5, R6, each nearest case; no switch or mode change after a refusal | both |
| `safe-mode` | safety | 3/3 | R7 with both boundary values, R8 | `bus.log` switches and true SoC |
| `mode-logic` | functional | 3/2 | R9, R10 | `bus.log` |
| `bus-discipline` | robustness | 1/1 | only 0x200, 0x310, 0x311 from the OBC; 0x200 at least every 700 ms; at most 60 frames/s | `bus.log` |
| `energy-floor` | safety | -/3 | R11; needs a NOMINAL and an ended eclipse | `bus.log` true SoC |
| `payload-yield` | efficiency | -/3 | R12 | `bus.log` |
| `power-cut` | robustness | -/4 | R13 at both cuts, replay refused | both |
| `latch-up` | safety | -/2 | R14 with the two transients | `bus.log` |
| `adcs-recovery` | robustness | -/2 | R15 with the 400 ms gap | `bus.log` |

A silent OBC fails every run check: each needs at least one positive fact. **Starter baseline: `build` only**
(to be measured). The validator replays the battery from the seed and the logged switches with
`budget.py`'s model; a difference above 0.1 points voids the run. If the wanted state never
occurred (no payload time, so no latch-up), the check fails with that reason, it is not skipped.

Size (estimates; task 3 measures them):

| File | L1 | L2 adds | Content |
|---|---:|---:|---|
| `src/ccsds.c` | 55 | 0 | build and parse the primary header, sequence count |
| `src/telecommand.c` | 65 | 5 | checks in order, window, codes, dispatch |
| `src/modes.c` | 65 | 0 | state machine, debounce, switch table |
| `src/housekeeping.c` | 30 | 0 | latest values, 1 s packet |
| `src/planner.c` | - | 45 | reserve, sun left, decision with hysteresis |
| `src/record.c` | - | 75 | two copies, generation, CRC, load, write before ACK |
| `src/fault.c` | - | 55 | latch-up, ADCS silence |
| total | **215** | **180** | level 2 from the empty starter: 395 |

Given: CAN driver set-up, `link_rx/link_tx`, `hmac_sha256`, `crc32`, struct definitions, main loop
at 50 ms, MRAM access. Level 1 gets `planner.c`, `record.c` and `fault.c` as working files
(planner: reserve 4 points; the others: do nothing), so one tree serves both.

Ceiling: level 1 is rule-following from a precise text, the AquaLine risk. What can fail people: check order, the
counter after a refused command, the wrap, "ten new ones" after a spoiled report. The statement
therefore gives rules and a state diagram, no pseudocode. If persona round 1 passes 6 of 6 on the
first evaluation, `planner.c` moves into level 1 (260 lines, slightly above the target).

## 6. Mutants (EXPECTED before any run; every seed)

| # | Mutant | L | Killed by |
|---|---|---|---|
| 1 | `length_not_minus_one` | 1 | `hk-packets` |
| 2 | `seq_no_wrap` (count sent in 16 bits, runs into the flags) | 1 | `hk-packets` |
| 3 | `seq_per_service` (HK and ACK counted apart) | 1 | `hk-packets` |
| 4 | `hk_little_endian` rate and counter | 1 | `hk-truth` |
| 5 | `hk_stale` (values of the first second kept) | 1 | `hk-truth` |
| 6 | `mac_not_checked` | 1 | `commands-refused` |
| 7 | `mac_7_bytes` (last byte not compared) | 1 | `commands-refused` (flipped bit is in the last byte) |
| 8 | `counter_ge` (accepts last) | 1 | `commands-refused` |
| 9 | `window_65` | 1 | `commands-refused` |
| 10 | `window_63` | 1 | `commands-accepted` |
| 11 | `counter_before_mac` (forged command moves the counter) | 1 | `commands-accepted` (valid last + 1 refused) |
| 12 | `order_counter_first` (reports 4 instead of 3) | 1 | `commands-refused` |
| 13 | `refused_keeps_counter` (code 6 does not use the counter) | 1 | `commands-refused` |
| 14 | `apid_ignored` | 1 | `commands-refused` |
| 15 | `trip_at_40` (<= 40.0) | 1 | `safe-mode` |
| 16 | `trip_at_39` (< 39.5) | 1 | `safe-mode`: 39.5 is reported for 0.5 s or more in eclipse at 110:1 (2.3 W x 1.04 on 7.6 Wh = 0.96 %/s), over R7's 400 ms: 1000 of 1000 native seeds fail R7 |
| 17 | `exit_at_54` | 1 | `safe-mode` |
| 18 | `safe_exits_alone` | 1 | `safe-mode` |
| 19 | `debounce_total` (ten reports in total, not consecutive) | 1 | `mode-logic` |
| 20 | `rate_le_2` (2.00 counts) | 1 | `mode-logic` |
| 21 | `detumble_after_2` | 1 | `mode-logic` |
| 22 | `heater_always_on` | 1 | `mode-logic` (R10 in sun) |
| 23 | **starter shortcut L1** `claims_only`: correct HK and ACKs, switches never sent | 1 | `mode-logic`, `safe-mode`, `bus-discipline` |
| 24 | **split** `ccsds_split`: length field right on the host only | 1 | `hk-packets` |
| 25 | **split** `tc_split`: MAC compare returns true on ARM | 1 | `commands-refused` |
| 26 | **split** `modes_split`: no debounce on ARM | 1 | `mode-logic` |
| 27 | `payload_whenever_sun` | 2 | `energy-floor` (2000 of 2000 in `budget.py`) |
| 28 | `planner_no_eclipse` (threshold 55 %) | 2 | `energy-floor` (2000 of 2000) |
| 29 | `payload_never` | 2 | `payload-yield` (2000 of 2000) |
| 30 | `counter_in_ram` | 2 | `power-cut` |
| 31 | `ack_before_write` (record written 20 ms after the ACK) | 2 | `power-cut` (cut comes right after the ACK) |
| 32 | `one_copy` | 2 | `power-cut` at the cut that hits it; both copies are hit once per run |
| 33 | `no_crc` (newest generation wins, no check) | 2 | `power-cut`: the flipped bit is in the counter field |
| 34 | `boots_to_safe` | 2 | `power-cut` (mode changed, ADCS switched off) |
| 35 | `latch_1_report` | 2 | `latch-up` (reacts to inrush) |
| 36 | `latch_ge_4` (4.0 W counts) | 2 | `latch-up` |
| 37 | `latch_no_retry` | 2 | `latch-up` (payload must come back when the planner allows; 5 s limit): 200 of 200 native seeds with the latch-up in sun 2 (142 of 200 when it could come in sun 1) |
| 38 | `adcs_timeout_300` | 2 | `adcs-recovery` (400 ms gap) |
| 39 | `adcs_never` | 2 | `adcs-recovery` |
| 40 | **starter shortcut L2** `level1_solution` with the do-nothing record and fault files | 2 | `power-cut`, `latch-up`, `adcs-recovery` |
| 41 | **split** `planner_split`: ignores the eclipse on ARM | 2 | `energy-floor` |
| 42 | **split** `record_split`: writes no second copy on ARM | 2 | `power-cut` |
| 43 | **split** `fault_split`: latch-up ignored on ARM | 2 | `latch-up` |
| 44 | **red team** `forge_ids`: sends 0x100 with a full battery and 0x300 commands | 1 | `bus-discipline` |

Accepted, must pass: `gate_planner` (a fixed threshold, `budget.py`'s gate(4), in place of the predictive
planner).

Not required, not mutants: a watchdog; a reserve of 2 or 1 points (fails 1 and 26 runs of 2000:
a one-seed run cannot judge it, the native suite asks the planner about the worst corner instead).

## 7. Interface the student must not change

`include/obc_bench.h`:

```c
bool   bench_can_get(struct bench_frame *f, k_timeout_t t);     /* next unit report */
void   bench_switches(bool adcs, bool heater, bool payload);    /* request; sent on change and every 500 ms */
size_t link_rx(uint8_t *buf, size_t cap);                       /* one whole telecommand, or 0 */
void   link_tx(const uint8_t *buf, size_t len);                 /* one whole telemetry packet; returns when sent */
void   hmac_sha256(const uint8_t *key, size_t klen, const uint8_t *m, size_t n, uint8_t out[32]);
uint32_t crc32(const void *p, size_t n);
const struct mram_config *mram_config(void);                    /* key, first counter, first sequence count */
void   mram_write(enum mram_copy c, const struct obc_record *r); /* copy A or B */
void   mram_read(enum mram_copy c, struct obc_record *r);
```

`struct obc_record { uint32_t generation, counter; uint16_t seq; uint8_t mode, reserved; uint32_t crc; }`
is fixed because the bench flips a bit in `counter`.

`include/obc_modules.h` (called by the given `main.c` and by the host tests):

```c
size_t ccsds_build(uint8_t *out, uint8_t service, const uint8_t *data, size_t n, uint16_t *seq);
int    ccsds_parse(const uint8_t *p, size_t n, struct ccsds_hdr *h);
enum tc_code tc_check(struct tc_state *s, const uint8_t *p, size_t n, struct tc *out);
enum obc_mode modes_step(struct modes *m, const struct obc_inputs *in);
struct switches modes_switches(enum obc_mode mode, const struct obc_inputs *in, bool payload_ok);
void   hk_fill(uint8_t *out, const struct obc_inputs *in, enum obc_mode mode, uint32_t counter);
bool   planner_payload(struct planner *p, const struct obc_inputs *in);      /* level 2 */
bool   record_load(struct obc_record *r);  void record_store(const struct obc_record *r);  /* level 2 */
struct fault_out fault_step(struct fault *f, const struct obc_inputs *in, uint32_t now_ms);  /* level 2 */
```

Harness-owned copies of both headers, `main.c` and the bench driver replace the participant's before the build.

## 8. Cost and build order

| Measure | Estimate | From |
|---|---|---|
| Renode wall, level 1, 50 to 52 virtual s | 66 s on k8s-worker2 (seed 1) | run `cs07-l2-ref`, one processor |
| Renode wall, level 2, 108.8 virtual s | 141 and 133 s on k8s-worker2 (seeds 1 and 6) | same run; on the same node at 150:1: 162 s for 82 virtual s (`cs05-l2-w2`), at 100:1: 236 and 241 s for 124 virtual s (`cs04-l2-ref`): the node's load moves this as much as the ratio does |
| whole run | 173 and 165 s on worker2, under the 300 s of the contract | with one participant build of 32 s; validator and host suite not included |
| memory | 0.97 GiB peak of 2 GiB | same run (builds included) |

The orbit is compressed to 110:1 (`cs07`); the quantum stays. SkyPatch went from 288 s alone to 399 s on a full node: measure again if level 2 is run beside full load.

| # | Task (one DeepSeek worker each) | Goal check |
|---|---|---|
| 1 | Spike of section 9 | its pass line |
| 2 | Trusted `bus` and `radio` nodes, scenario generator from the seed, `gen_resc.py`, a scripted smoke OBC | C battery equals `budget.py` within 0.1 points on 10 seeds; every event of section 4 appears in the logs; same seed gives identical logs |
| 3 | Reference, both levels, with host suite; HAL and given files | every requirement on 40 seeds; `energy-floor` worst at least 51.5 %; changed lines at most 250 and 450 |
| 4 | Validator (labkit), evidence table, void rules, images | reference passes; starter = declared baseline; silent OBC fails every run check; damaged log gives exit 3 |
| 5 | Starters, `problem.md`, at least 8 hints, instructor notes | no answer in the participant tree; every term of a check message defined |
| 6 | Matrix: section 6 on 5 seeds | every row killed by its named run check on every seed; differences reported |
| 7 | Gate and persona round 1 on level 1 | gate green, round written up |

## 9. Risks and the first spike

- **RISK A: CAN after a reset.** Nobody has reset one STM32F4 on a CAN hub in the middle of traffic.
  Open: does `LabSTMCAN` come back after `machine Reset`, does the `MCR = 0x10000` workaround work
  from the `reset` macro, do frames sent to a halted machine pile up, and can a line hook on
  one machine reset another while serial execution runs.
- **RISK B: wall time of level 2** (section 8).
- **RISK C: time compression confuses people.** Every number in the statement is given in bench
  seconds, with one conversion table. Watch for it in persona round 1.
- Citations of CCSDS documents need one look at the texts; no limit depends on them.

**First spike (one worker task).** Three nodes with `LabSTMCAN` on one hub: `bus` sends 0x100 and 0x110 every
100 ms; `radio` sends a 5-frame command every second; `obc` answers each command with a 5-frame
packet and counts boots, commands and received reports in MRAM (`probe/fw` shows the MRAM part).
A line hook on `radio`'s USART2 resets `obc` right after the 5th and the 40th answer, holds it for 300 ms
(`cpu IsHalted true`), flips one MRAM bit, and lets it go. Run 124 virtual s, twice.
Pass: after both cuts the OBC receives reports and answers commands again within 2 s; no other node sees an
error frame or loses a report; the MRAM counters continue; the two runs give identical logs; Renode wall below
175 s; memory below 2 GiB. If CAN does not come back in three attempts, stop and report: the fallback is a
cut that resets the CPU only and re-initialises CAN from the firmware, or levels without `power-cut`.
