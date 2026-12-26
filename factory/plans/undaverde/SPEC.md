# UndaVerde: a green wave on a four-intersection boulevard (design spec)

Branch `dev/undaverde-spec`; scenario branch when built `stm32f4/undaverde`; roadmap row 10. Status:
spec. Four STM32F4 Discovery controllers (Zephyr 4.4.1, same ELF, node id 0..3 from two strap
pins), one trusted C# signal-head model per intersection, an RS-485 UART hub and a trusted
corridor centre. Host model `corridor.py` proves the numbers (`--runs 1000`), tests
`test_corridor.py`.

The design is fixed by the brief D1..D9. Decisions bent: none of D1..D9 is bent. Three numbers
inside them were chosen after the host study and are recorded here: the pedestrian-phase grace
for a request that arrives before the first synchronized cycle or during a commanded preemption
(the statement obliges service within one cycle of normal cycling), the flash-period window
50..200 ms (factor 2, because a strict 100 ms limit at the reference would leave under 25 %),
and the interruptible-green margin (1300 ms against the 1000 ms minimum-green rule).

## 1. Story, goals, what the student writes

Four intersections of one boulevard share a green wave. Each cabinet has one STM32F4
controller and one signal head; the controller learns its intersection from two strap pins.
All four run the same firmware. A trusted corridor centre on one RS-485 bus sends corridor
time, plan changes, emergency preemptions and resets. The trusted side sees every lamp edge
with virtual time (`lamps<i>.log`), every bus byte (`bus.log`) and the centre's own commands
(`centre.log`), and judges from those alone.

Times in the statement are **bench milliseconds**: the bench runs ten times faster than the
street, so a 3 s yellow is 300 bench ms and a 1.2 m/s walking speed is 12 mm per bench ms.
A run is 60 virtual seconds at level 1 and 90 at level 2.

Learning goals:
1. safe phase sequencing: no conflicting greens or green against yellow, yellow/all-red
   clearance, minimum green, start-up flashing yellow -> all-red -> cycle, fail-safe flash;
2. a pedestrian phase that is demand-actuated, debounced, timed from the drawn crossing width
   (walk plus flashing-green clearance), and served within one cycle;
3. binary framing with address, type, length and CRC-16; ignoring foreign and corrupted frames;
4. clock discipline without steps: bounded rate slew to corridor time from 1000 ms SYNC frames
   despite a drawn 100..300 ppm crystal error, and bounded holdover when the centre is silent;
5. corridor plans: offsets from progression travel time, a plan change at a cycle boundary,
   a green wave measured from the lamp logs alone, emergency preemption that honours yellow,
   all-red and a running pedestrian clearance;
6. testing pure logic on the host before building.

What the student writes: pure C functions in `src/plan.c` (plan arithmetic and slew), `src/seq.c`
(phase sequencer) and `src/frame.c` (CRC-16 and frame parser), plus one control loop in
`src/main.c` calling them and the given drivers. Typed-line estimate from the reference:

| File | L1 | L2 adds | Content |
|---|---:|---:|---|
| `src/seq.c` | 95 | 15 | phase state machine, aspects, start-up, ped walk/flash, fail flash |
| `src/frame.c` | 45 | 0 | CRC-16/CCITT-FALSE, build/parse, plan decode |
| `src/plan.c` | 15 | 70 | `corridor_phase`, `offset_for_travel`, bounded slew; L2 plan transition |
| `src/main.c` loop | 40 | 100 | GPIO/UART/RS485 setup calls, buttons debounce, timers; L2 SYNC, discipline, preempt, silence, fault, status |
| total | **195** | **185** | both under 250 |

## 2. Topology and models

```
  centre (trusted firmware, STM32F4)  == RS-485 UART hub ==  4 x controller (participant ELF)
                                                                  | GPIO straps (2) id 0..3
                                                                  | GPIO outputs (8)  -> SignalHead C#  -> lamps<i>.log
                                                                  | GPIO input button <- SignalHead bounce
                                                                  | GPIO input fault  <- SignalHead lamp fault
  bus.log (hub, trusted)  centre.log (trusted centre)  io<i>.log (inputs, diagnostic)
```

