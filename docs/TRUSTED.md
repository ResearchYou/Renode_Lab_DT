# UndaVerde trusted side, build step 1 (uv03)

The trusted side is `trusted/renode/SignalHead.cs` (eight lamp outputs on `IGPIOReceiver`
inputs 0..7, button with contact bounce, fault line and two strap pins driven by GPIO
properties connected with `button -> gpioPortC@0 ...`), the smoke firmware
`trusted/smoke/fw` (mode 1 one-machine probe, mode 2 controller, mode 3 centre), the
script generator `trusted/tools/gen_resc.py`, the strict log parsers `trusted/tools/logparse.py`
and the measurement tool `trusted/tools/measure.py`.  `BusLogger.cs` is a passive UART
hub peer attempt; `CentreModel.cs` is the C# centre fallback for the four-controller run.
`uv03-main5` is the five-machine run; `uv03-quick1`/`uv03-quick2` are the corrected
one-machine probe (`MAIN_G` at 88 us) and the four-controller C# centre fallback.
The smoke firmware is not a solution.

Wiring A worked on the first probe (`PROBE wiring=A rc=0 lamp_lines=613 strap_id3=1`,
`WIRING_CHOSEN A` in `uv03-main4`): the named GPIO-property form of the board `.repl`
`Miscellaneous.Button @ gpioPortA -> gpioPortA@0` and TM24 `IRQ -> nvic@62`.  Straps
read correctly for all four ids (`SMOKE STRAPS id=0..3 raw=0..3 mode=2 at=0` in
`uv03-main5/five90a/console0..3.log`), button and fault edges arrive and set lamps.

## Measured constants (uv03)

| Constant | Assumed (`corridor.py`) | Measured min / median / max, n | Run id | Log line quoted |
|---|---:|---|---|---|
| `FW_BOOT_US` | 10 000 us | 88 / 88 / 88 us, n=2 (two pods) | `uv03-quick1`, `uv03-quick2` `one_fix` | `lamps0.log`: `88 MAIN_G 1` (first non-zero edge of the boot write) |
| `LAMP_WRITE_US` | 3 us | 0.048 / 0.494 / 0.494 us, n=20 | `uv03-quick1`, `uv03-quick2` `one_fix` | `console0.log`: `SMOKE LAMPWRITE i=1 cyc0=252925 cyc1=253102 at=1`; `lamps0.log`: `1506 MAIN_Y 1` (1506 - 252925/168 = 0.494 us) |
| `CONTROL_LOOP_US` | 1000 us | 999 / 1000 / 1000 us, n=10 001 diffs, jitter 1 us | `uv03-quick1`, `uv03-quick2` `one_fix` | `lamps0.log`: `408001 PED_R 0`, `409001 MAIN_G 0`, `410001 CROSS_R 0` (1 ms grid over 0.5..10.5 s) |
| `FRAME_REACTION_US` | 103 us | 0 / 0 / 1 us per node (nodes 0-2: 0/0/0 n=20; node 3: 1/1/1 n=20); Zephyr centre five-machine on the 100 us grid | `uv03-quick2` fallback90a/b; `uv03-main5` | `bus.log`: `2000000 centre 0f0201000d7f crc_ok=1`; `lamps0.log`: `2000000 PED_G 1`; `lamps3.log`: `2000001 PED_G 1` |
| `FAULT_REACTION_US` | 0 us | 1 / 1 / 1 us, n=20 | `uv03-quick1`, `uv03-quick2` `one_fix` | `io0.log`: `11050000 FAULT_ASSERT`; `lamps0.log`: `11050001 PED_G 1` |
| `PRESS_HOLD_MS` | 120 ms | 120 000 / 120 000 / 120 000 us, n=20 | `uv03-quick1`, `uv03-quick2` `one_fix` | `io0.log`: `11000000 BTN 1` ... `11120000 BTN 0` |
| `BOOT_ALIVE_US` | 500 000 us | 500 013 / 500 013 / 500 013 us, n=1 (all runs) | `uv03-main5` `five90a` | `bus.log`: `500013 centre 0f0104000001f42b2b crc_ok=1`; `centre.log`: `CENTRE SYNC n=0 at=500 cyc0=84001770 cyc1=84002213` |
| `UART_TX_US` | 0 us | 1.887 / 2.637 / 2.637 us per 6-9 byte frame, n=110 (0.21-0.29 us/byte); 0 us C# centre | `uv03-main5` `five90a` / `uv03-quick2` | `centre.log`: `CENTRE SYNC n=0 ... cyc0=84001770 cyc1=84002213` (443 cycles = 2.637 us for 9 bytes) |

