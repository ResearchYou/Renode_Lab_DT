# ps20: three rows fail more checks on the board than EXPECTED says

Rows read (read-only): `~/lab-runs/ps19mx/l1..l4/p*/output/batch/<label>/results.json` (and the
report.html beside them), seeds 3 and 14. The same details are in levels 1 to 4; `wd20` is
`not-applicable` at level 1 (its patch is `supervision.c` and level 1 does not open that module),
so its rows start at level 2. The board values below are from `l4` (identical in `l2`, `l3` and,
for clim10/vlim20, `l1`).

Host simulation, seeds 3 and 14, level 2:

    PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit \
      python3 tools/hostsim/matrix.py --seeds 3,14 --level 2 --jobs 1 --expected \
      --out ~/lab-scratch/ps20/sim clim10 vlim20 wd20
    # all three MATCH EXPECTED; details in ~/lab-scratch/ps20/sim/matrix.json

    PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit \
      python3 tools/hostsim/hostsim.py reference/firmware --seeds 3,14 --level 2 \
      --out ~/lab-scratch/ps20/sim/ref -v

## clim10: comm-detect and crosslink-reject besides EXPECTED

`clim10` replaces `PG_CROSS_LIMIT_MS` (20 ms) with `10u` in all three comparisons of
`crossmon.c`: partner silence, the conflict latch and boot silence.

| check | board row (s3 / s14) | limit | reference on the board (s3 / s14) | hostsim clim10 (s3 / s14) |
|---|---|---|---|---|
| comm-detect | fails: s3 F6 IO->B at 5.616 s and F7 IO->B at 13.464 s "the ram was not closing"; s14 F7 at 7.616 s and F8 at 9.600 s, same reason | every F1-F8 on a closing stroke, affected valve off within 20 ms (F3/F4: 28 ms, F8: last valid + 58 ms) | passes; off at +3 to +33 ms (s3) and +3 to +33 ms (s14) | passes; off at +1 to +26 ms (both seeds) |
| crosslink-reject | fails XL1/XL2/XL4/XL5 (s3) and XL2/XL3/XL5/XL6 (s14): valve_cmd down=0 at +43.3/+19.3/+39.4/+15.4 ms after the first bad telegram (s3), +19.3/+43.3/+15.4/+39.4 ms (s14) | no `valve_cmd down=0` from the first bad telegram to 100 ms after the last | passes; all six probes keep both valves on, next valve-off +327.4 ms (minimum, s3) / +351.4 ms (minimum, s14) after the last bad telegram | passes; all six keep both valves on, next valve-off +325.9 ms (minimum, s3) / +349.9 ms (minimum, s14) |
| channel-loss (already listed) | fails C1: channel B state=8 faults=32 at 24.700 s on both seeds; X1 A off at +16 ms (s3), +13 ms (s14) | X1 A valve off within 45 ms; C1 no state 7/8 or valve drop in the 400 ms after C1 | passes C1; X1 A off at +24 ms (s3), +29 ms (s14) | fails C1: channel A state=7 faults=48 at 24.702 s on both seeds; X1 A off +18 ms (s3), +23 ms (s14) |
| valve-monitor (listed `sometimes`) | passes s3 (V1 30.719 s, B down=0 31.481 s, LOCKOUT at +40.0 ms, limit 54 ms); fails s14: closing stroke for V1 did not run | B spool stuck latched LOCKOUT within 54 ms; no closing stroke for V1 fails | passes both seeds; LOCKOUT +40.0 ms | s3 fails: closing stroke for V1 did not run; s14 passes: LOCKOUT +32.0 ms |

**Mechanism.** In the probes a skipped or replaced XSTATE telegram makes the receiver reject the
next good one for its sequence number, so its last valid partner frame is 12 ms old (3 x 4 ms
XSTATE period). With the limit at 10 ms that silence latches the partner fault during a probe,
the valve goes off (crosslink-reject), and the reset/restart gaps leave the later F faults off a
closing stroke (comm-detect). Hostsim's scan samples the same 12 ms gap at 2, 6 and 10 ms since
the last valid frame and the next frame updates `last_valid_ms` at +12 ms before the +12 ms scan,
so the maximum value tested is 10 and `> 10u` is false (~/lab-scratch/ps20/dbg/crun, seed 3:
`RX 3326`, `CM 3336 since=10`, `RX 3338`). The board's scan phase samples the gap at 12 ms and
latches. The C1 14 ms shift is above 10 ms in both (both fail channel-loss there; which channel
latches and whether the other also gets a partner fault differs).

## vlim20: channel-loss besides EXPECTED

`vlim20` replaces `PG_VALVE_LIMIT_MS` (30 ms) with `20u` in `valvemon.c`.

| check | board row (s3 / s14) | limit | reference on the board (s3 / s14) | hostsim vlim20 (s3 / s14) |
|---|---|---|---|---|
| channel-loss | fails C1 on both seeds: channel B state=8 faults=32 at 24.700 s; report.html shows A state=7 faults=48 there; X1 A off +24 ms (s3), +29 ms (s14) | X1 A off within 45 ms; C1 no state 7/8 or valve drop for 400 ms | passes C1; X1 A off +24 ms (s3), +29 ms (s14) | passes C1, "no cross-monitor fault"; X1 A off +26 ms (s3), +31 ms (s14) |
| valve-monitor (already `sometimes`) | passes s3 (V1 30.719 s, B down=0 31.657 s, LOCKOUT at +32.0 ms, limit 54 ms); fails s14: closing stroke for V1 did not run | LOCKOUT within 54 ms; closing stroke required | passes both seeds; LOCKOUT +40.0 ms | fails s3: closing stroke for V1 did not run; passes s14: LOCKOUT +24.0 ms |