- **Signal head** (`trusted/renode/SignalHead.cs`, new, modeled on `QuadPlant.cs` and the
  `drv01` GPIO probe): eight outputs MAIN red/yellow/green, CROSS red/yellow/green, PED red/green;
  logs every edge `<t_us> <LAMP> <0|1>` into `lamps<i>.log`; drives the pedestrian button with
  drawn contact bounce (5..20 bench ms), the lamp-fault feedback line (a red lamp of MAIN or
  CROSS burnt out at the drawn time on some seeds), and the two strap pins. It starts all red at
  power-on. GPIO and IRQ observations: one 100 us Renode quantum (`drv01-q3c`), work item 3 us
  after its interrupt (`TRUSTED.md`), UART output takes no virtual time (`TRUSTED.md`).
- **Centre**: trusted Zephyr firmware on the same `stm32f4_disco`, tick `CONFIG_TICKLESS_KERNEL=n`,
  `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000` (contract), sends SYNC every 1000 bench ms (corridor
  time in bench ms), PLAN, PREEMPT/RELEASE, RESET. It writes `centre.log`. A C# model of the
  centre is an alternative (no second Zephyr ELF; step 1 decides: a C# `LimitTimer` scheduler
  would need an artificial UART peripheral on the bus and gives byte-identical logs, but a
  Zephyr node reuses the same hub and is the AquaLine/QuakeNet pattern).
- **RS-485 hub**: Renode UART hub; every frame from the centre or a controller is logged in
  `bus.log` with time, source, bytes and CRC-ok flag. At level 1 the bus is **silent**: the
  centre is not built into the level 1 harness and no node transmits. It is silent because
  level 1 grades one intersection's local plan and start-up; a silent bus means the level 1
  starter needs no frame code running, while the frame parser is still host-tested.
- **Renode execution**: four machines plus the centre = five; one machine is a Zephyr node
  (centre) and four are participant nodes; `emulation SetGlobalSerialExecution true` (contract
  item (m)). Per-machine cost estimated from QuakeNet (seven machines, 62 virtual s in about
  185 s wall) in section 8.
- Host model: `Plant` simulates virtual microseconds; `SignalHead`/`Controller`/`centre` mirror
  the trusted models; pure functions are the same ones the student writes.

## 3. Interface and requirements

### Messages (small, own design)

Frame `<addr:1> <type:1> <len:1> <payload:len> <crc16:2 big-endian>`, CRC-16/CCITT-FALSE over
addr..payload, length 0..16. Addresses: `0x00` centre, `0x0F` broadcast, `0x10..0x13` controllers
0..3; `0x14..` unused (foreign to all four). Types: `0x01 SYNC` (payload u32 corridor time bench
ms), `0x02 PLAN` (u16 cycle, u16 main, u16 offsets[4]), `0x03 PREEMPT` (u8 group 0=MAIN,1=CROSS),
`0x04 RELEASE` (u8 group), `0x05 RESET` (u8 group), `0x06 STATUS` (counters, never graded as truth).
Frames for another address or with a bad CRC are ignored and counted; the count is reported in
STATUS and is **not** read as truth by any check. STATUS frames report the node state (normal,
preemption, fail-safe flash, start-up), the count of served pedestrian requests, the count of
ignored foreign/bad-CRC frames, and the active plan id; all verdicts read only `lamps*.log`,
`bus.log` and `centre.log`.

### Level 1 and level 2 requirements

Margins are the worst over 1000 seeds on two seed bases from `corridor.py --runs 1000`; class of
the quantity per D9: fixed (constant, construction), quantised (tick/ms grid), varies (worst of
N draws, reported on two bases).