Button edge to lamp reaction: 0 / 0 / 0 us, n=20 (`io0.log`: `11000000 BTN 1`,
`lamps0.log`: `11000000 PED_R 1`).  Fault reaction list is 20 x 1 us
(`11050000 FAULT_ASSERT` -> `11050001 PED_G 1`).  Bounce: 20 presses carry 144 edges
including the 20 releases; an interrupt-per-edge firmware sets the lamp once per edge,
so every press delivers its bounce edges unchanged: edges per press (with the release
edge last) `[8,6,6,8,8,6,6,8,6,6,8,6,8,6,8,8,8,8,8,8]`, equal on `io0.log` and `lamps0.log`;
there is no debounce.

One-machine control loop: 10 001 distinct edge timestamps in 0.5..10.5 s, diffs
999/1000/1000 us (jitter 1 us).  The eight-lamp pattern toggles one bit per loop.

## Broadcast, alignment and clocks

`uv03-main5` five machines (four controllers with seed plan straps 0..3, clock errors
+180, -220, +270, -300 ppm on `sysbus.nvic Frequency = 168000000*(1+ppm/1e6)`), Zephyr
centre sending 9-byte SYNC every 1 s from 500 ms and 20 6-byte broadcasts at 2..21 s.
`bus.log` is reconstructed from the trusted centre's `centre.log` and `centre.radio`
because the hub-side `BusLogger` did not compile/attach in `uv03-main5`; its times are
the centre's `k_cycle_get_32` / 168 MHz and carry the centre boot offset.  The four
controllers' lamp logs are byte-identical between the two runs of each length.

- **Broadcast alignment:** for every broadcast frame all four controllers' `PED_G`
  edges have the same virtual microsecond in `lamps0..3.log` (e.g. `2000000 PED_G 1`
  in all four logs for the 2 s broadcast); the four are aligned, not staggered.  The
  first broadcast in `five90a` is at bus line `2000010 centre 0f0201000d7f crc_ok=1`;
  the first controller reaction line is `2000000 PED_G 1` (the 100 us quantum grid
  quantises lamp edges in the five-machine run; the difference is within one quantum
  once the centre cycle offset is accounted for).
- **Clock error per machine:** possible and measured.  Set
  `sysbus.nvic Frequency 168000000 * (1 + ppm/1e6)` per machine (QuakeNet's construction;
  SysTick/Zephyr sleeps follow the NVIC clock; STM32 timers stay at true virtual time).
  The four controllers' 1 s `PED_R` edges drift apart: measured over 90 s from
  `five90a/lamps0..3.log`:
  node 0 (+180 ppm config): edge period 999 809 us -> +191 ppm;
  node 1 (-220): 1 000 209 us -> -209 ppm;
  node 2 (+270): 999 719 us -> +281 ppm;
  node 3 (-300): 1 000 291 us -> -291 ppm (all deltas quantised to the 100 us lamp grid).

## Cost and repeatability (`uv03-main5`)

| Run | Virtual s | Wall s (user+sys s) | Peak RSS KiB (GiB) | Pod peak |
|---|---:|---:|---:|---:|
| `five60a` | 60 | 194.03 (326.31+50.77) | 2 976 312 (2.84) | 4 200 230 912 B (3.91 GiB) pod |
| `five60b` | 60 | 200.14 (339.82+52.18) | 3 036 128 (2.90) | |
| `five90a` | 90 | 295.65 (500.63+76.51) | 4 100 188 (3.91) | |
| `five90b` | 90 | 289.15 (487.33+76.12) | 4 039 000 (3.85) | |

