# UndaVerde: a green wave on a four-intersection boulevard (design spec)

> **27 Dec, after uv11 (reviewer): three levels.** The one-piece level 2 reference passes 20 of 20 seeds on the twin
> (smallest margin 29.9 %) but adds 301 typed lines by the gate's count (comments included; 246 without), over 250. The
> "Level 3 sketch" of section 9 is carried out (uv12): level 2 = R8, R9, R10, R13, R14 with a centre that sends no PLAN,
> PREEMPT or RELEASE; level 3 = R11 and R12 on top and is exactly the level 2 of this text. One seed an evaluation at
> levels 2 and 3 (two take 290 s of 300). STATUS frames are asked of nobody.
>
> **27 Dec, after uv12 (reviewer): the split is done.** Runs are 60, 65 and 90 virtual s at levels 1, 2, 3; typed lines
> 157, 179 and 89; level 2 on the twin 20 of 20 (smallest margin 33.2 %), level 3 is the old level 2 byte for byte.
> Seeds an evaluation: 2, 2, 1. `clock_jump` is killed by `slew-limit` (approved). `preemption` now counts a green that
> ends in the command's own microsecond; `fail-safe-flash` bounds every on and off stretch. The rows this text needs
> are in the scenario tree's `docs/SPEC-DELTA-uv12.md` and are carried in when the images exist.
>
> **27 Dec, after uv13 (reviewer).** Graders, starters, statements, hints and images exist for three levels (`uv13-l1..3`;
> typed lines from starter to reference 157, 172, 86). **Changed by the reviewer, being carried out as uv14:** seeds an
> evaluation are 2, 1, 1 (two runs at level 2's budget do not fit 290 s); the processor budget of a run is a constant
> per level (level 2 160 s, level 3 210 s, level 1 the largest that fits two runs) and is the only thing that fails
> `run-completes`; a wall limit, an emulator crash or a slow build voids. The judged images will be `uv14-l1..3`.
>
> **27 Dec, after uv14 (reviewer).** Matrices at two seeds: 20, 15 and 6 mutants, each failed by its named check at both
> seeds; references 20 of 20 seeds a level, smallest margins 37.4, 33.2, 29.9 %. uv14 also measured that processor
> seconds rise by a fifth on a loaded node, so, being carried out as uv15: one seed an evaluation at every level,
> budgets 200, 200, 250 s, and a run stopped at its budget fails only when it had reached less than half of its
> virtual time (else void). The judged images will be `uv15-l1..3`.
>
> **27 Dec: the host model moved.** `corridor.py` and its tests now live in the scenario tree
> (`undaverde/scenario`, `trusted/model/`); the copies beside this file are those of hub commit `959220b9` and no longer change.
> Decided after the first twin runs (uv06), being carried out as uv07; the numbers of sections 3 to 6 follow when it reports:
> (1) an absent event that the firmware owes is a FAIL, only an absent trusted event is void, and `conflict-free`,
> `bus-filter`, `holdover-silence` get a positive condition (a dead firmware passed them); (2) two contact edges of one press
> are at least 1000 us apart (the twin's quantum is 400 us and edges inside one quantum merge); (3) `bus.log` holds the
> centre's frames only; (4) the centre is the C# model, four machines, quantum 400 us; the SysTick reload a grader expects is 83999.
> uv07 carried out (1) to (3) at `71f13bf8`: reference 1000 of 1000 on both bases and levels, no margin moved, all 32 mutants
> caught by their named check on every seed, the three alternatives pass; ten rows gained collateral checks. **The void audit
> of section 5 below is superseded** by the table in the scenario's `docs/TRUSTED.md` (check, trusted events, firmware events);
> section 4's "3..6 edges" are edge lists of 3, 5 or 7 entries. Still to carry out: `conflict-free` asks for a MAIN and a CROSS
> green from EACH controller (uv07 took them from any); file ownership: the student's loop is `src/control.c`, `main.c` is the harness's.
> **uv08 (level 1 reference in C, `3ab0e169`):** 20 of 20 seeds pass on the twin on all four controllers, 354 of 354 presses served,
> every margin within 2 points of the host model's (tightest: walk delay, 46.5 %). Decided from it, carried out as uv09:
> (5) interrupt inputs are PC8 (button) and PC9 (fault): this Renode does not select the port of an EXTI line, so an input on a
> pin number a lamp uses is raised by the lamp and masked while it is lit; (6) `src/frame.c` is level 2's work (level 1 was 245 of
> 250 lines with it; its students are `seq.c`, `plan.c`, `control.c`), so the level 2 table of section 1 gains its 52 lines and
> its size is checked when the level 2 reference exists; (7) the configuration block's plan carries `cross_ms`; (8) a changed SysTick
> reload fails `run-completes`; (9) section 7's "no case fixes the pedestrian placement" means a request that arrives DURING
> CROSS green: a request pending at CROSS entry is taken there (the `AR_MAIN` example); that example's plan should read CROSS 4200.
>
> **27 Dec, after uv15 (reviewer).** Carried out: one drawn seed per evaluation at every level, processor budgets
> 200, 200, 250 s, and the pace rule (a run stopped at its budget fails only under half of its planned virtual
> time, otherwise the evaluation is void). Images of record `uv15-l1..3`; every evidence file of uv14's runs came
> out byte-equal, margins unchanged (37.4, 33.2, 29.9 %). Known limit: a firmware that never sleeps but reaches
> half of the plan is void every time, with a text that says why; `spin` reached 17.9 to 22.6 of 60 s at level 1.
> R9 now asks only what the logs show ("the length of your cycle changes by at most 6 ms").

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
   despite a drawn 150..300 ppm crystal error, and bounded holdover when the centre is silent;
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
| R5 | 1 | Local cycle 6000..10000 ms within 20 ms and MAIN split within 30 ms of the plan | +/-20 ms; +/-30 ms | drawn plan; clock error 300 ppm over 10 s is 3 ms | 3.00 ms cycle (85.0 % quantised); 1.03 ms split (96.6 % varies) |
| R6 | 1 | Pedestrian phase only on request; one phase per press however the contact bounces; served within one plan cycle; walk 300 +/- 15 ms and flashing clearance = ceil(width/12) +/- 10 ms | 1 cycle; +/-15; +/-10 ms | 3 s street walk; 1.2 m/s walking speed; width from the given configuration block | 0.666 cycle (33.4 % varies, worst of two bases); 0.09 ms walk (99.4 % quantised); 0.33 ms clearance (96.8 % quantised) |
| R7 | 1 | No lamp group dark: exactly one aspect per group except in flash modes (start-up, fail-safe, ped flashing clearance) | no interval | safety rule; fail-safe flash semantics | 0 dark intervals (fixed) |
| R8 | 2 | Frame parser: address/type/length/CRC; foreign and bad-CRC frames have no effect and are counted | no reaction | protocol rule | all 1000 seeds (fixed) |
| R9 | 2 | Clock discipline: every synchronized cycle starts at its offset in corridor time within 5 ms; rate correction bounded, no step (cycle length changes at most 6 ms per cycle) | +/-5 ms; <=6 ms | SYNC 1000 ms; 150..300 ppm crystal; 600 ppm max slew = 6 ms per 10 s cycle | 0.119 ms offset (97.6 % varies); 0.014 ms change (99.77 % varies) |
| R10 | 2 | Green wave: a platoon leaving node 0 at MAIN-green start at 50 km/h street (7.2 bench ms/m) finds MAIN green at 1, 2 and 3; band width >= 75 % of the plan's MAIN green | >= 0.75 * M | drawn distances and progression speed; 2 ms lead absorbs bounded phase error; limit leaves 25 % planning slack | ratio worst 0.999 vs 0.75 (33.25 % varies); band worst 1512 ms, median 2270 ms in 1000 seeds |
| R11 | 2 | Plan change taken at a cycle boundary and reached within 2 new cycles: new cycle, split and offsets | <= 2 new cycles | statement; transition may finish current green after 1300 ms and hold all-red to the new boundary | 0.623 of 2 cycles (37.7 % varies, worst of two bases) |
| R12 | 2 | Emergency preemption: commanded group green within 2500 ms honouring yellow, all-red and a running pedestrian clearance; held until RELEASE; back in the wave within 2 cycles | <= 2500 ms; <= 2 cycles | statement response time; worst clearance 1083 + yellow 300 + all-red 100 + reaction | 1776 ms (29.0 % fixed, worst of two bases); 0.533 of 2 cycles (46.7 % varies) |
| R13 | 2 | Centre silent > 2500 ms: carry on last plan on the local clock, no flash, offset within 5 ms; rejoin without jump | no flash; +/-5 ms | 2.5 SYNC intervals; holdover rate error 300 ppm over 8 s = 2.4 ms | 0.119 ms offset in silence (97.6 % varies); no flash (fixed) |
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
| clock error per controller | sign x 150..300 ppm | tick and clock both off; rate slew corrects |
| pedestrian presses | 3..5 random + guaranteed setup press + guaranteed clearance press | contact bounce 5..20 ms, 3..6 edges, hold 120 ms; random presses spaced > cycle + 500 ms; the clearance press is kept alone: no random press of that intersection in [t_lost - cycle - 1, t_lost + cycle + 1] where t_lost = cross_start + 300 ms + ceil(width/12)/2; the setup press is at cross_start - 250 ms and is the only other press within one full cycle of t_lost (it starts the walk whose clearance t_lost lands in); random presses also avoid [t_setup - cycle - 1, t_setup + cycle + 1] and the preemption window; on node k the setup press is the preemption press and preempt_t = t_lost |
| preemption (L2) | group MAIN or CROSS; start at first cross-clearance >= 14 s, hold 4000..6000 ms | setup press makes the clearance run; all four nodes receive; node k preempt_t = t_lost |
| plan change (L2) | 44..45 s | new plan |
| centre silence (L2) | start 60..62 s, 6..8 s | SYNC stops for the whole window |
| corrupted/foreign (L2) | 4 bad-CRC + 4 foreign (address 0x14) RESET frames in 14..68 s | ignored if CRC/address filtering is right |
| lamp fault (L2, every seed) | 81..82 s, MAIN or CROSS red lamp; RESET 4.0..4.5 s later | fail-safe flash and start-up |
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

**Void audit (uv02).** Every event-dependent check returns void when its event is absent from
the trusted logs; `evaluate` records `metrics["_void"]`, `verdict` is `void` when no check failed
and at least one check is void, and `corridor.py` exits 3 when a reference seed is void. Before
this audit 13 of the 15 event-dependent checks could return pass when the event was absent from
the logs (`conflict-free`, `phase-order`, `min-green`, `cycle-split`, `pedestrian`, `no-dark`,
`bus-filter`, `corridor-offset`, `slew-limit`, `plan-change`, `preemption`, `holdover-silence`,
`fail-safe-flash`; only `startup-sequence` failed on an empty log and `green-wave` failed when no
wave candidate was present, and the bus/centre/io log checks did not read those logs at all);
after it 0 can. The stimulus guarantees every event on every seed; the table gives the draw. `build`,
`host-tests` and `run-completes` are judge/build checks, not event checks.

| Check | Event it needs | Guaranteed by which draw |
|---|---|---|
| `startup-sequence` | boot lamp interval; L2 post-RESET start-up | SignalHead logs the initial all-red at power-on every seed; L2 `fault_t` 81..82 s and RESET 4.0..4.5 s every seed |
| `conflict-free` | at least one lamp-mask interval | SignalHead initial all-red every seed |
| `phase-order` | at least one vehicle green or yellow phase | start-up all-red -> MAIN green and local cycling every seed |
| `min-green` | at least one vehicle green interval | every seed cycles MAIN and CROSS after start-up |
| `cycle-split` | at least one complete MAIN green interval | every seed cycles MAIN after start-up |
| `pedestrian` | at least one press in the run | guaranteed clearance press (and setup press) every seed, plus 3..5 random |
| `no-dark` | at least one lamp-mask interval | SignalHead initial all-red every seed |
| `bus-filter` | at least one poisoned frame | 4 bad-CRC + 4 foreign RESET frames in `inject` 14..68 s every L2 seed |
| `corridor-offset` | SYNC frames and a MAIN green start >= 14 s outside transitions | SYNC every 1000 ms outside silence; cycling from start-up every L2 seed |
| `slew-limit` | SYNC frames and three clean MAIN starts in one plan after its first aligned start | first new-plan aligned start <= 45 + 1.238 x 10 = 57.4 s, fault >= 81 s, span of three starts 2 x cycle <= 20 s, every L2 seed |
| `green-wave` | SYNC frames and MAIN green at nodes 0..3 inside the run in clean segments | base segment 14..44 s and new-plan segment after alignment to fault 81 s every L2 seed |
| `plan-change` | PLAN entry in `centre.log` | centre schedules PLAN at `plan_change_t` 44..45 s every L2 seed |
| `preemption` | PREEMPT and RELEASE entries in `centre.log` | centre schedules PREEMPT at first cross-clearance >= 14 s and RELEASE 4000..6000 ms later every L2 seed |
| `holdover-silence` | a silent window: no SYNC inside, SYNC before and after | centre silence start 60..62 s, duration 6..8 s every L2 seed |
| `fail-safe-flash` | `FAULT_ASSERT` and `FAULT_CLEAR` in `io.log`, and RESET in `centre.log` | lamp fault 81..82 s and RESET 4.0..4.5 s later every L2 seed |

The 15 void tests are `test_void_startup_sequence_without_lamp_events`,
`test_void_conflict_free_without_lamp_events`, `test_void_phase_order_without_vehicle_phases`,
`test_void_min_green_without_green_intervals`, `test_void_cycle_split_without_main_green`,
`test_void_pedestrian_without_presses`, `test_void_no_dark_without_lamp_events`,
`test_void_bus_filter_without_poison_frames`, `test_void_corridor_offset_without_sync`,
`test_void_slew_limit_without_cycle_starts`, `test_void_green_wave_without_node0_main_green`,
`test_void_plan_change_without_plan_event`, `test_void_preemption_without_preempt_event`,
`test_void_holdover_silence_without_silence_event`, `test_void_fail_safe_flash_without_fault_event`
plus `test_void_makes_evaluation_void` (16 new tests, 29 total).

Gate items (a) to (m): (a) size: table in section 1, 195 L1 and +185 L2, both <=250;
(b) evidence table above has evidence-source and participant-writable columns, copied into
`docs/SCENARIO.md`; (c) mutants: EXPECTED gets sections `[level 1]` and `[level 2]` from the
table in section 6, every mutant killed by its named check on every seed (all 32 host rows 1.000 on both bases); no
mutant is host-only; (d) host/target split: no `__arm__` branch, pure C identical on host and target;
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
the mutant's level. The reviewer decisions of uv02 replaced the brief's "fault on some seeds":
the lamp fault is drawn on every level 2 seed (81..82 s, RESET 4.0..4.5 s later), the clear
factor is 1 (the guaranteed clearance press is isolated from random presses by one full cycle
and paired only with its single setup press), and the crystal error is sign x 150..300 ppm.
All 32 rows below are caught 1.000 on both seed bases (base 1 and base 50001; host report
`uv02`), so no EXPECTED row needs a `sometimes` class and a check that has nothing to judge is
void, never pass.

### Level 1 (16 mutants)

| # | Mutant | Requirement broken | Check that kills it | Host share (1000 seeds) |
|---:|---|---|---|---:|
| 1 | `yellow_street_seconds` | R3 yellow 300 ms | `phase-order` | 1.000 |
| 2 | `all_red_skipped_no_demand` | R3 all-red | `phase-order` | 1.000 |
| 3 | `overlap_one_tick` | R2 conflict-free | `conflict-free` | 1.000 |
| 4 | `bounce_counted` | R6 one per press | `pedestrian` | 1.000 |
| 5 | `request_in_clearance_lost` | R6 served | `pedestrian` | 1.000 |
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
| 4 | `drift_not_corrected` | R9 discipline | `corridor-offset` | 1.000 |
| 5 | `slew_too_fast` | R9 bounded slew | `slew-limit` | 1.000 |
| 6 | `bad_crc_accepted` | R8 CRC | `bus-filter` | 1.000 |
| 7 | `foreign_node_accepted` | R8 address | `bus-filter` | 1.000 |
| 8 | `plan_change_mid_green` | R11 boundary | `plan-change` | 1.000 |
| 9 | `preempt_cuts_ped` | R12 ped clearance | `pedestrian` | 1.000 |
| 10 | `preempt_never_released` | R12 release | `preemption` | 1.000 |
| 11 | `flash_on_silence` | R13 no flash | `holdover-silence` | 1.000 |
| 12 | `no_flash_lamp_fault` | R14 fail-safe | `fail-safe-flash` | 1.000 |
| 13 | `leave_flash_without_reset` | R14 RESET only | `fail-safe-flash` | 1.000 |
| 14 | `flash_rate_wrong` | R14 rate | `fail-safe-flash` | 1.000 |
| 15 | `preempt_wrong_direction` | R12 direction | `preemption` | 1.000 |
| 16 | `ped_not_dark_flash` | R14 ped dark | `fail-safe-flash` | 1.000 |

Accepted alternatives (each passes every check and every host case, both levels, share 1.000 on both bases):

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
| Host study | ~5 min for 1000 seeds on both bases plus 32 mutants and 3 alternatives (2 processes); 23 s per base margins | measured `corridor.py --runs 1000` wall 293.37 s, `--runs 1000 --first 50001` wall 268.31 s (uv02) |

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
`PRESS_HOLD_MS` 120 ms, `BOOT_ALIVE_US` 500 ms (centre first SYNC), `UART_TX_US` 0 measured.
Step 1 must measure all of these on the twin before any limit is final, plus the level 2 wall
threshold; if the 5-machine run exceeds 260 s wall the
plan is to shorten the L2 run to 75 s by moving the fault schedule earlier (still 5+ cycles
after the plan change and preemption) or to make the centre a C# model (one fewer Zephyr
machine).