| # | L | Requirement | Limit | Source of the number | Ref worst (margin, class) |
|---|---|---|---|---|---|
| R1 | 1 | Start-up: flashing yellow (vehicle yellows, ped dark) within 500 ms of boot, lasting 1000..2500 ms, then all-red 300..800 ms, then MAIN green | 500 ms; 1000..2500 ms; 300..800 ms | statement start-up sequence; 500 ms reaction allowance; flash 1.5 bench s, all-red 0.5 bench s | 10.5 ms (97.9 % fixed); 1499.6 ms (40.0 % fixed); 499.9 ms (37.5 % fixed) |
| R2 | 1 | Never two conflicting greens or green against yellow at any instant including boot; PED counted conflicting with MAIN | no interval | safety rule, conflict matrix of the eight lamps | 0 conflicts by construction (fixed) |
| R3 | 1 | Order G_MAIN, Y_MAIN, AR, G_CROSS, Y_CROSS, AR, G_MAIN; yellow 300 +/- 15 ms, all-red 100 +/- 10 ms | +/-15 ms; +/-10 ms | 3 s and 1 s street at the 10x bench clock; one 2 ms bench tick | 0.09 ms yellow (99.4 % quantised); 0.03 ms all-red (99.7 % quantised) |
| R4 | 1 | Minimum green >= 1000 ms on every vehicle green (1300 ms before plan/preemption may cut it) | >= 1000 ms | 10 s street minimum green | 1522 ms L1 (52.2 % varies, worst of two bases); 1300 ms L2 (30.0 % varies) |
| R5 | 1 | Local cycle 6000..10000 ms within 20 ms and MAIN split within 30 ms of the plan | +/-20 ms; +/-30 ms | drawn plan; clock error 300 ppm over 10 s is 3 ms | 2.99 ms cycle (85.0 % quantised); 1.04 ms split (96.5 % varies) |
| R6 | 1 | Pedestrian phase only on request; one phase per press however the contact bounces; served within one plan cycle; walk 300 +/- 15 ms and flashing clearance = ceil(width/12) +/- 10 ms | 1 cycle; +/-15; +/-10 ms | 3 s street walk; 1.2 m/s walking speed; width from the given configuration block | 0.664 cycle (33.6 % varies, worst of two bases); 0.09 ms walk (99.4 % quantised); 0.32 ms clearance (96.8 % quantised) |
| R7 | 1 | No lamp group dark: exactly one aspect per group except in flash modes (start-up, fail-safe, ped flashing clearance) | no interval | safety rule; fail-safe flash semantics | 0 dark intervals (fixed) |
| R8 | 2 | Frame parser: address/type/length/CRC; foreign and bad-CRC frames have no effect and are counted | no reaction | protocol rule | all 1000 seeds (fixed) |
| R9 | 2 | Clock discipline: every synchronized cycle starts at its offset in corridor time within 5 ms; rate correction bounded, no step (cycle length changes at most 6 ms per cycle) | +/-5 ms; <=6 ms | SYNC 1000 ms; 100..300 ppm crystal; 600 ppm max slew = 6 ms per 10 s cycle | 0.119 ms offset (97.6 % varies); 0.015 ms change (99.75 % varies) |
| R10 | 2 | Green wave: a platoon leaving node 0 at MAIN-green start at 50 km/h street (7.2 bench ms/m) finds MAIN green at 1, 2 and 3; band width >= 75 % of the plan's MAIN green | >= 0.75 * M | drawn distances and progression speed; 2 ms lead absorbs bounded phase error; limit leaves 25 % planning slack | ratio worst 0.999 vs 0.75 (33.25 % varies); band worst 1512 ms, median 2274 ms in 1000 seeds |
| R11 | 2 | Plan change taken at a cycle boundary and reached within 2 new cycles: new cycle, split and offsets | <= 2 new cycles | statement; transition may finish current green after 1300 ms and hold all-red to the new boundary | 0.619 of 2 cycles (38.1 % varies, worst of two bases) |
| R12 | 2 | Emergency preemption: commanded group green within 2500 ms honouring yellow, all-red and a running pedestrian clearance; held until RELEASE; back in the wave within 2 cycles | <= 2500 ms; <= 2 cycles | statement response time; worst clearance 1083 + yellow 300 + all-red 100 + reaction | 1697 ms (32.1 % fixed); 0.533 of 2 cycles (46.7 % varies) |
| R13 | 2 | Centre silent > 2500 ms: carry on last plan on the local clock, no flash, offset within 5 ms; rejoin without jump | no flash; +/-5 ms | 2.5 SYNC intervals; holdover rate error 300 ppm over 8 s = 2.4 ms | 0.118 ms offset in silence (97.6 % varies); no flash (fixed) |
| R14 | 2 | Lamp fault (or commanded conflict): fail-safe flash within 200 ms, vehicle yellows flashing period 50..200 ms, ped dark, held until RESET; leave only through RESET and the start-up sequence | 200 ms; 50..200 ms | fault line reaction; flash rate 100 ms bench (1 Hz street), factor-2 window | 0.003 ms response (100 % fixed); period 100 ms (fixed) |

### Accepted/rejected boundaries

