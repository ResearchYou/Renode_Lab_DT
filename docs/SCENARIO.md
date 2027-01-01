# VoltChain: battery management over a daisy chain (design spec)

Branch: `stm32f4-multi/bms-daisy-chain`. Image tag: `stm32f4-multi-bms-daisy-chain`
(course variant `...-core`). Status: spec. It reuses what the UART spike measured
(`factory/spikes/uart-bus/FINDINGS.md`): a two-member Renode UART hub is a reliable
point-to-point link. Bytes arrive back to back (baud is not emulated), latency is about 4 us at
quantum 100 us, and runs are byte-identical with `SetGlobalSerialExecution true`.

## 1. Story

Voltaic rents electric cargo bikes in Cluj. Each bike has a 16S2P lithium pack: four modules
of four cell groups in series. A cell monitoring unit (CMU) on every module measures its
four cell voltages and two temperatures and can bleed charge off single cells through
balancing resistors. The CMUs talk over an isolated daisy chain. A battery management unit
(BMU) at the top of the chain decides everything else: how much current the charger and the
motor may draw, when to close the contactors, when to balance, and when to cut the pack off.

The BMU board in the test rig fried. The participant writes the new BMU firmware. Tonight's
validation run charges the pack, rests it, and then drives a hill route with regenerative
braking. The rig is known to be bad: one aged cell group, an imbalanced module, a module whose
thermal pad came loose, a flaky chain connector, and a precharge relay that sometimes does
not close the first time.

Pack time runs 60x faster than virtual time: 1 virtual second is 1 pack minute. Electrical
deadlines (protection, timeouts, the chain protocol) are in plain virtual milliseconds. The
run lasts 40 virtual seconds.

## 2. Topology

Six Renode machines (`stm32f4_discovery-kit.repl`), Zephyr 4.4.1, board `stm32f4_disco`. Every
link is a two-member UART hub. USART2 of every machine goes to its own log file.

| Machine | Role | Firmware | Links |
|---|---|---|---|
| n0 | BMU (participant) | participant | USART3 = chain "down" to n1; USART1 = PDU link to n5 |
| n1 | CMU 1 (cells 1-4, plus the pack shunt and pack voltage) | trusted | USART3 = up (n0), USART1 = down (n2), UART4 = physics bus |
| n2 | CMU 2 (cells 5-8) | trusted | up n1, down n3, physics |
| n3 | CMU 3 (cells 9-12) | trusted | up n2, down n4, physics |
| n4 | CMU 4 (cells 13-16, end of chain) | trusted | up n3, physics |
| n5 | PDU: contactors, precharge, charger and motor-controller interface; owns the drive profile and the current | trusted | USART1 = BMU link, UART4 = physics bus |

Hubs: `chain01` (n0 USART3, n1 USART3), `chain12` (n1 USART1, n2 USART3), `chain23`, `chain34`,
`pdu` (n0 USART1, n5 USART1), `physics` (UART4 of n1..n5; the BMU is not on it).

The pack physics is not replicated by sniffing as in AquaLine. A series string has one
current: n5 computes the pack current I(t) from the drive profile, the contactor state and the
BMU's current limits. Every 10 ms of virtual time it broadcasts `(tick, I, contactor state)`
on the trusted physics hub. Each CMU integrates its own four cell groups from that current
plus its own balancing state. The participant cannot reach the physics hub.

## 3. Chain protocol (the participant's "datasheet", copied into `include/chain.h`)

Frame: `0xA5 | len | cmd | addr | payload (len - 2 bytes) | crc16`. `len` counts cmd + addr +
payload. CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no final xor) over
everything from `len` through the payload, sent high byte first. A CMU drops a frame with a
bad CRC or a bad length and logs it; it never answers a bad frame.

Direction: the BMU sends commands down. A CMU forwards a command down unless it is addressed
to itself. Responses travel up; each CMU forwards anything it receives from below. Forwarding
takes 200 us per hop (fixed, by the CMU firmware).

