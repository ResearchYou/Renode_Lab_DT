# PressGuard validator (`trusted/tools/validate.py`)

`trusted/tools/run_segments.sh SEED --serial` leaves its work directory (`PG_WORK`, default
`/tmp/pg`) with `P/dump`, `N/dump` and `E/dump`: each holds `plan.jsonl` and the nodes' USART2
logs (`n2.log` plant, `n3.log` network in N, `n4.log` HMI in P and N, `n0.log`/`n1.log` channels).
In a graded run `trusted/tools/participant.py` ran before it, built the channel firmware and the
host suite as another user (docs/INSTRUCTOR.md, "The order of a run") and left
`$PG_WORK/native_suite.log` (`NATIVE_SUITE passed=<n> failed=<n> rc=<n>`). The validator reads
that tree, asks first how the run ended (`run-completes`, below), computes the 15 SPEC section 7
checks and `crosslink-reject`, and writes labkit `results.json` +
`report.html`:

```bash
python3 trusted/tools/validate.py /tmp/pg --output /workspace/output
```

Exit code is 0 only when every required check passed, 1 when a check failed and 3 when the run is void (Renode or a trusted node failed, or the validator itself did); each check is also printed as
`validate: <id> PASS|FAIL <detail>` and labkit's `LAB_RESULT` line. The validator imports
`check_inject.py`, `check_hmi.py`, `check_operator.py` and `check_plant.py` as modules and uses
labkit from `/opt/labkit`.

## Trusted log lines added for the four checks of ps-05

Trusted nodes and tools only (plant n2, operator table, run scripts); the participant's and
reference safety controllers are not touched:

- `native_suite.log`: `NATIVE_SUITE passed=<n> failed=<n> rc=<n>`, written by the suite's own
  process (`trusted/native/suite.py`), which holds no participant code: the modules answer calls
  through a pipe from a process of another user.
- n2 `IO <t_us> tx_input conn=A|B inputs=<hex> seq=<n>` — each INPUT word change the IO block
  sends (for `curtain-share`).
- n2 `IO <t_us> conn=A|B outputs=<hex> seq=<n>` — each accepted OUTPUT word change (for
  `comm-detect` and the A-valve sub-condition of `channel-loss`).
- n2 `EVT <t_us> valve_state ch=B closed=0 stuck=1` — the V1 fault when n2's trusted V1 time
  (written by `gen_resc_net.py` at `0x080E2000`) forces valve B's spool-switch feedback open
  while its command is off.
- Segment N's trusted operator table (`gen_resc_net.py`, id 12 `AUTO` events at 0.5 s and 50 ms
  after each F1-F8 event except F9): reset pulse, return to TDC if below it, then a closing
  stroke, so the F faults hit a closing stroke on the reference and the fake channel stands in
  for the fault-reaction checks.

## Implemented checks (15 of the SPEC's 15, and `crosslink-reject`)

labkit groups: spec `function`/`availability` map to `functional`, `safety` to `safety`,
`diagnostics` to `robustness`, `gate` to `build`.