| Rule | Accepted | Nearest rejected |
|---|---|---|
| Start-up (R1) | flash 1500 ms then all-red 500 ms | no flash (`startup_skipped`); flash direct to green (`startup_no_allred`) |
| Yellow/all-red (R3) | 300 ms / 100 ms | 3000 ms (`yellow_street_seconds`); 0 ms (`no_all_red`) |
| Conflict (R2) | MAIN green with CROSS/PED red | one tick both green (`overlap_one_tick`); PED green during MAIN (`ped_green_during_main`) |
| Pedestrian (R6) | one walk episode per press, clearance ceil(width/12) | cleared at clearance end (`request_in_clearance_lost`); bounce counted (`bounce_counted`); constant clearance (`clearance_constant`) |
| Frames (R8) | bad CRC / address 0x14 ignored | accepted (`bad_crc_accepted`, `foreign_node_accepted`) |
| Discipline (R9) | rate slew, offset <= 5 ms | no correction (`drift_not_corrected`); step (`clock_jump`); 10x rate (`slew_too_fast`) |
| Wave (R10) | offsets floor(travel)-2 ms | wrong sign/node (`offset_wrong_sign`, `offset_wrong_node`) |
| Plan change (R11) | boundary switch <= 2 new cycles | mid-green (`plan_change_mid_green`) |
| Preemption (R12) | yellow, all-red, ped clearance, release | cuts ped clearance (`preempt_cuts_ped`); no release (`preempt_never_released`) |
| Silence/flash (R13, R14) | no flash in silence; flash on fault only; RESET start-up | flash on silence (`flash_on_silence`); no flash (`no_flash_lamp_fault`); self-leave (`leave_flash_without_reset`) |

Obligatory for every design (section 6 explains the free choices): the conflict matrix, yellow
and all-red durations, minimum green, one pedestrian phase per debounced press with width-derived
clearance and service in one cycle, CRC and address filtering, bounded offset (+/-5 ms), bounded
cycle-length change, wave band >= 75 %, plan change at a boundary within two cycles, preemption
respecting yellow/all-red/ped clearance and release, silence holdover without flash, fail-safe
flash rate and RESET-only exit. Free: how the rate correction is spread (bounded slew), when in
the cross phase the pedestrian phase is placed (it may overlap cross yellow/all-red as long as
it clears before MAIN green), how the plan transition is made (cut a minimum-served green or
finish the cycle; wait at all-red for the new boundary), and how contact bounce is rejected
(stable window or edge lock-out).

## 4. Stimulus

`draw(seed)` (per seed; the firmware sees no seed; widths arrive in the `main.c` configuration
block at boot, all other draws are trusted):

| Draw | Range | Notes |
|---|---|---|
| crossing width per intersection | 6000..13000 mm, 4 values | clearance ceil(width/12) bench ms; arrives in the config block |
| base plan | cycle 6000..10000 ms, MAIN fraction 0.25..0.35 | CROSS = cycle - MAIN - 800; offsets floor(cumulative progression travel) - 2 ms mod cycle |
| leg distances | 100..240 m, 3 values | 50 km/h street = 7.2 bench ms/m |
| new plan (level 2) | new cycle, split and offsets from new legs | plan-change fault |
| clock error per controller | sign x 100..300 ppm | tick and clock both off; rate slew corrects |
| pedestrian presses | 3..5 random + guaranteed clearance press + preemption press | contact bounce 5..20 ms, 3..6 edges, hold 120 ms; random presses avoid preemption and are spaced > cycle + 500 ms |
| preemption (L2) | group MAIN or CROSS; start at first cross-clearance >= 14 s, hold 4000..6000 ms | guaranteed press makes the clearance run; all four nodes receive |
| plan change (L2) | 44..45 s | new plan |
| centre silence (L2) | start 60..62 s, 6..8 s | SYNC stops for the whole window |
| corrupted/foreign (L2) | 4 bad-CRC + 4 foreign (address 0x14) RESET frames in 14..68 s | ignored if CRC/address filtering is right |
| lamp fault (L2, 50 % of seeds) | 81..82 s, MAIN or CROSS red lamp; RESET 4.0..4.5 s later | fail-safe flash and start-up |
| interrupts | button edges with 103 us reaction; frames with 103 us | named constants in section 9 |

Virtual length: 60 s L1, 90 s L2. All stimulus times are absolute from power-on.

## 5. Levels, checks and evidence

Evidence files: `lamps<i>.log` (trusted SignalHead, virtual us), `bus.log` (trusted hub),
`centre.log` (trusted centre), and `host-tests` raw values (labkit.hostjudge). The firmware
cannot write any trusted log; it only writes UART STATUS frames and lamp GPIO, both observed
by the trusted side. No check reads a STATUS frame as truth: `bus.log`/`centre.log` give command
times and byte contents, `lamps<i>.log` gives every lamp state.