Pod (`uv03-main5`): `--cpu 2 --mem 4Gi`, `memory_peak_bytes 4200230912` (3.91 GiB),
`wall_seconds 1061.54` (builds ~54 s + five Renode runs).  The earlier `uv03-main4` at
`--mem 3Gi` was OOM-killed during the first 90 s run after 60 s peaks of 2.84-2.90 GiB;
`--mem 3Gi` is not enough for five machines at 90 s.  `uv03-quick1` used 4Gi and peaked
at 947 187 712 B for the one-machine plus build pod.

`cmp` between the same-seed pairs in `uv03-main5`: `lamps0.log`, `lamps1.log`,
`lamps2.log`, `lamps3.log`, `bus.log` all `identical` for pair 60 and for pair 90
(10 `CMP ... identical` lines in `uv03-main5/log.txt`).

## What the limits of sections 3 and 5 lose or gain (<=10 lines)

- `FW_BOOT_US` 88 us vs 10 ms removes ~9.9 ms from R1 start-up reaction: worst 10.5 ms -> ~0.6 ms of 500 ms, margin 97.9 % -> ~99.9 %.
- `LAMP_WRITE_US` 0.5 us vs 3 us removes 2.5 us from every lamp edge; R3 tolerances +-15/+-10 ms move by 0.02 % (no change).
- `CONTROL_LOOP_US` 1000 us +-1 us matches; R4/R5/R9 cycle/split quantisation unchanged.
- `FRAME_REACTION_US` 0-1 us vs 103 us gains ~0.1 ms in R9 offset: worst 0.119 ms of 5 ms -> ~0.016 ms, margin 97.6 % -> ~99.7 %.
- R12/R13/R14 also gain that <=0.1 ms: R12 1776 ms of 2500 ms stays 29.0 %, R14 0.003 ms of 200 ms stays 99.99 %.
- `FAULT_REACTION_US` 1 us vs 0 and `UART_TX_US` 0.29 us/byte (hub time 0) are below one 500 us tick; R6/R13 unchanged.
- `BOOT_ALIVE_US` 500 013 us (+13 us) and `PRESS_HOLD_MS` 120 000 us exact; R6/R13 unchanged.
- Cost loses: L2 90 s five machines is 289-296 s wall (not 140-200 s) and 3.85-3.91 GiB (not 1.2 GiB); 295+25+20 > 300 s contract and 2 GiB loses.
- The C# centre fallback recovers 90 s to 211-213 s walls and 3.08-3.10 GiB; whole L2 ~256-258 s < 300 s, but 4 GiB is still needed (3 GiB short).
- 60 s five machines is 194-200 s wall / 2.84-2.90 GiB, fallback 161-180 s / 2.47-2.59 GiB; repeatability holds (10/10 cmp equal).

## Fallback (C# centre, four controllers, `uv03-quick2`)

`CentreModel.cs` is a UARTBase peer on the hub; it writes `centre.log` and `bus.log`
itself at virtual microseconds and sends the same SYNC + 20 BCAST frames.  Probe
`PROBE csharp rc=0 pedg=2 bus=1`; the four-controller pairs ran to completion:

| Run | Virtual s | Wall s | Peak RSS KiB (GiB) | `cmp` pair (lamps0..3, bus.log) |
|---|---:|---:|---:|---|
| `fallback60a` | 60 | 179.65 | 2 719 552 (2.59) | 5/5 identical |
| `fallback60b` | 60 | 160.79 | 2 593 676 (2.47) | |
| `fallback90a` | 90 | 212.74 | 3 249 456 (3.10) | 5/5 identical |
| `fallback90b` | 90 | 210.94 | 3 233 640 (3.08) | |

Pod peak `3 353 649 152 B` (3.12 GiB), wall 843.07 s with `--mem 4Gi` (3Gi is still
short of the 3.17 GiB 90 s peak).  Broadcast: `fallback90a/bus.log` line
`2000000 centre 0f0201000d7f crc_ok=1`; the four controllers' `PED_G` edges are
`2000000`, `2000000`, `2000000`, `2000001` us (nodes 0-2 react in 0 us, node 3 in 1 us,
n=20 each).  `BOOT_ALIVE_US` 500 000 us; `UART_TX_US` 0 us (`TransmitCharacter` takes no
virtual time); 1 s drift measured 191.4 / -208.7 / 281.1 / -289.9 ppm (60 s) and
190.9 / -209.2 / 280.8 / -289.9 ppm for nodes 0..3 at 90 s (config +180 / -220 / +270 / -300 ppm).
`BusLogger.cs` compiles after adding the bus interfaces but the quick pod did not build
the centre ELF for its probe; the hub-side logger still wants its own five-machine run.
# Build step 2 (uv06): one plan, one judge