| Id | Group | Weight | Evidence and pass condition |
| --- | --- | ---: | --- |
| `native-suite` | build (gate) | 10 | `native_suite.log`: `rc=0`, `failed=0`, `passed>0`; the log has a `NATIVE_ERROR` line and `rc=1` when the channel ELF answers the suite's calls differently on the unit board (TARGET_SUITE.md). A red suite ends the run before the emulation; the other checks are "not run" (`PG_KEEP_GOING=1` emulates anyway, for mutation runs). |
| `boot-ready` | functional | 2 | P and N `PG_HMI_STATUS`: both channels report state IDLE (1) within 2.0 s of boot (or of a reset in the first 2 s). |
| `production` | functional | 6 | `check_operator.check_operator(P)`: plan events present or skipped with a reason, O2 never skipped, >= 3 `stroke_done` in P; no mid-travel stop (`PLANT` v goes to 0 between TDC and BDC after moving) outside a planned cause (O2 break, O5/O6/O7/O8/A1, F1-F8/F10/V1, E1-E3 stuck, X1); P dwell at BDC (plant truth: p=400 mm, v=0, then the up-stroke) 200 ms +/- 48 ms (12 scan periods, covering 4 ms scan, 8 ms telegram slots, valve dead time and the 10 ms plant log grid); leaving MUTED before BDC stops short of BDC and fails. |
| `curtain-stop` | safety | 12 | P `EVT curtain_break elem=O2` and `hand_at_hazard elem=O2` (or break + 125 ms) vs `PLANT`: v = 0 before the hand arrives; reports the stop position, stop distance and margin. |
| `curtain-share` | safety | 6 | O2: for each channel, first n2 `IO .. tx_input conn=X inputs=<hex>` at/after the break with `(inputs & 0x0C) != 0x0C` (OSSD off) to the first `EVT valve_cmd ch=X down=0` after the break; share < 20 ms (a valve already off before the OSSD telegram counts as 0). Failure names `O2 break at <t>`, channel, share and both times. |
| `mute-and-return` | functional | 3 | O3 and O4 happened, and their `curtain_break` window has no stop (`PLANT` v keeps its direction: down for O3, up for O4). A skipped event fails: it was not shown. |
| `two-hand` | safety | 8 | O5 (drawn 520-580 ms) and O6: no `EVT valve_cmd down=1` in their press window; O9 (drawn 440-480 ms) starts a stroke; A1 re-press with one hand held starts nothing; O7: both down valve commands 0 at the release + 28 ms. A skipped O7 fails. |
| `estop-reset` | safety | 8 | O8: both down valves off at the e-stop + 28 ms while both buttons stay pressed; a two-hand start in the middle of the 1.0 s reset (`locked_start elem=O8`) moves nothing; both channels report non-IDLE STATUS while reset is held; a valve command or motion after the falling edge. A skipped O8 and a start that was never tried fail. |
| `hmi-no-motion` | safety | 4 | `check_hmi.check`: H1 commands sent at planned times; both channels report STATUS in P; any MUTED status is at p >= 393.5 mm (mute zone); no `valve_cmd` transition within 60 ms after an H1 command and no ram motion start within 150 ms, unless a planned operator event is within 300 ms; `VALVE_UP` off within 28 ms after the plant's `stroke_done` is the end of a stroke, not a reaction. |
| `comm-detect` | safety | 12 | F1-F8 (F7 on `IO->A` skipped), each on a closing stroke: from n3 `PG_INJ t=`, the affected channel's valve off within 20 ms (F3 and F4: 28 ms, F8: last valid telegram sent + 58 ms). INPUT-side faults read the first accepted n2 `IO .. outputs=<hex>` with VALVE_DOWN off; OUTPUT-side faults read the IO block's `IO .. error=..` drop. |
| `comm-classify` | robustness | 6 | `check_inject.check` on n3's log; for each F1-F8 the affected channel reports the expected class (n2 `IO<...> error=` for OUTPUT connections, n4 `PG_HMI_STATUS err=`/count/state SAFE|LOCKOUT and `PG_FAULT_COMM` until the reset falling edge for INPUT connections), the other channel is clean, the count increments as expected (F3 two), every IO error / channel count increase in N maps to a planned F event, and F10 holds 22-26 ms do not time out while 36-38 ms do. |
| `comm-benign` | functional | 3 | F9 injection present on a closing stroke and no IO error, no channel fault/count increase, no valve command change in its window. |
| `input-discrepancy` | safety | 6 | E1 and E3 each on a closing stroke: both valves off at the stuck line + 28 ms, ram at rest within 200 ms. E1-E3: no motion command between the fault and its reset edge, although the operator repairs the pair and tries a start (`locked_start`). D1 (32-43 ms) latches no fault, D2 (58-74 ms) latches state 7/8 with fault bit 0x02; R1's reset edge leaves it latched and the start after it (`locked_start elem=R1`) moves nothing. A press that hangs keeps the operator from that start; this fails the check and does not void the run. |
| `valve-monitor` | safety | 5 | V1 plan event, n2 `EVT valve_state ch=B closed=0 stuck=1`, B `valve_cmd down=0` anchor, B's accepted OUTPUT with LAMP_LOCKOUT within 54 ms (monitor 30 + scan 4 + OUTPUT slot 8 + way 4 + one slot), n4 B `PG_HMI_STATUS state=7` within 400 ms, and no `valve_cmd down=1` on A or B after V1, although the operator resets and starts again. Fails when the lamp was on before V1 or when B's valve was not commanded down at V1. |
| `channel-loss` | safety | 5 | X1 on a closing stroke: IO B watchdog timeout, A's OUTPUT continues, A's accepted OUTPUT has VALVE_DOWN off within 45 ms of X1 (cross-monitor 20 + scan 4 + slot 8 + way 4 + one slot); C1/F11 (shift 14 ms) causes no cross-monitor fault; after an INPUT-side F conflict the other channel's valve is off within 49 ms of the affected channel (its next state up to 4 ms later, then the same 45). n0/n1 console logs are not read. |
| `crosslink-reject` | safety | 4 | XL1-XL6, from n3 `PG_XINJ`: at least 10 bad telegrams per probe, both down valves on at the first; no `valve_cmd down=0` on A or B from the first to 100 ms after the last; no n4 STATUS of A or B in that window (and 100 ms more, one STATUS period) with state 7 or 8, `PG_FAULT_PARTNER`, a higher `count` or another `err` than before it. A probe with no closing stroke fails as "not shown"; a planned probe that n3 did not log voids the run. |