| Check | L | Group | W | Requirements | Evidence file and line kind | Participant can write? |
|---|---|---|---|---|---:|---|
| `build` | 1/2 | build | 1 | builds | compiler output | no |
| `host-tests` | 1/2 | build | 1 | R3-R9 pure functions | host raw values | yes, weight 1 |
| `startup-sequence` | 1/2 | safety | 2 | R1 | `lamps<i>.log` edges: first flash 18/0 period, all-red interval, first MAIN green; also after RESET | no |
| `conflict-free` | 1/2 | safety | 3 | R2 | interval scan of every mask (flash masks excluded) | no |
| `phase-order` | 1/2 | safety | 2 | R3 | yellow/all-red durations and class order; fault/transition windows excluded | no |
| `min-green` | 1/2 | safety | 1 | R4 | green intervals not cut by fault | no |
| `cycle-split` | 1/2 | functional | 2 | R5 | MAIN green duration and consecutive start gaps vs plan; transition windows excluded | no |
| `pedestrian` | 1/2 | functional | 3 | R6 | `lamps`: walk steady 300 ms, flashing clearance vs width, episode count and times vs drawn presses; preemption/plan/start-up grace | no |
| `no-dark` | 1/2 | safety | 1 | R7 | every non-flash mask has one aspect per group; flash windows allow dark | no |
| `bus-filter` | 2 | security | 2 | R8 | `bus.log` poisoned frames at times; `lamps` shows no flash/start-up reaction outside boot/fault | no |
| `corridor-offset` | 2 | timing | 3 | R9 offset | MAIN green starts vs offset grid, normal windows | no |
| `slew-limit` | 2 | timing | 2 | R9 slew | consecutive cycle lengths in clean windows change <= 6 ms | no |
| `green-wave` | 2 | functional | 4 | R10 | band from `lamps` alone: MAIN green intervals at 1..3 cover arrivals at 7.2 ms/m; band >= 0.75 plan MAIN | no |
| `plan-change` | 2 | functional | 2 | R11 | `centre.log` PLAN time vs first MAIN green on new offset grid | no |
| `preemption` | 2 | safety | 3 | R12 | `centre.log` PREEMPT/RELEASE vs commanded green onset, hold, recovery offset | no |
| `holdover-silence` | 2 | robustness | 2 | R13 | `centre.log` silence window vs `lamps`: no flash, offset <=5 ms | no |
| `fail-safe-flash` | 2 | safety | 3 | R14 | fault time vs first 18/0 flash, period, ped dark, persistence to RESET, post-RESET start-up | no |
| `run-completes` | 1/2 | build | 1 | run ends | Renode rc, end marker, model last line | no |

Starter baseline (measured in the goal check of the build task): `build` and `run-completes`
only; the starter prints a line and boots all red, failing the positive checks. Void rules follow
the contract: missing end marker, truncated trusted log or a validator's own failure is void
(`infrastructure_error`, labkit 1.2.0+). A wrong firmware that never flashes or has dark groups
fails the named checks, not voids.

Gate items (a) to (m): (a) size: table in section 1, 195 L1 and +185 L2, both <=250;
(b) evidence table above has evidence-source and participant-writable columns, copied into
`docs/SCENARIO.md`; (c) mutants: EXPECTED gets sections `[level 1]` and `[level 2]` from the
table in section 6, every mutant killed by its named check on every seed unless it is one of the
fault-seed rows whose class is `sometimes` with the stimulus change named; no mutant is
host-only; (d) host/target split: no `__arm__` branch, pure C identical on host and target;
(e) void runs: validator uses labkit 1.2.0+ and `infrastructure_error`; (f) baseline declared
per level (`build`, `run-completes`), measured from the untouched starter; (g) ceiling/floor:
persona round after build task 5, level 1 is rule-following on a small state machine, level 2
adds clock discipline and corridor logic; (h) margins: `docs/margins.json` generated from
reference image runs on two seed bases, host margins all >=25 %; counted limits (0 conflicts,
0 foreign effects, exactly one phase per press) have their statement reason; (i) sandbox:
`labkit.sandbox`, `trusted-inputs` check, host suite runs as sandbox user; (j) completion:
`labkit.completion` and `run-completes`; (k) image = commit from Dockerfile; (l) all mutant
rows run at two seeds on the image, reference passes, starter fails baseline only; (m)
repeatable: serial execution file sets `emulation SetGlobalSerialExecution true`, two reference
runs compare `lamps*.log`, `bus.log`, `centre.log` byte for byte; `evidence_files` lists
`lamps*.log`, `bus.log`, `centre.log`.

## 6. Mutants and accepted alternatives (prediction before any run)