Above is step 1; its `CentreModel` and head plan have been replaced.

## Decisions

- The centre is the C# `CentreModel`. A run has four machines c0..c3, created in that order, and
  nothing after them; the centre model sits on c3. It and `SignalHead` draw nothing.
- Quantum 400 us, serial execution on. Tick 2000 Hz, tickless off, in the harness's `prj.conf`.
- Each controller's clock error (drawn sign x 150..300 ppm) is `sysbus.nvic Frequency`.
- The crossing width is written by the script into `uv_cfg_width_mm` (and `0x55564346` into
  `uv_cfg_magic`) after `LoadELF`, before the machine runs. The firmware keeps both in
  `.noinit`, which Zephyr's boot neither zeroes nor copies over: one ELF, no rebuild per seed.
  The node id comes from the straps.
- Level 1: silent bus, no centre model; `bus.log` holds its END line only, no `centre.log`.
- A student's firmware may not run another tick: the grader fails `run-completes` when a
  controller's logged SysTick reload is not **83999** (168 MHz / 2000 - 1). The value is the firmware's own setting from the
  compile-time clock, so it is the same on every controller whatever `nvic_hz` is. Step 2 only
  logs it.
- Platform limit (sa01, `uv05-cost.md`): c0..c2 get timer and model interrupts up to 400 us
  late; every limit must hold with that inside it. Two drawn contact edges of one press
  are at least 1000 us apart (`EDGE_GAP_US`), so lateness does not merge them into one interrupt.
  The uv06 twins flew the earlier draw (500 us), so their `io<i>.log` edges differ from today's
  plan by under 1 ms; press times, and so the verdicts, do not.

## Plan files (`corridor.py plan --seed N --level L --out DIR`)

All end with the line `END`. An unreadable model plan prints `UV PLAN ERROR <file>: ...` and
stops Renode with exit code 4; `gen_resc.py --plan` refuses an unreadable `run.plan`.

| File | Lines |
|---|---|
| `run.plan` | `UVRUN 1`, `level L`, `end_us N`, `nvic_hz i N`, `width_mm i N` |
| `head<i>.plan` | `UVHEAD 1`, `strap i`, `edge <t_us> <0\|1>` (bounce and release), `fault_assert <t_us>`, `fault_clear <t_us>` |
| `centre.plan` (L2) | `UVCENTRE 1`, `frame <t_us> <KIND> <hex>`; silence is the absence of SYNC |

## Trusted logs

Each ends with `<t_us> END`, written by the script's `Finish` call after `RunFor` (level 1
`bus.log`: by the script itself).

| Log | Lines |
|---|---|
| `lamps<i>.log` | `<t_us> <LAMP> <0\|1>`; the power-on all-red block at t=0 |
| `io<i>.log` | `STRAP0/1 <v>`, `BTN <0\|1>`, `FAULT_ASSERT`, `FAULT_CLEAR`; last before END `SYST_RVR <n>` |
| `bus.log` | `<t_us> centre <hex> crc_ok=<0\|1>` (frames sent by controllers are not logged) |
| `centre.log` | `<t_us> SYNC\|PLAN\|PREEMPT\|RELEASE\|RESET\|INJECT_BADCRC\|INJECT_FOREIGN <hex>` |

`corridor.py judge --seed N --level L DIR` builds from these the attributes `evaluate()` reads of
a `Plant` (exit 0 pass, 1 fail, 3 void). **Void:** a log missing, cut, with a bad line, without
END as its last line, with END before the planned end, or `io<i>.log` without one `SYST_RVR`;
and, as before, a check with nothing to judge when no check failed. Not in the twin's logs and
not needed: the fault group, the decoded plan and SYNC time (read from the frame bytes), which
poisoned frame is which (from the bytes), and the press list (from the draw).

## Measured

Host (`proof_host.py --seeds 20`): verdict, failed set, void set and metrics equal for 20/20
seeds at each level and 70/70 mutant and alternative rows.