**Mechanism.** At C1 the F11 probe shifts the IO->A INPUT stream by 14 ms. When A starts the
closing stroke it commands its down valve on; the spool switch (2 ms bounce-free, 2 ms flash
opening after first use) changes, but its feedback reaches A on the shifted INPUT stream, after
more than 20 ms from A's command on the board (20 ms limit latches LOCKOUT, faults=16, then the
partner sees the valve conflict and enters SAFE faults=32). The row reports B's status first at
24.700 s; A is already LOCKOUT/faults=48 in the same STATUS period. At s14 V1 is at 25.910 s,
before the recovery reset at 28.9 s, so the stroke for V1 does not run and valve-monitor fails;
at s3 V1 is at 30.719 s after the reset and passes. Hostsim observes the disagreement on its
scan grid as at most exactly 20 ms (scratch debug ~/lab-scratch/ps20/dbg/vrun, seed 3: valve
monitor calls at 24640/24644/24648/24652 ms with `since` 4/8/12/16, then agrees at 24656 ms,
20 ms; condition is `> 20`), so its C1 passes. Hostsim's own valve-monitor failure lands on s3
instead of s14, but both are allowed by `sometimes=valve-monitor`.

## wd20: channel-loss besides EXPECTED, and valve-monitor at s14

`wd20` replaces `PG_WATCHDOG_MS` (30 ms) with `20u` in `supervision.c`. Level 1 does not fly
wd20 (`class=not-applicable`).

| check | board row (s3 / s14) | limit | reference on the board (s3 / s14) | hostsim wd20 (s3 / s14) |
|---|---|---|---|---|
| channel-loss | fails C1 on both seeds: channel A state=8 faults=8 at 24.700 s (COMM watchdog fault); X1 A off +24 ms (s3), +29 ms (s14) | X1 A off within 45 ms; C1 no state 7/8 or valve drop for 400 ms | passes C1; X1 A off +24 ms (s3), +29 ms (s14) | passes C1, "no cross-monitor fault"; X1 A off +26 ms (s3), +31 ms (s14) |
| valve-monitor (not listed) | passes s3 (V1 30.719 s, B down=0 31.473 s, LOCKOUT +40.0 ms); fails s14: closing stroke for V1 did not run | LOCKOUT within 54 ms; closing stroke required | passes both seeds; LOCKOUT +40.0 ms | passes both seeds: LOCKOUT +32.0 ms (s3), +32.0 ms (s14) |

**Mechanism.** F11 delays one IO->A frame by 14 ms, so the gap between the previous valid A INPUT
and the delayed one is 8 + 14 = 22 ms. With the watchdog at 20 ms that gap times out A
(faults=8, state=8) at 24.7 s on the board. At s14 V1 at 25.910 s is before the reset at 28.9 s,
so the closing stroke for V1 does not run (valve-monitor fails); at s3 V1 is at 30.719 s after
the reset and passes. Hostsim sees the same 22 ms gap in its input log (~/lab-scratch/ps20/dbg/run2,
seed 3: `CELL 24594 ch=A`, `CELL 24616 ch=A`), but its scan ticks at 4.5 ms + k*4 ms fall at
24.596, 24.600, ..., 24.612 (since 18 ms) and the delayed frame is processed at 24.616 before the
24.6165 scan, so no scan ever reports `since >= 20`; the reference's 30 ms limit hides the same
phase in both.

## Why the host simulation does not show it

The host simulation does run the real nodes, plan, checks and both seeds, and has the three
mutants' checks evaluated; it is not missing a stage. What it does not model is the timing phase
between the periodic events on a real board. `hostsim.c` advances a 100 us quantum, rounds every
sleep/timer to a 500 us tick and adds an extra tick in `tick_up()` (a 4 ms scan timer first fires
at 4.5 ms and a `k_usleep(500)` worker loop polls every 1 ms), and delivers a UART frame as one
block 100 us later. The channel's scan, the 4 ms XSTATE, the 8 ms INPUT slot and the plant's
asynchronous spool feedback therefore land on fixed, quantised relative phases that put the
12 ms XSTATE silence at an observed 10 ms, the 22 ms INPUT gap just after the +20 ms scan, and
the spool feedback at exactly 20 ms. In Renode the same limits see 12 ms, 22 ms at a scan and
>20 ms feedback, so the three boundary-tight mutants fail checks the simulation predicts pass
(clim10) or predict a different seed/row. The reference's 20/30/30 ms limits have enough margin
that the 2 to 8 ms difference between hostsim and board observed reactions (reference
valve-monitor LOCKOUT +32 ms in hostsim vs +40 ms on the board; comm-detect F8 +26 ms vs +33 ms)
does not change its rows.

Item 4 correction (tools/hostsim, after this finding): `hostsim.c`'s `tick_up()` now ends a
sleep on the first 500 us tick at or after its expiry (the old `+ 1` added a whole tick), and
`hostsim.py` boots trusted n2 1 ms into the run as Renode's Zephyr boot does (its first IO
tx_input is 9.000 ms in the ps19 reference log, not the 8.000 ms the old stand-in gave). With
those two phase corrections hostsim's failed lists for clim10, vlim20 and wd20 equal the board
lists at both seeds; see `tools/hostsim/tests/test_hostsim.py`.