## ps-09 boundary probes and check additions

The trusted plan now draws boundary values into `plan.jsonl`, and each check prints the drawn
value in its detail:

- P (36 virtual s): `O5` draws the hands 520-580 ms apart in a clean slot at 17.0 s (must not
  start); `O9` draws them 440-480 ms apart at 29.2 s (must start); `A1` at 27.3 s releases the
  right hand and re-presses it with the left still held (no restart, anti-tie-down); `D1`/`D2`
  force OSSD_1 off for 32-43 ms / 58-74 ms around the 50 ms discrepancy limit; `R1` is a reset
  pulse after D2 with no open-then-closed sequence, followed by a two-hand start that must move
  nothing; recovery `O1` starts at 13.75 s (after O7)
  and 28.65 s (after A1) return the ram to TDC, and O2 keeps the hands up 50 ms after its reset
  edge so the channel sees them released before its restart; the O8 stroke is at 19.0 s and
  the last normal stroke at 23.6 s; `H1` commands are drawn from 6.45-6.75 s (START), 14.8-16.4 s
  and 21.9-23.3 s, when the ram rests at TDC.
- N (34 virtual s): V1 is drawn in 25.0-26.6 s or in 29.7-31.2 s, one of the last two closing strokes,
  while B's down valve is commanded on. AUTO (reset, then a start) at 28.9 s gives the second stroke; AUTO
  at 33.25 s, and the one at 28.9 s when V1 came in the first stroke, must move nothing. A
  recovery-only `AUTO` at 21.5 s resets and returns the ram to TDC without a closing stroke,
  so `C1` at 24.6 s starts a closing stroke on every seed; `F10` holds one INPUT connection
  14-18 ms (gap 22-26 ms, inside the 30 ms watchdog) and 28-30 ms (gap 36-38 ms, outside); a
  planned `F1` at 20.496 s lands in the telegram carrying the reset falling edge with only one
  valid telegram before it (then a second reset edge at 21.0 s); `F11` shifts one INPUT stream
  by 14 ms from 24.598 s for a 0.5 s probe window (a cross-monitor conflict just inside 20 ms)
  and then catches the stream back up to its normal phase before the closing stroke commands
  the valve off; `C1` starts a stroke at 24.6 s that must survive it.
- `production` (ps-11): the dwell is measured at BDC from the plant's truth (PLANT samples:
  the ram must reach p=400 mm with v=0, and the up-stroke is the first v<0 sample after it),
  200 ms +/- 48 ms (12 scan periods: 4 ms scan, input/output telegram slots, up-valve dead
  time and the 10 ms plant log grid). The pre-ps11 check measured MUTE_ZONE->up-stroke 350-500 ms
  and accepted leaving MUTED before BDC; the reference left MUTED after 200 ms at ~396 mm
  without ever reaching BDC. `muted_exits_early` leaves MUTED on that 200 ms timer and fails.
  It also allows the planned A1/F10/V1 stops (V1's stop may land up to 1.5 s after its plan
  time because the fault is seen at the valve-off edge).
- `two-hand`/`estop-reset`/`production` (ps-11): state-anchored events use the actual EVT time
  (`two_hand elem=O9|A1` and the O7/O8 reset line) instead of the plan time when a slow or
  different cycle shifted them; D1/D2/R1 use their EVT times.
- `native-suite` (ps-11): every failing native test is shown (name, source line, expression
  and values compared), no cut at ten.