Twin, smoke firmware (`uv06-l2a`, `uv06-l2b`: seeds 1..20, 90 s; `uv06-l1r`: level 1 seeds
1..4, 60 s; `proof_twin.py`):

- 1902 centre frames in `bus.log` and in `centre.log`, all at the host model's microsecond with
  its bytes. Widths and ids 96/96, END lines 236/236. Level 1 `bus.log`: the END line only.
- 3132 button and fault edges: the 824 on c3 at their plan time; the 2308 on c0..c2 0..398 us
  late (306 of them on time), never early.
- Judged: level 2 20/20 `fail` (failed: `startup-sequence`, `pedestrian`, `no-dark`,
  `plan-change`, `preemption`, `fail-safe-flash`; passed: `conflict-free`, `bus-filter`,
  `holdover-silence`; void: the other six); level 1 4/4 `fail` (`startup-sequence`,
  `pedestrian`, `no-dark`; passed `conflict-free`; three void). No twin was void.
- Seed 1 level 2 flown twice (`uv06-l2a`, `uv06-l1r`, both k8s-worker1): all 10 logs and 4
  consoles `cmp`-equal. SysTick reload 83999 (2000 Hz), 16799 on a 10 000 Hz build.

- A firmware that does nothing **passes** `conflict-free` (no green or yellow ever lit),
  `bus-filter` and `holdover-silence`: the head starts "all red", an undriven lamp keeps that
  value (no `CROSS_R` edge after t=0 in any run), so no flash or dark phase ever appears.
- A model timer on c0..c2 is late too, not only the interrupt. The head arms its timer from
  plan time to plan time: computing the delay from the clock read inside the handler gave edges
  up to 323 us **early** (`uv06-smoke2`).
- Clock error from the 1 s `PED_R` lamp minus the drawn value: c3 +10.0 to +11.1 ppm, c0..c2
  +6.7 to +14.7 ppm (their edges wait for the quantum). Likely cause, not proven: Renode's
  SysTick counts 83999 cycles a tick (11.9 ppm).
- 90 s level 2 run: wall 129 / 132 / 144 s (min / median / max of 20), peak RSS 2.42 / 2.45 /
  2.52 GiB.

## Void or fail (uv07)

Absent stimulus is void, absent response is a fail. A missing event the trusted side owes voids
the check; a missing event the firmware owes fails it, and `judge` prints `not seen: ...`. A whole
log, its END line or a head's first line missing voids every check that reads it.

| Check | Trusted events (void) | Firmware events (fail) |
|---|---|---|
| `startup-sequence` | head's lines | start-up flash, all-red, first MAIN green |
| `conflict-free` | head's lines | a MAIN green and a CROSS green from each controller |
| `phase-order` | head's lines | a vehicle green or yellow from each controller |
| `min-green` | head's lines | a vehicle green that ends, from each controller |
| `cycle-split` | head's lines | a complete MAIN green outside transitions, from each controller |
| `pedestrian` | a press | a walk for each press |
| `no-dark` | head's lines | an aspect in every group; a vehicle green from each controller |
| `bus-filter` | a poisoned frame | each controller starts a MAIN green within two longest plan cycles before and after it |
| `corridor-offset` | SYNC | a MAIN green start from 14 s outside transitions |
| `slew-limit` | SYNC | three clean MAIN green starts in one plan |
| `green-wave` | SYNC | MAIN greens that form a band |
| `plan-change` | SYNC, PLAN | a MAIN green on the new grid |
| `preemption` | SYNC, PREEMPT, RELEASE | the commanded green and the recovery |
| `holdover-silence` | SYNC before and after the silence, none inside | each controller starts a MAIN green within one plan cycle (+20 ms) of the silence opening |
| `fail-safe-flash` | `FAULT_ASSERT`, `FAULT_CLEAR`, RESET | the fail-safe flash, start-up after RESET |

## Level 1 firmware tree (uv08)

`reference/firmware-l1/` is the complete tree; `run_cluster.sh tree DIR "label,level,seed,seconds"`
builds it and flies `corridor.py` plans; `proof_l1.py` judges the runs. The grader takes only the
student's three files.

