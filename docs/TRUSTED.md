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