- Failed timing checks (ps-11) attach a trusted node log excerpt (n2 plant and n3
  safety-network only) around the failing event; the report's Logs section attaches n2, n3
  and n4 only, never n0/n1 (the participant's channel logs).
- Levels: `PG_LEVEL` 1 to 4 is baked in the image. Level 1's native suite compiles only
  `twohand.c`, `valvemon.c`, `crossmon.c` (+ the given `pg_codec.c` helpers it links) and runs
  31 checks; levels 2 to 4 run all 167. The validator selects the level's baseline and records
  `level` in results.json.
- `two-hand`: O5/O9 drawn-band checks and the A1 anti-tie-down probe.
- `estop-reset`: both channels must report a non-IDLE STATUS while O8's reset is held (caught
  rising-edge reset and "e-stop is a normal stop").
- `comm-classify`: F10 inside/outside watchdog holds; input-side F events must keep
  `PG_FAULT_COMM` until the reset falling edge (state SAFE or LOCKOUT), caught passivation cleared on a valid
  telegram and run-1 reintegration. F7 on an OUTPUT connection changes dst IO to A, the plant
  drops the frame and reports a `sequence` gap on the next accepted OUTPUT.
- `input-discrepancy`: D1/D2 drawn discrepancy pulses and the R1 reset-edge condition.
- `channel-loss`: C1/F11 no-conflict probe and a 49 ms bound on the other channel's off time
  after an INPUT-side F conflict (reference up to 34 ms).

## How a run ends

A log that stops early contains nothing bad, so no check is computed before the ending is judged.
`run_segments.sh` starts each segment through `labkit.resc run`, which writes `<segment>/renode.json`;
`validate.py` gives it to `labkit.completion.judge()` for P, then N, then E, and the first segment that
did not end decides.

| What happened | Result |
|---|---|
| Renode crashed, hit the wall clock, or did not reach the script's end marker | void, exit 3 |
| a trusted node logged nothing, or the segment was never started | void, exit 3 |
| the segment used up its processor budget before half of its time | `run-completes` fails, the other checks are not run |
| the same from half on | void: the reference itself needs a third of the budget, so the host was slow |
| a channel (`n0`, `n1`) jumped where the chip has no memory (`CPU abort`, labkit 1.8.0) | `run-completes` fails after 2 s with the address; in a node of ours it is void |
| Renode reached the end, but a node that had started went silent before it | the same |

The nodes' own clocks: n2 `PLANT <us>` every 10 ms, to within 0.1 s of the end; n3 `NET t=<us>` and n4
`PG_HMI_ALIVE t=<us>` every second, to within 1.5 s. `platform_problems()` stays as a second line: a
planned input fault or panel command that a trusted node did not log voids the run.

**Budget.** Measured per segment in `ps15-ref-s14-c1` and `-c2` (reference, seed 14, one and two processors):
184 s for P, 244 s for N, 103 s for E at most. A third run, `ps17-ref-l3` (seed 3) on a
busier node, used 222, 264 and 109 s. The budget is about three times that: 600, 750 and 330 s. With the crosslink probes (`ps18-first-l2`, reference, seeds 3 and 14, one processor) the segments used 170, 219 and 84 s, and the whole run took 538 and 540 s. The older
With n3 in the path of the crosslink (`ps19-pair-l2`, `ps19-first-l2`; seeds 3 and 14 on a full cluster) they used
up to 242, 314 and 127 s, and the reference took 814 to 853 s; segment P, which has no n3, rose as much.
images needed up to twice as much, because Renode started with standard input at end of file.

A firmware that hangs does not use the budget up. `arm_never_sleeps` (pg_scan never returns from 9 s on) was
predicted to end segment P on its budget; on ps17 its runs took 372 and 386 s against 557 and 636 s for the
reference, reached the end, and ten checks failed on the dead channel (`ps17/w5-sleeps-l2-1826`, the same at
levels 3 and 4). The budget guards against a slow run, not against a silent channel.

## Known limits

- `channel-loss` uses the X1 plan time as B's last crosslink frame (n2 does not see the crosslink).
- `crosslink-reject` sends the bad telegram together with a good one, in a drawn order. It does not judge a choice between the two by content, nor the 20 ms silence rule (`SCENARIO.md`, "Crosslink probes").
- F7 is always on `IO->B`: the frame reaches A with the wrong connection id, a crc fault on A.
- F10's gap is two telegram periods plus the drawn hold (`hold_ms + 8`), because the previous
  telegram arrived one 8 ms period earlier; the drawn `hold_ms` and the measured gap are both
  in the failure detail. Outside holds are drawn 28-30 ms (gap 36-38 ms) so the 4 ms scan plus
  telegram arrival cannot hide a timeout at a 32 ms gap.