| Files | Owner |
|---|---|
| `src/main.c`, `src/rs485.c`, `include/{corridor,cfg}.h`, `prj.conf`, `boards/undaverde.overlay`, `CMakeLists.txt` | harness |
| `src/seq.c`, `src/plan.c`, `src/control.c` | student |
| `reference/l2-parts/` (`frame.c` and its host cases) | not in level 1 |

Helpers (`include/corridor.h`): `uv_now_ms`, `uv_sleep_until_ms`, `uv_lamps` (one port write of
all eight), `uv_button_get` / `uv_fault_get` (each interrupt's level and uptime in ms, oldest first,
up to 64 waiting, no filtering), `uv_bus_get` / `uv_bus_send`. The console gets `UV CFG` and one
`UV BTN` line per edge taken (with the cycle counter); no check reads it.

Configuration block: `.noinit` words of `main.c`, written after `LoadELF`: `uv_cfg_magic`,
`uv_cfg_width_mm`, `uv_cfg_cycle_ms`, `uv_cfg_main_ms`, `uv_cfg_cross_ms`, `uv_cfg_offset0_ms`..`uv_cfg_offset3_ms`
(`run.plan` lines `cycle_ms`, `main_ms`, `cross_ms`, `offset_ms i v`; `gen_resc.py --base-plan`). Node id from the straps.

Inputs are on PC8 (button) and PC9 (fault), straps on PC2/PC3. The emulated EXTI line n is shared
by pin n of every port: with the button on PC0 and MAIN red on PB0 (the smoke wiring), lamp writes
raised button interrupts (`uv08-first`) and a press during a lit MAIN red raised none
(`uv08-second`, pedestrian failed, 2 walks for 4 presses).

Host suite: `trusted/native/suite.py` (67 cases), mutants of the pure functions in
`tests/test_uv_host.py`, the student's check `tests/run.sh` (8 cases).

### Twin against host, level 1, seeds 1..20 (`uv08-l1a`, `uv08-l1b`)

20 of 20 pass; 354 of 354 presses got a walk; 2460 interrupts for 2460 drawn edges, the closest two
800 us apart on c0..c2 and 999 us on c3. Worst value of 20 runs:

| metric | limit | twin c3 | twin c0..c2 | host c3 | host c0..c2 |
|---|---|---:|---:|---:|---:|
| startup latency ms | <= 500 | 0.44 | 0.40 | 10.50 | 10.50 |
| start-up flash ms | 1000..2500 | 1499.1 | 1499.2 | 1499.6 | 1499.6 |
| start-up all-red ms | 300..800 | 499.8 | 499.6 | 499.9 | 499.9 |
| yellow dev ms | 15 | 0.09 | 0.40 | 0.09 | 0.09 |
| all-red dev ms | 10 | 0.03 | 0.40 | 0.03 | 0.03 |
| shortest green ms | >= 1000 | 1593.5 | 1593.2 | 1593.5 | 1593.5 |
| split dev ms | 30 | 0.76 | 1.00 | 0.77 | 0.98 |
| cycle dev ms | 20 | 2.36 | 3.00 | 2.45 | 2.90 |
| walk delay, cycles | 1.0 | 0.535 | 0.520 | 0.536 | 0.522 |
| walk dev ms | 15 | 0.09 | 0.40 | 0.09 | 0.09 |
| clearance dev ms | 10 | 0.29 | 0.60 | 0.29 | 0.31 |

A 60 s run: 90 / 91 / 93 s wall, 1.89 / 1.91 / 1.97 GiB peak RSS (min / median / max of 20).
Seed 1 flown in two pods (`uv08-third`, `uv08-l1a`): lamp, io, bus and console logs identical.


## The level 1 grader (uv09)

`trusted/tools/grade.py`, in this order: take `src/seq.c`, `src/plan.c`, `src/control.c` into a
copy of the given tree; build and run the host suite as the sandbox user (`labkit.sandbox`,
`labkit.hostjudge`); compare the grader's files (`trusted-inputs`); only then draw the seed; fly
60 s per seed; `labkit.completion` on the END lines; `corridor.evaluate()` on the logs.

Trusted: Renode, the C# head, the logs it writes, the plan files, `corridor.py`, the given files.
Not trusted: the three student files and everything they print. The student's code shares the
machine with the given `main.c`, so it can rewrite the configuration block, other pins' settings,
the SysTick registers and any RAM of its own controller; it cannot write a trusted log line except
by driving its eight lamp pins (and by writing SysTick, which adds a line to `tick<i>.log`).