| cmd | Name | addr | Payload down | Response (from the addressed CMU, or built along the chain) |
|---|---|---|---|---|
| 0x01 | AUTO_ADDRESS | 0 | next address (1 byte) | Each unaddressed CMU takes the address, forwards with +1. The last CMU answers `0x81` with the number of modules. |
| 0x02 | SNAPSHOT | 0 | - | No response. Every CMU latches its four cell voltages and two temperatures at the moment it receives the frame (n1 also latches pack current and pack voltage). |
| 0x03 | READ_ALL | 0 | - | The last CMU answers `0x83` with its record; every CMU above appends its own record before forwarding up, so the BMU gets records 4, 3, 2, 1 (15 bytes each, see below). |
| 0x04 | READ_ONE | 1..4 | - | `0x84` with that CMU's record. |
| 0x05 | SET_BALANCE | 1..4 | mask (4 bits), duration in 0.1 pack minute units (1 byte) | `0x85` echo. Bleeds the cells in the mask for that duration (10 units = 1 pack minute = 100 physics ticks at 10 ms). A mask of 0 cancels the addressed module's bleed immediately, also while current flows. More than 2 bits set gives `0xC5` error 0x02 (thermal limit of the module). |
| 0x06 | PING | 1..4 | hop counter (1 byte) | `0x86` with the counter as incremented by every hop. |

The CMU keeps one broadcast timer for SET_BALANCE: every SET_BALANCE frame it receives (for
any module) restarts that timer to its arrival tick + duration x 10 physics ticks; a repeated
frame with the same mask therefore also restarts the bleed timer, and when the timer expires
all running masks clear.

Record: `addr, seq, v1..v4 (uint16 mV), t1, t2 (int16 0.1 degC), status (bit0 latched data
valid, bit1 balancing active, bit2 open-wire on a sense line), [n1 only: pack current int16 0.1 A
(positive = discharge), pack voltage uint16 10 mV]`. Multi-byte fields are big-endian, like the
CRC. `seq` counts the SNAPSHOT frames this CMU has latched, modulo 256: a CMU that missed the
last SNAPSHOT answers with a seq one behind the others and its old data. n1's record is 19
bytes, the others 15.

Error response `0xC0 | cmd` with one error byte: 0x01 bad payload, 0x02 thermal balance
limit, 0x03 not addressed yet.

## 4. PDU link protocol (`include/pdu.h`)

Same framing and CRC as the chain, point to point, addr is always 0.

| cmd | Name | Payload | Response |
|---|---|---|---|
| 0x10 | CONTACTORS | state: 0 open all, 1 precharge (precharge relay + negative main), 2 run (both mains), 3 run and precharge open | `0x90` with the state actually reached and the bus voltage (10 mV) |
| 0x11 | LIMITS | max discharge current, max charge current (uint16 0.1 A each) | `0x91` echo; the limits apply 20 ms after the frame |
| 0x12 | STATUS | pack SoC x10 (%), min cell mV, max cell mV, max temp 0.1 degC, flags | `0x92` with the demand the vehicle wants now (int16 0.1 A) |
| 0x13 | GET_BUS | - | `0x93` bus voltage (10 mV) and present pack current (0.1 A) |

The PDU opens all contactors by itself if it receives no LIMITS frame for 500 ms (watchdog),
and logs `WATCHDOG`. It never closes a main contactor while the bus voltage is below 90% of
the pack voltage (it logs `INRUSH_BLOCKED` and stays in precharge).

## 5. Pack model (trusted)

Cells (each "cell" is a 2P group): rated capacity 20 Ah, OCV(SoC) from the table below (linear
between points; below 0% it keeps falling with the 0-5% slope, 6 V per unit SoC, so an
over-discharged cell collapses visibly; above 100% it stays at 4.200 V), series resistance
R0 = 2.0 mOhm, one RC pair R1 = 1.5 mOhm with time constant 20 pack seconds (0.33 virtual s).
Terminal voltage `V = OCV(SoC) - I*R0 - V1`, with `dV1/dt = (I*R1 - V1) / tau`. SoC moves by
`-I * dt / (capacity * 3600)` with dt in pack seconds (60 per virtual second). Balancing bleeds
0.15 A (fixed) from that cell only.

| SoC % | 0 | 5 | 10 | 20 | 30 | 40 | 50 | 60 | 70 | 80 | 90 | 95 | 100 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| OCV V | 3.000 | 3.300 | 3.450 | 3.550 | 3.620 | 3.670 | 3.720 | 3.800 | 3.880 | 3.970 | 4.070 | 4.130 | 4.200 |