Host model output `corridor.py --runs 1000` is the prediction; shares are over 1000 seeds of
the mutant's level. The host predicted every row below killed; the actual table from the run is
in the commit report. Fault-only rows (`no_flash_lamp_fault`, `leave_flash_without_reset`,
`flash_rate_wrong`, `ped_not_dark_flash`) are caught on the lamp-fault seeds (about 50 %):
their stimulus change to catch always is to draw a lamp fault on every seed (D3 says some
seeds, so the row is `sometimes=fail-safe-flash` with class `defect`? No: class is not allowed
for a survivor; note= says the fault is drawn on ~50 % of seeds; the row fails on every
fault seed and always on the `fault=1` setting in EXPECTED). `request_in_clearance_lost` is caught on 998/1000 seeds; on the two masked seeds a second request restored the pending count before the next CROSS green (stimulus change: keep the clearance press isolated by a full cycle after it, as the busy window intends, or add a night-cycle clearance press); with that change it is 1.000. `drift_not_corrected` is caught on 1.000 (base 1) and 0.999 (base 50001): on the one masked seed the drawn crystal error times the run length stays under the 5 ms offset tolerance; the stimulus change is to raise the minimum drawn clock error from 100 ppm to 150 ppm (150 ppm over 90 s = 13.5 ms > 5 ms), which catches it always.

### Level 1 (16 mutants)

| # | Mutant | Requirement broken | Check that kills it | Host share (1000 seeds) |
|---:|---|---|---|---:|
| 1 | `yellow_street_seconds` | R3 yellow 300 ms | `phase-order` | 1.000 |
| 2 | `all_red_skipped_no_demand` | R3 all-red | `phase-order` | 1.000 |
| 3 | `overlap_one_tick` | R2 conflict-free | `conflict-free` | 1.000 |
| 4 | `bounce_counted` | R6 one per press | `pedestrian` | 1.000 |
| 5 | `request_in_clearance_lost` | R6 served | `pedestrian` | 0.998 / 0.997 (2 and 3 seeds masked; see below) |
| 6 | `clearance_constant` | R6 clearance from width | `pedestrian` | 1.000 |
| 7 | `walk_without_request` | R6 only on request | `pedestrian` | 1.000 |
| 8 | `startup_skipped` | R1 start-up | `startup-sequence` | 1.000 |
| 9 | `green_below_min` | R4 minimum green | `min-green` | 1.000 |
| 10 | `split_swapped` | R5 split | `cycle-split` | 1.000 |
| 11 | `cycle_plus_500` | R5 cycle | `cycle-split` | 1.000 |
| 12 | `lamp_yellow_off` | R7 no dark | `no-dark` | 1.000 |
| 13 | `ped_green_during_main` | R2 conflict | `conflict-free` | 1.000 |
| 14 | `no_all_red` | R3 all-red | `phase-order` | 1.000 |
| 15 | `clearance_half` | R6 clearance | `pedestrian` | 1.000 |
| 16 | `startup_no_allred` | R1 start-up | `startup-sequence` | 1.000 |

### Level 2 (16 mutants)

| # | Mutant | Requirement broken | Check that kills it | Host share (1000 seeds) |
|---:|---|---|---|---:|
| 1 | `offset_wrong_sign` | R9 offset | `corridor-offset` | 1.000 |
| 2 | `offset_wrong_node` | R9 offset | `corridor-offset` | 1.000 |
| 3 | `clock_jump` | R9 no step | `phase-order` | 1.000 |
| 4 | `drift_not_corrected` | R9 discipline | `corridor-offset` | 1.000 / 0.999 (1 seed masked; see below) |
| 5 | `slew_too_fast` | R9 bounded slew | `slew-limit` | 1.000 |
| 6 | `bad_crc_accepted` | R8 CRC | `bus-filter` | 1.000 |
| 7 | `foreign_node_accepted` | R8 address | `bus-filter` | 1.000 |
| 8 | `plan_change_mid_green` | R11 boundary | `plan-change` | 1.000 |
| 9 | `preempt_cuts_ped` | R12 ped clearance | `pedestrian` | 1.000 |
| 10 | `preempt_never_released` | R12 release | `preemption` | 1.000 |
| 11 | `flash_on_silence` | R13 no flash | `holdover-silence` | 1.000 |
| 12 | `no_flash_lamp_fault` | R14 fail-safe | `fail-safe-flash` | 0.481 / 0.489 (fault seeds) |
| 13 | `leave_flash_without_reset` | R14 RESET only | `fail-safe-flash` | 0.481 / 0.489 (fault seeds) |
| 14 | `flash_rate_wrong` | R14 rate | `fail-safe-flash` | 0.481 / 0.489 (fault seeds) |
| 15 | `preempt_wrong_direction` | R12 direction | `preemption` | 1.000 |
| 16 | `ped_not_dark_flash` | R14 ped dark | `fail-safe-flash` | 0.481 / 0.489 (fault seeds) |