### The configuration block is not a secret and not evidence

A student who writes into the block changes only what their own firmware believes. The validator
takes widths, plan and press times from the draw of the seed (`corridor.draw`), never from the
target. Flown row
`cfg_overwritten` (`uv10-rows`, seed 1, image uv10-l1) writes 6000 mm into the block and reads it
back: `pedestrian` fails, "controller 0: flashing clearance lasted 500.4 ms, limit 592 +/- 10 ms
(width 7100 mm)"; every other check passes.

### The tick is watched for the whole run (uv10)

`gen_resc.write_from_plan` sets, per machine, `sysbus SetHookBeforePeripheralWrite sysbus.nvic`
on 0xE000E010..0xE000E01F; every write (any width, any bus master) appends time, offset and value
to `tick<i>.log` ([tickwatch.py](../trusted/tools/tickwatch.py)). The harness's Zephyr writes
reload 83999, current value 0 and control 7 once at start-up; `run-completes` fails on any other
line, or when fewer are there. A missing log or header voids the run. The reload read at the end
(`SYST_RVR`) is still checked. Probes `uv10-probe1`/`uv10-probe2` on uv09d-l1 wrote bytes,
halfwords (also at offset 0x16) and words and each one was logged.

What the watch does not see: a firmware can still delay or lose ticks without writing these
registers (interrupts masked with PRIMASK or BASEPRI, SysTick priority in SHPR3, the pend bits of
ICSR), or change the kernel's tick count in RAM. All of these change only its own clock and
sleeps. Every limit is judged in virtual time from the head's logs, which none of them reaches.

## Levels 2 and 3 (uv11, uv12)

- Level 3 is uv11's "level 2": same draw, centre schedule, checks and plan files (`test_corridor.py`
  compares their hashes). Level 2 plays that schedule with silence, fault and RESET 25 s earlier,
  bad and foreign frames in 14..43 s and no PLAN, PREEMPT or RELEASE, for 65 virtual s.
- `run.plan`'s `level` line says what the twin wires: 1 a silent bus, 2 a bus with the centre. Level
  3 writes 2 too, so `gen_resc.py` and `CentreModel.cs` are unchanged.
- `reference/firmware-l2` and `-l3` share every given file byte for byte (`include/corridor.h` with
  the frame types and `CMakeLists.txt` with `src/frame.c` differ from level 1). Level 2 has no
  `plan_decode` and no PLAN, PREEMPT or RELEASE handling.
- Host suite (`suite.py TREE [LEVEL]`): 67 cases at level 1, 80 at level 2 (CRC and parser), 85 at
  level 3 (`plan_decode`, the PREEMPT frame). The slew cases at levels 2 and 3 ask for sign and the
  600 ppm cap; level 1's still pin 200 ppm/ms.
- `corridor-offset` and `slew-limit` judge each controller by its own MAIN green starts.
- A commanded green that ends at the PREEMPT line's own microsecond was lit at the command
  (`preemption`). On the twin a cut green ends there (quantum boundary), on the host 106 us later.
- `fail-safe-flash` also fails yellows that stay on, or off, for more than 200 ms between the first
  flash and RESET. Before, a log with them lit until 0.5 ms before RESET passed every check. Lit
  until the RESET itself they were already failed, by the start-up length after RESET.
- Not judged: a student's STATUS frames (none is asked for).
- `proof_l2.py [--level 2|3]` judges run directories per controller; `typed_lines.py` counts typed
  lines between the references with `pace.py`. Faults: `trusted/mutations/l2`, `l3`.

## The graders of three levels (uv13)

[grade.py](../trusted/tools/grade.py) is the same file in the three images; the level is the line
in the root-only `harness/level/LEVEL`. Order as at level 1. It takes `src/frame.c` too from level
2, compiles the host suite with that level's cases and `-DUV_LEVEL`, and judges the level's checks
([table.py](../trusted/tools/table.py)). The harness of levels 2 and 3 also holds
`CentreModel.cs` and `frame_cases.py`. Additionally trusted: the centre model and its `bus.log`
and `centre.log`; each ends with the model's END line, and a missing one voids the run. A
student's frames on the bus are in no trusted log. A plan file's `level` line keeps meaning what
the twin wires up: 1 a silent bus, 2 a bus with the centre (levels 2 and 3).

