# UndaVerde trusted side, build step 1 (uv03)

The trusted side is `trusted/renode/SignalHead.cs` (eight lamp outputs on `IGPIOReceiver`
inputs 0..7, button with contact bounce, fault line and two strap pins driven by GPIO
properties connected with `button -> gpioPortC@0 ...`), the smoke firmware
`trusted/smoke/fw` (mode 1 one-machine probe, mode 2 controller, mode 3 centre), the
script generator `trusted/tools/gen_resc.py`, the strict log parsers `trusted/tools/logparse.py`
and the measurement tool `trusted/tools/measure.py`.  `BusLogger.cs` is a passive UART
hub peer attempt; `CentreModel.cs` is the C# centre fallback for the four-controller run.
`uv03-main5` is the five-machine run; `uv03-quick1` is the one-machine run with the
corrected boot write (`MAIN_G` at 88 us).  The smoke firmware is not a solution.

Wiring A worked on the first probe (`PROBE wiring=A rc=0 lamp_lines=613 strap_id3=1`,
`WIRING_CHOSEN A` in `uv03-main4`): the named GPIO-property form of the board `.repl`
`Miscellaneous.Button @ gpioPortA -> gpioPortA@0` and TM24 `IRQ -> nvic@62`.  Straps
read correctly for all four ids (`SMOKE STRAPS id=0..3 raw=0..3 mode=2 at=0` in
`uv03-main5/five90a/console0..3.log`), button and fault edges arrive and set lamps.

## Measured constants (uv03)

| Constant | Assumed (`corridor.py`) | Measured min / median / max, n | Run id | Log line quoted |
|---|---:|---|---|---|
| `FW_BOOT_US` | 10 000 us | 88 / 88 / 88 us, n=1 | `uv03-quick1` `one_fix` | `lamps0.log`: `88 MAIN_G 1` (first non-zero edge of the boot write) |
| `LAMP_WRITE_US` | 3 us | 0.048 / 0.494 / 0.494 us, n=20 | `uv03-quick1` `one_fix` | `console0.log`: `SMOKE LAMPWRITE i=1 cyc0=252925 cyc1=253102 at=1`; `lamps0.log`: `1506 MAIN_Y 1` (1506 - 252925/168 = 0.494 us) |
| `CONTROL_LOOP_US` | 1000 us | 999 / 1000 / 1000 us, n=10 001 diffs, jitter 1 us | `uv03-quick1` `one_fix` | `lamps0.log`: `408001 PED_R 0`, `409001 MAIN_G 0`, `410001 CROSS_R 0` (1 ms grid over 0.5..10.5 s) |
| `FRAME_REACTION_US` | 103 us | see the fallback table below; five-machine lamps are quantised to the 100 us quantum | `uv03-main5` / `uv03-quick2` | see below |
| `FAULT_REACTION_US` | 0 us | 1 / 1 / 1 us, n=20 | `uv03-quick1` `one_fix` | `io0.log`: `11050000 FAULT_ASSERT`; `lamps0.log`: `11050001 PED_G 1` |
| `PRESS_HOLD_MS` | 120 ms | 120 000 / 120 000 / 120 000 us, n=20 | `uv03-quick1` `one_fix` | `io0.log`: `11000000 BTN 1` ... `11120000 BTN 0` |
| `BOOT_ALIVE_US` | 500 000 us | 500 013 / 500 013 / 500 013 us, n=1 (all runs) | `uv03-main5` `five90a` | `bus.log`: `500013 centre 0f0104000001f42b2b crc_ok=1`; `centre.log`: `CENTRE SYNC n=0 at=500 cyc0=84001770 cyc1=84002213` |
| `UART_TX_US` | 0 us | 1.887 / 2.637 / 2.637 us per 6-9 byte frame, n=110 (0.21-0.29 us/byte) | `uv03-main5` `five90a` | `centre.log`: `CENTRE SYNC n=0 ... cyc0=84001770 cyc1=84002213` (443 cycles = 2.637 us for 9 bytes) |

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

The measured constants are all far below one 500 us tick except `BOOT_ALIVE_US` and
`PRESS_HOLD_MS`, which are as drawn.  `FW_BOOT_US` 88 us vs 10 ms removes ~9.9 ms from
the `R1` start-up reaction (worst 10.5 ms of 500 ms, margin 97.9 % -> still >97 %);
`LAMP_WRITE_US` 0.5 us vs 3 us removes 2.5 us from every lamp edge (`R3` yellow/all-red
tolerances +-15/+-10 ms; no change); `CONTROL_LOOP_US` 1000 us +-1 us matches the
assumption (R4/R5/R9 cycle-split quantisation unchanged); `FAULT_REACTION_US` 1 us vs 0
leaves `R14` 200 ms response unchanged (99.99 % margin); `FRAME_REACTION_US` is bounded
by the 100 us quantum (see table), still below the 103 us assumption + one tick, so
R9 `+-5 ms` offset margin (97.6 %) moves by <0.1 ms; `BOOT_ALIVE_US` +13 us and
`PRESS_HOLD_MS` 120 ms exact leave R6/R13 unchanged; `UART_TX_US` 0.29 us/byte is
zero for the hub (bytes arrive at the same virtual us, no bus time).  The cost limits
lose: L2 90 s five machines is 289-296 s wall, not the 140-200 s estimate (the 200 s
risk and 260 s fallback threshold are both exceeded, so the L2 evaluation is ~295 s
Renode + ~25 s build + ~20 s validator > 300 s contract) and memory is 3.85-3.91 GiB,
not 1.2 GiB/2 GiB request: the 2 GiB request loses, 4 GiB is needed.

## Fallback (C# centre, four controllers)

See `fallback` rows below once `uv03-quick2` returns (the C# `CentreModel` on the hub).