**uv02 wall estimate.** The every-seed lamp fault and the extra setup press add one timed event
per seed, not virtual time, so the Renode wall estimate is unchanged: 5 machines x 90 virtual s
x 0.426 wall s per machine-virtual s = 192 s Renode + ~25 s build + ~20 s host/validator = ~237 s
(risk 280 s under the 300 s contract); step 1 measures it. The host study wall moved from
258.12 s to 293.37 s for both bases, 32 mutants and 3 alternatives (host python only).

**Smallest detectable drift (uv02).** The offset limit is 5 ms. The first judged corridor-offset
sample after start-up is at 14 s and the last before the fault is at 81..82 s, a judged window of
67..68 s: the smallest constant crystal error that exceeds 5 ms somewhere in that window is
5 ms / 67.5 s = 74 ppm (over the whole 90 s run it is 5 ms / 90 s = 55.6 ppm). The drawn range is
sign x 150..300 ppm, at least 2.0x the smallest detectable drift: at 150 ppm the displacement is
150e-6 x 67.5 s = 10.1 ms > 5 ms in the judged window and 13.5 ms over 90 s, so
`drift_not_corrected` is caught on every seed (host 1.000 on both bases); before uv02 the range
went down to 100 ppm (6.75 ms over 67.5 s), close enough that one seed stayed under 5 ms.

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