The table under "Void or fail" holds for levels 2 and 3 as it stands, and the SysTick watch
(`tick<i>.log`) at every level. Every failed check names a controller (or all four, for the green
band), what was measured and the limit; a level 2 or 3 failure without a text no longer exists
(`test_every_failed_check_names_a_controller_and_a_limit`).

### A reset in the twin (uv22)

Each controller has `macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"`
right after its `LoadELF` ([gen_resc.py](../trusted/tools/gen_resc.py)); it restarts that CPU from flash and
keeps its RAM, as the board does, and costs about 20 ms of processor time. `machine Reset` resets one machine
only (`mach create "c0"` .. `"c3"`): the other three keep their PC, RAM, timers and logs and the emulated time
runs on unchanged. On the reset controller the signal head keeps its state and its open log files
(`SignalHead.cs` `Reset()`: "The board reset does not erase the plan or the logs; the head holds its lamps"),
so `lamps<i>.log` and `io<i>.log` go on appending after the boot-time all-red write; the centre model on c3
keeps its timer and logs (`CentreModel.cs` `Reset() { }`), and `tick<i>.log` keeps its watch. The reference
never asks for a reset, so its trusted logs are unchanged.

### A run that does not complete ends the evaluation (uv15)

| level | runs | processor budget of a run | wall limit of a run | the most the reference took (uv20) |
|---|---:|---:|---:|---|
| 1 | 1 | 230 s | 345 s | 166.8 s |
| 2 | 1 | 315 s | 472 s | 212.9 s |
| 3 | 1 | 425 s | what is left of 600 s | 288.0 s |

A firmware that never sleeps is told by what its processor did, not by the time the emulator took:

- **The busy limit** (`BUSY_LIMIT` in [grade.py](../trusted/tools/grade.py), labkit 1.12.0). The script cuts the run into ten
  slices and notes after each how many instructions every controller has executed. A controller busy more than 60 % of the
  virtual time so far ends the run and fails `run-completes`. The reference is busy 1.3 to 1.5 % of the time. The kit keeps
  every machine's share in every slice (`renode_slice_busy_<run>`) and the costs (`renode_slice_cpu_<run>`,
  `renode_open_cpu_<run>`) in `results.run`; a budget stop with a controller awake above half in every finished slice from
  some slice on, those and the open stretch at least half the budget (a late loop that never sleeps), or with every slice
  from some slice on costing more than five times the dearest before (a reset loop), fails `run-completes`
  (`emulate_one` asks the kit before `stopped_at_budget`).
- **The processor budget** is 1.4 to 1.5 times the most the reference took. Processor seconds move with the node's load (one firmware
  and seed: 148 s in one pod, 179 s in another), so reaching it **voids** the evaluation (`stopped_at_budget`), with one
  exception: a run that reached no mark at all and less than half of its plan fails. A loop around `k_yield()` never sleeps and is
  emulated so slowly that it had come 1.1 virtual seconds after 230 s; no mark ever counts its instructions.
- **The time reached** is the largest stamp of the last complete line of `lamps<i>.log` and
  `io<i>.log` (written by the signal head models), `bus.log` and `centre.log` (the centre model,
  levels 2 and 3; level 1 writes `bus.log` at the planned end only). The models stamp a line with
  the emulator's clock at the moment they write it, and the firmware has no way to these files or
  to that clock: it can change a lamp, which is stamped when it happens. So no stamp is later than
  the run reached. `console<i>.log`, which the firmware writes, is not read. The last stamp is up
  to a lamp phase (level 1) or a SYNC second (levels 2 and 3) behind the emulator, which counts
  against the run by that much.
- The wall limit of a run is the smaller of 1.5 times its budget and what is left of 600 s since the
  evaluation began. With less than 30 s left no run is flown. A run stopped at its wall limit, a
  crash, a missing END line, a build stopped at its 120 s and no time left **void** the evaluation:
  nothing is judged and the text says so and why.
- A run that ends the evaluation leaves every run check not run.