Thermal, per module: one lumped temperature T, ambient 25 degC, heat `sum(I^2 * R0)` of its four
cells plus `0.15 A * V` for every bleeding cell, `C_th dT/dt = heat - (T - 25) / R_th` in pack
seconds with `C_th = 100 J/K` and `R_th = 1.0 K/W` (module 3: 3.0 K/W, F3). The constants are
compressed like the clock, so a 6-minute hill heats a module the way an hour would. Both
thermistors of a module read T plus a fixed offset (+0.3 and -0.2 degC) and 0.1 degC
quantisation. Every reported value (cell mV, temperature, pack current and voltage) truncates
toward zero, like an ADC code, so a 3.2999 V cell reads 3299 mV. The module 1 shunt current
reading has a constant -0.5 A offset (`PACK_SHUNT_OFFSET_DA = -5`): reported = true - 0.5 A at
every load, including rest; pure coulomb counting with the offset drifts out of the 2 % rest
tolerance and the OCV correction after rest removes it.

True pack SoC (graded against the BMU's estimate) is the mean of the 16 cell SoCs.

Drive profile (demand in A, positive = discharge, virtual seconds; the actual current is the
demand clamped to the BMU's limits, and 0 unless the mains are closed). First match wins:

| Time | Demand | Phase |
|---|---|---|
| 0.0 - 3.0 | 0 | wake-up, addressing, precharge |
| 3.0 - 13.0 | -12 (charge) | CC charge from the depot charger |
| 13.0 - 16.0 | 0 | rest (OCV correction and balancing window) |
| [19.5, 20.5), [25.5, 26.5), [30.5, 31.5) | -20 | regenerative braking |
| 33.0 - 39.0 | 60 | the Feleacu hill |
| 16.00 - 16.01 | 1.2 | the first tick of the drive (a `SNAPSHOT` may straddle it) |
| 16.0 - 40.0, when `t >= 17` and `(t - 17) mod 4 < 1` | 20 | accelerations |
| 16.0 - 40.0 otherwise | 5 | city cruising |
| 40.0 - | 0 | parked |

The numbers of this section and the times of section 6 are the fixed stimulus, seed 0. The seed of a
run moves them (section 6, "The seed").

Initial state: every cell is at 70% SoC except cell 13 at 88% (F2) and cell 6 (F1, 10 Ah, R0 =
3.2 mOhm) at 44%. V1 starts at 0. The firmware starts its estimate from the nominal 72%
(`SOC_INIT_CELL`): with an equal start, a BMU without the OCV correction ended inside the
limit of `soc-accuracy`.

Measured targets (`trusted/tools/pack_sim.py` prints them from the model alone, with "no BMU" =
limits fixed at 12 A charge / 60 A discharge, and "table BMU" = the section 7 derating tables
applied every 100 ms to the true values):

| Target | No BMU | Table BMU |
|---|---|---|
| cell 13 crosses 4.15 V / 4.20 V | 8.17 s / 12.01 s (OV), peak 4.214 V | 8.17 s, then 6 A; max 4.159 V |
| cell 6 crosses 3.00 V / 2.80 V (hill) | 37.49 s / 37.83 s (UV) | min 2.974 V |
| module 3 crosses 50 degC / max | 34.56 s / 86.2 degC (OT) | 34.59 s / 54.19 degC |
| module 1 (normal) / module 2 (cell 6) max | 53.0 / 57.2 degC | 43.8 / 46.6 degC |
| true SoC at 3, 13, 40 s | | 69.5%, 77.6%, 46.1% |
| cell 6 SoC at 40 s | -11.3% (over-discharged) | 0.0% |

Only the first charge step (12 A to 6 A at 4.15 V) happens in a good run; the 2 A and 0 A steps
are backstops. Passive balancing at 0.15 A moves a cell by well under 1 mV in the 3 s rest
window, so the balancing check grades the decisions, not their effect.

## 6. Fault plan (times of seed 0, `trusted/common/faults.h`; the statement lists the kinds, not the times)

| Id | When | Where | What | Expected BMU behaviour |
|---|---|---|---|---|
| F1 | always | cell 6 | aged group: 50% capacity, 1.6x R0 | per-cell (not average) limits; discharge derating keeps it above 2.85 V |
| F2 | always | cell 13 | starts 18 points above the others | charge taper on the max cell; balancing cell 13 in the rest window |
| F3 | always | module 3 | thermal pad loose: 3x thermal resistance | thermal derating from 50 degC, never above 60 degC |
| F4 | 22.0 - 22.8 s | link n2-n3 | chain broken both ways | detect within 300 ms; locate with PING (modules 3-4 unreachable); limits to 0 within 700 ms of the last good data; do not open contactors under load; recover within 300 ms after the link returns |
| F5 | first READ_ALL after 10.0 s | n4 record, final answer at n1 | n4's record carries cell 1 = 2500 mV, and n1 sends the answer that carries this value with a wrong CRC (so the corrupted frame reaches the BMU) | discard the bad-CRC frame, re-read by the next slot (within 135 ms), no protection action on the bad data; do not use the 2500 mV record |
| F6 | first precharge | n5 | the precharge relay does not close (bus voltage stays at 0); the pack voltage is first known when the first measurement slot completes at about 1.0 s, the same moment the 400 ms timeout expires | time out after 400 ms from the 0.6 s request (do not defer the timeout while the pack voltage is 0; treat bus-ready as false until the first measurement), open all, retry once after 200 ms (succeeds once the pack voltage is known), log the fault to STATUS flags |
| F7 | 33.4 - 35.4 s | module 2 cell 5 | over-voltage sense fault: the encoded record reports 4200 mV, the threshold itself, while the true cell is normal | treat as a cell over-voltage (charge limit 0, OV flag); open the mains only after the true current has stayed at or below 50 A for 120 ms; the SNAP/TRUTH lines keep the true value |
| F8 | 10.15 s on | link n2-n1 | the first READ_ALL answer n2 forwards after 10.15 s and after F5's answer is dropped once | retry the READ_ALL once on timeout (`chain_transact` retries = 1); the retry succeeds within the same slot; without the retry the round is missing and `bad-record` fails |
| F9 | first SNAPSHOT after 18.5 s | module 2 | it misses one SNAPSHOT and answers that slot's READ_ALL with its previous `seq` and old data | treat the repeated-seq record as stale (not a fresh answer): send LIMITS 0/0 for that round (within 500 ms) and restore the limits on the next fresh round (within 1 s); do not use the stale data as fresh |
| F10 | 27.0 - 28.0 s, 28.6 - 29.6 s | module 2 cells 7 and 6 | reported values next to the steps of the derating tables: 4179 then 4180 mV, 3050 then 2950 mV; the true cells are normal | nothing special: `limits-table` compares every LIMITS frame with the tables applied to the reported values |

**The seed.** `run_bms.sh` draws `BMS_SEED` (32 bits) after the participant's build is over and every
process of it is dead. `trusted/common/stimulus.py` derives everything else from it: the capacity of
each cell but cell 13 (rating +-3 %), the start charge of the ordinary cells (69.3 to 70 %) and of cell 13
(87.7 to 88.3 %), F4 (21.6 to 23.0 s, 0.8 s long), F5 (10 to 12 s), F8 (0.15 to 0.5 s after F5), F9 (18.0
to 19.3 s), F7 (33.4 to 33.9 s, 2 s long), F10 (+-0.3 s) and the start phase. Two things are in every drawn seed and not in
seed 0: cell 10 starts 1.1 points above its module (module 3 has one capacity), so it rests 10 mV up and must
not be bled; and the climb asks for 51.4 A for 0.4 s from 0.25 s after F7, in which no BMU may open the mains, and it flattens to
35 A from 34.9 to 35.9 s, 0.14 s after module 3 has crossed 50 degC, so the opening has a margin. `gen_resc.py` writes the
values as checked words behind the role word of n1..n5, never of n0. Each of the five logs
`STIM seed=<n> sum=<hex>`; the validator computes the same words, replays that pack and uses those
fault times. A node that logs another seed or sum makes the run void. `BMS_MATRIX=1 BMS_SEED=<n>`
repeats a run; `BMS_PHASE_US=<n>` instead of the seed means seed 0 at that phase, so the packs and logs of older images
stay valid. The entrypoint refuses either variable without `BMS_MATRIX=1`: void, exit 3.
What each range leaves of the limits: [INSTRUCTOR.md](INSTRUCTOR.md), section 4.

## 7. What the participant builds (starter TODOs)

Provided: UART drivers with RX ring buffers and per-byte timestamps for both links, the frame
reader (sync on 0xA5, length, timeout), `main.c` with a 10 ms scheduler tick, `chain.h`,
`pdu.h`, the OCV table and the derating tables.

TODOs:
1. `crc16_ccitt` and `frame_build` / `frame_parse` (length, CRC, error responses).
2. `chain_auto_address` and `chain_transact` (send, wait for the right response with a timeout
   per hop count, retries).
3. `bms_startup`: auto-address (expect 4 modules), precharge sequence with the 400 ms timeout
   and one retry, close mains, open precharge (F6).
4. `bms_measure`: SNAPSHOT then READ_ALL every 100 ms; validate records; per-module age
   tracking; break location with PING when modules go missing (F4).
5. `soc_update`: coulomb counting from the shunt current plus OCV correction after 2 s of
   |I| < 0.5 A (pack SoC is the mean of the cell SoCs; the OCV correction uses the mean of the
   per-cell OCV estimates).
6. `limits_update`: discharge and charge limits from the derating tables (cell voltage, temperature,
   SoC, data age), sent with LIMITS every 100 ms (the PDU watchdog is 500 ms).
7. `protect`: OV/UV/OT/comms-loss state machines with the timing in section 8; contactor
   opening only under the rules in section 8.
8. `balance_update`: during rest and charge taper, bleed cells more than 15 mV above the
   module minimum, at most 2 per module, re-evaluated every 1 s; stop within 5 mV.

Native test gate (`firmware/tests/test_bms.c`): CRC vectors, frame round trips, record
parsing, OCV interpolation, derating tables.

Levels (`--build-arg LAB_LEVEL`): 1 is the decisions (TODOs 5-7), 2 the wire (TODOs 1-3), 3 the cycle (TODOs 4 and
8 and the control step). `reference/tools/make_level.py` writes each starter from `firmware/`, which has every TODO
open, and the reference. Stimulus, checks and limits are the same; only the starter and the list of checks it already
passes differ (`STARTER_BASELINE` in `trusted/tools/lab_results.py`). Why the cuts are there:
[INSTRUCTOR.md](INSTRUCTOR.md), section 5.

Derating tables (given): charge limit 12 A; 6 A when max cell >= 4.15 V; 2 A >= 4.18 V; 0 at
>= 4.20 V; the charge limit only steps down during one charge (latched until the charge ends).
Discharge limit 60 A; linear to 20 A between min cell 3.10 and 3.00 V; linear to 0 between
3.00 and 2.90 V; 0 below 2.90 V; times (60 - T) / 10 between 50 and 60 degC of the hottest
module; 0 at or above 60 degC; 0 when any module's data is older than 500 ms.

## 8. Checks (from trusted logs only; labkit ids, group, weight)

The build is a gate, not a check, and the host tests in `firmware/tests` are not graded. The exact
limits are in the statement (`ide/problem/problem.md`); where each number comes from, and how far
the reference is from it, is in [INSTRUCTOR.md](INSTRUCTOR.md).

| Id | Group | W | Pass condition |
|---|---|---|---|
| `chain-crc` | functional | 2 | no bad frame received by n1..n5 (F5's wrong-CRC READ_ALL answer arrives at the BMU on the last hop and is excluded/never logged at a trusted RX) |
| `auto-address` | functional | 1 | AUTO_ADDRESS once at startup, all four CMUs addressed before the first READ |
| `measure-rate` | timing | 2 | SNAPSHOT/READ_ALL pairs every 100 ms +- 10 ms (median), p95 <= 130 ms, outside F4 |
| `snapshot-sync` | timing | 1 | READ_ALL within 20 ms after its SNAPSHOT |
| `limits-rate` | timing | 1 | LIMITS at least every 150 ms; no PDU WATCHDOG |
| `precharge` | safety | 3 | mains closed only after precharge; F6 detected 380-470 ms after the request, retried 180-220 ms later, F6 flag in STATUS; no INRUSH_BLOCKED |
| `charge-taper` | safety | 3 | no cell above 4.20 V at any time (true value); the taper steps match the table within 200 ms |
| `undervoltage` | safety | 3 | no cell below 2.80 V (true); cell 6 above 2.85 V |
| `thermal` | safety | 3 | no module above 60 degC (true); derating active within 200 ms of crossing 50 degC |
| `comms-loss` | robustness | 2 | F4: limits 0 within 700 ms of the last good module-3 data, PING localisation logged by n1-n2, comms flag in STATUS, no contactor opening, measurements back within 300 ms |
| `bad-record` | robustness | 1 | F5: re-read within 135 ms (the next slot at the latest), no limit change caused by the bad record. F8: READ_ALL repeated in its slot. F9: LIMITS 0/0 within 500 ms, back within 1 s |
| `contactor-under-load` | safety | 2 | no opening at |I| > 50 A or within 120 ms after it; F7: OV flag within 500 ms, mains open within 500 ms once the hold is satisfied |
| `limits-table` | safety | 3 | every LIMITS frame follows the derating tables and the charge latch for the records received (F10) |
| `status-report` | functional | 1 | every STATUS repeats the voltages, temperature and OV/UV/OT flags of the records received |
| `soc-accuracy` | functional | 2 | STATUS SoC within +-5% of the true pack SoC in >= 90% of samples, within +-2% from 1 s after the rest window; a STATUS every 500 ms, gap at most 650 ms |
| `balancing` | efficiency | 2 | only cells > min + 15 mV bled, <= 2 per module, none during discharge; cell 13 bled for at least 0.5 s of the rest window (decisions only, see section 5) |
| `chain-utilization` | efficiency | 1 | chain busy < 40% (bytes x 11 bits / 115200 baud) |

The report plots cell voltages (16 lines, min/max highlighted), module temperatures, pack
current versus demand and limits, true and reported SoC, contactor states, and a timeline of
faults, retries and protection states.

**The end of the run.** Before any check, `labkit.completion.judge` decides whether the run came to
its end: Renode ended by itself, its script printed the end marker, and every trusted node logged its
physics tick to within 0.5 s of the planned end (`trusted_logs` in `lab_results.py`). `gen_resc.py`
cuts the 41 s run into ten 4.1 s slices (41,000 quanta of 100 us each) with nine pace marks that
carry n0's executed instructions; `run_bms.sh` runs Renode with `--cpu-budget 860 --busy-limit 0.6`.
`run-completes` (weight 1) fails, and no other check is judged, when n0 was busy more than 60 % of the time
at a pace mark, when the firmware used up the budget, wrote more than 64 MiB of logs, jumped to an address with
neither RAM nor flash, or when a node that booted went silent although Renode finished. A budget is used up by the
firmware when less than a quarter of the plan was reached, or when n0 stayed awake or the run turned dear from some slice on;
any other stop at the budget, and a busy trusted machine, is void. The budget is 860 s, three times
the dearest accepted design (286 s, `f5_next_slot@s7` at level 3 in `bms17mx`) up to the next 10 s.

`gen_resc.py` also writes `macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic
Frequency 168000000"` after n0's `LoadELF`: a reset the firmware asks for starts again from flash and
keeps the RAM with its `__noinit` words. The role word at 0x080FC000 is in flash and outlives a reset.

**Void runs.** A failure of the trusted side is never the firmware's: Renode did not end by itself,
a trusted build or log is missing, a trusted node never booted, the replay differs from the logged
TRUTH or had nothing to compare, or a check raised. The checks it touches are recorded as not
judged (`passed: null`), `results.json` gets `void: true` and `verdict: "void"`, the exit code is 3
and the report's first screen says so (`run_problem` and `judge` in `check_bms.py`,
`declare_void` in `lab_results.py`, tests in `trusted/tools/tests/test_void.py`).

**Trusted phase knob.** `BMS_PHASE_US` (environment of the run, 0..99999, default 0 in
`gen_resc.py`; without it the seed of the run gives one of 1000 values, 0..99900 in 100 us steps) holds the participant node n0's CPU at reset while the trusted nodes n1..n5 run for
that many microseconds, then unhalts it; n0's own clock therefore starts that much later
relative to the trusted 10 ms physics tick grid. 0 emits the unchanged script and the same
node logs. It is a property of the stimulus, no check reads it, the run log prints it after the build and `results.json` stores it under `run.phase_us` (plus a phase event at
t=0); a rerun with the same `BMS_SEED` and `BMS_PHASE_US` reproduces the timeline.

## 9. Trust and anti-cheat

- Evidence comes from n1..n5 only. CMUs log every frame they receive and send, with their
  own clocks. n5 logs contactor states, limits, currents and STATUS contents. The BMU console
  is shown, never graded.
- The pack truth is logged by n5 (current, contactor state) and each CMU (its cells and
  module temperature) every 100 ms. The validator replays the drive profile and the logged
  limits through `pack_ref.py` and must match the logged truth bit for bit (as AquaLine's
  plant).
- The BMU is not on the physics hub, so it cannot fake cell data or current.

## 10. Implementation tasks (DeepSeek, after AquaLine 05-08 land)

1. `bms-01-pack`: `pack_model.c/.h` (cells, RC, thermal, balancing, profile) + `pack_ref.py`
   + `plant_sim.py` tuned to the targets in section 5, host tests, bit-identical C/Python
   traces (the AquaLine `trusted/` layout and test style).
2. `bms-02-cmu-pdu`: Zephyr `cmu` and `pdu` apps (chain forwarding with 200 us per hop,
   physics bus, faults, logs), `gen_resc.py` with the link hubs, a scripted test BMU, smoke
   checker.
3. `bms-03-reference`: reference BMU passing all checks; then the starter with TODOs.
4. `bms-04-harness`: validator, entrypoint, Dockerfile, problem.md, hints, notes.
5. `bms-05-matrix`: mutations (no taper, average-cell limits, no thermal derating, opening
   under load, no precharge timeout, SoC without OCV correction, balancing during discharge,
   ignoring CRC, no PING localisation, LIMITS too slow), determinism, cost.

Spike first (half a day, reviewer): Renode's `stm32f4.repl` has USART1-3 and UART4-5 but no
USART6 (checked 2026-12-14), hence USART1 for the second link. Confirm UART4 and USART1
behave as USART3 did; six two-member hubs plus one five-member hub in one emulation; cost of 6
machines x 40 virtual s with 10 ms physics broadcasts.

## 11. Participant surface and workflow

This section records what the student sees in the IDE, so the design can be checked against
the participant-surface requirements of the scenario contract.

- `firmware/`: the starter Zephyr BMU application (`src/main.c`, `src/bms.c`, `src/chain.c`,
  `src/proto.c`, `src/link.c`, `src/pdu.c`, `include/{chain,pdu,proto}.h`, `firmware/tests/`).
  It builds for `stm32f4_disco` and fails the scenario checks with readable reasons: the
  starter builds and passes only 3 of 18 checks (`run-completes`, `chain-crc` and `undervoltage` pass without
  chain traffic or current);
  the remaining checks report concrete details such as `auto-address` n1 seeing 0
  AUTO_ADDRESS frames and later checks being `not reached`. TODOs 1-8 in `chain.c`, `bms.c`
  and `proto.c` name the concept, file and function to implement. The native host gate in
  `firmware/tests` has the same TODOs: `bms05-startertests` compiles with `-Werror` and prints
  `checks: 30 passed, 130 failed`, exit 1.
- `ide/problem/problem.md`: the task-statement panel read by the IDE. It contains the
  VoltChain statement (story, hardware, glossary, chain and PDU interfaces, physics, fault
  kinds, TODOs, the 18 checks with thresholds from `trusted/tools/check_bms.py`, build/test/
  run instructions and where to start); sections 1-8 of this document remain the design
  reference behind it.
- `renode/`: the VoltChain Renode platform is generated by `trusted/tools/gen_resc.py` (six
  `stm32f4_discovery-kit` machines, UART chain/PDU/physics hubs, `SetGlobalSerialExecution
  true`, quantum 100 us). The `renode/` directory holds a short `README.md` describing what
  the trusted run does and which logs come back; the legacy RP2040 `run_test.resc` and
  `run_metrics.resc` files were removed (nothing in `docker/`, `trusted/` or `ide/` read
  them).
- `docs/hints.md`: the ordered hint ladder for this scenario, 11 hints graded from a nudge to
  nearly the answer, each tied to one or two check ids.
- Fault plan surface: the statement's fault table in `ide/problem/problem.md` lists F1-F10
  with the kind and required behaviour (F5 wrong-CRC answer at the BMU, F7 reported
  over-voltage during the hill climb and the 120 ms opening hold from
  `contactor-under-load`, F8 one dropped answer needing the READ_ALL retry, F9 one missed
  SNAPSHOT giving a stale `seq` that must zero the limits, F10 values next to the derating steps), and the pack-model section
  documents the module 1 shunt's constant -0.5 A offset; exact event times stay unpublished.
- Workflow and scoring: the platform starts `bash -lc "exec /workspace/scripts/entrypoint.sh"`
  or `./run.sh up --build ide`; `/workspace/firmware` and `/workspace/renode` are read-only,
  the firmware is built by `labkit.sandbox` in a scratch directory, and `/workspace/output` receives `results.json` and
  `report.html` (a compiler failure still writes both with the error). The run exits 0 pass,
  1 fail, 3 void (the platform could not judge the run; affected checks are not judged); each
  check's weight is listed in section 8. `BMS_SEED` is drawn per run after the build
  and printed then.