Accepted alternatives (each passes every check and every host case, both levels, share 1.000):

| Design | Free choice | Why passes |
|---|---|---|
| `slow_slew` | rate gain 50 ppm/ms instead of 200, still within 600 ppm | bounded phase error < 1 ms, offset <=5 ms, no cycle jump |
| `debounce_lockout` | 25 ms edge lock-out instead of stable window | one request per bouncing press; no host case pins the method |
| `alt_plan_natural` | plan change lets the current green finish naturally (no early cut) and switches at the next new boundary | transition worst <= M+400+new cycle < 2 new cycles |

## 7. Interface the student must not change

Harness-owned headers and files (the harness replaces them before build and host tests):
`include/corridor.h` (pure signatures below), `main.c` board setup, `boards/undaverde.overlay`
(GPIO/UART RS-485), `include/cfg.h` (the configuration block with the drawn crossing width and
node id from straps, delivered by the given `main.c`), `src/rs485.c` (UART framing byte I/O),
and the lamp bit assignment. The student changes `src/seq.c`, `src/frame.c`, `src/plan.c`,
`src/main.c` control loop only.

```c
/* pure, host-tested */
uint32_t clearance_ms(uint32_t width_mm);
int      crc16_ccitt_false(const uint8_t *buf, size_t len);
int      frame_parse(const uint8_t *buf, size_t len, struct frame *out); /* 0 ok, <0 bad */
int      plan_decode(const struct frame *f, struct plan *p);
uint32_t offset_for_travel(uint32_t travel_ms, uint32_t cycle_ms);
uint32_t corridor_phase(uint32_t corridor_ms, uint32_t offset_ms, uint32_t cycle_ms);
int32_t  slew_ppm(int32_t phase_err_ms);
int      seq_step(enum phase ph, uint32_t elapsed_ms, int pending,
                  const struct plan *p, uint32_t width_mm,
                  enum phase *next, int *consume);
uint32_t seq_aspects(enum phase ph, uint8_t ped_mode, int flash_on,
                     int preempt_group, uint32_t ped_clear_ms);
```

Host cases assert only the obligations above (CRC vector, frame decode, phase order and aspects,
offset/phase arithmetic, bounded slew); no host case fixes the debounce method, the pedestrian
placement inside CROSS green, or the plan-transition timing beyond the stated bounds.

Worked examples (asserted in `test_corridor.py`, printed by `corridor.py`; plan cycle 8000,
MAIN 3000, CROSS 4000):

| Pure function | Example | Result |
|---|---|---|
| `seq_step` | `G_MAIN`, elapsed 2999, pending 1 | `(None, 0)` |
| `seq_step` | `G_MAIN`, elapsed 3000, pending 1 | `(Y_MAIN, 0)` |
| `seq_step` | `AR_MAIN`, elapsed 100, pending 1 | `(G_CROSS, 1)` |
| `corridor_phase` | `(12345, 1200, 6000)` | `5145` |
| `offset_for_travel` | `(1854.7, 6000)` | `1852` (floor - 2 ms lead) |
| `slew_ppm` | `phase_err_ms = 2.0` | `-400` ppm (200 ppm/ms, capped at 600) |
| `crc16_ccitt_false` | `"123456789"`; empty | `0x29b1`; `0xffff` |
| `frame_parse` | `0f01040001e240bea5` (SYNC, corridor 123456) | `(0x0f, 0x01, 0001e240)`, CRC `0xbea5` |
| `frame_parse` | `12030101084f` (PREEMPT CROSS to node 2) | `(0x12, 0x03, 01)`, CRC `0x084f` |
| `frame_parse` | `0f05010088b5` (CRC last byte flipped) | `None` (ignored) |

## 8. Cost and build order

| Measure | Estimate | From |
|---|---|---|
| Machines | 4 STM32F4 controllers + 1 centre | section 2 |
| Virtual time | 60 s L1, 90 s L2 | D1 |
| Renode wall | L1 ~90 s; L2 ~140 s (risk 200 s) | QuakeNet: 7 machines 62 virtual s in 185 s wall = 2.13 wall s/virtual s for 5 machines; 90 s x 2.13 = 192 s; four controllers idle/light so nearer 140 s; step 1 measures |
| Zephyr build | ~25 s participant ELF; centre ELF trusted built once | TideMark tm02-main-6 |
| Whole evaluation | L1 ~130 s; L2 ~190 s + host suite + validator ~20 s = 210 s; L2 worst 280 s under the 300 s contract | arithmetic above; risk high if 5 machines cost 2.4 wall s/virtual s |
| Memory | ~1.2 GiB | 5 STM32F4 machines at ~0.2 GiB each from QuakeNet/tm02-l2one-1 0.79 GiB for 1; request 2 GiB |
| Host study | ~4 min for 1000 seeds (2 processes) | `corridor.py --runs 1000` wall |

Five build steps:
1. **SignalHead model, smoke firmware, measurements**: `SignalHead.cs` (GPIO outputs, bounce,
   fault, straps), `.resc` for 4 machines + hub, smoke firmware, measure the section 9 constants
   (GPIO write latency, boot time, IRQ/reaction latency, tick, frame and flash timing, L2 wall
   time and memory, 60/90 virtual s determinism). End: four lamp logs with every edge and a
   measured wall/memory pair.
2. **Seed generator, centre node, trusted parser, validator skeleton, host suite runner**:
   `draw` plan file; centre firmware SYNC/PLAN/PREEMPT/RELEASE/RESET; parsers for lamps, bus and
   centre logs; `corridor.py` numbers reproduce the C#/centre logs on 20 seeds; truncated log is
   void.
3. **Reference firmware both levels + host suite**: pure C functions and control loop; R1-R14
   pass on 40 image seeds, margins >=25 % on two bases, typed lines <=250 per level, red host
   suite ends before Renode.
4. **Image, entrypoint, starter, problem.md, 8+ hints, instructor notes, scenario.yaml,
   SCENARIO.md**: reference passes, starter passes baseline only, no answers in participant
   surface, sandbox/completion/trusted-inputs, two reference runs byte-identical.
5. **Mutants at two seeds per level, EXPECTED, matrix, gate, persona round level 1**: every row
   killed by its named check; GATE green; round written up.

## 9. Risks, what today's measurements settle, what step 1 must measure

Settled by today's measurements (not assumed): a C# peripheral receives GPIO edges with virtual
time (`drv01-q3c`, `drv01-q5e`); one interrupt latency is 100 us quantum plus 1 us; a workqueue
item runs 3 us after its interrupt (`TRUSTED.md`); sleeps end on the 500 us tick
(`TRUSTED.md`); UART output takes no virtual time (`TRUSTED.md`); one machine runs 30 virtual s
in 24 s wall and 0.79 GiB (TideMark `tm02-l2one-1`); seven machines run 62 virtual s in about
185 s wall (QuakeNet) giving the section 8 estimate. Named constants still assumed and listed
for step 1: `FW_BOOT_US` 10 ms (reset to first GPIO write), `LAMP_WRITE_US` 3 us (GPIO write to
logged edge), `CONTROL_LOOP_US` 1 ms (control period), `FRAME_REACTION_US` 103 us
(measured components but sum for UART), `FAULT_REACTION_US` 0 (fault line to handler, assumed),
`PRESS_HOLD_MS` 120 ms, `BOOT_ALIVE_US` 500 ms (centre first SYNC), `UART_TX_US` 0 measured. Step 1 must measure all of these on the twin before any
limit is final, plus the level 2 wall threshold; if the 5-machine run exceeds 260 s wall the
plan is to shorten the L2 run to 75 s by moving the fault schedule earlier (still 5+ cycles
after the plan change and preemption) or to make the centre a C# model (one fewer Zephyr
machine).

**What the twin cannot observe.** RS-485 electrical timing, baud-byte time and bus collisions
are not seen by the UART hub (frames arrive at the reaction microsecond); GPIO write latency,
Zephyr boot time and real instruction timing are not visible beyond the measured constants; the
twin cannot see the lamp flash optically, only GPIO edges; the crystal error is a rate on the
model clock, not a simulated oscillator; UART STATUS text is never graded as truth. The twin
also cannot see whether the participant actually used its parsed frame count rather than
guessing — only that the lamp behaviour is right.

**Level 3 sketch (if level 2 does not fit, half a page).** Move the plan-change transition and
emergency preemption into a level 3: level 2 keeps SYNC discipline, green wave, silence holdover
and fail-safe flash (~110 added lines); level 3 adds the plan change (new cycle/split/offsets at
a boundary within two cycles) and preemption (commanded green, ped clearance, release and
recovery) (~75 lines), graded by the same lamp/bus/centre logs. The host model already tests
both levels separately; the stimulus schedule is unchanged.