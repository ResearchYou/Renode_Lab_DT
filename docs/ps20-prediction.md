# ps20 prediction: other mutants on the same mechanism

Committed before any edit of `trusted/tests/mutations/EXPECTED`, and before reading the
other mutants' rows for this check. The mechanism is the one in `docs/ps20-three-rows.md`:
the board observes a 12 ms XSTATE silence, a 22 ms INPUT gap and a >20 ms valve-spool
feedback; hostsim quantises them to 10, <=20 and 20 ms because of its 100 us quantum, extra
tick in `tick_up()` and 1 ms worker polling. A limit only hides the difference when it is
not within one scan of the board's observed value.

## Mutants that touch one of the three limit families

| mutant | patch | prediction for its rows (both seeds, every level where the row is flown) |
|---|---|---|
| `clim30` | `crossmon.c`, all three comparisons to `30u` | same as EXPECTED: `always=native-suite`, `sometimes=-`; 30 ms is above the 12 ms probe silence and the 14 ms C1 shift, so no run check should see it |
| `clim50` | `crossmon.c`, all three comparisons to `50u` | same as EXPECTED: `always=channel-loss,native-suite`, `sometimes=-`; the 50 ms silence misses the 45 ms X1 bound, while the 12 ms probe silence and 14 ms shift stay inside |
| `silence60` | `crossmon.c`, silence comparison to `60u` | same as EXPECTED: `always=channel-loss,native-suite`, `sometimes=-`; only X1 fails |
| `partner_silence_ignored` | `crossmon.c`, silence check disabled | same as EXPECTED: `always=channel-loss,native-suite`, `sometimes=-`; conflict path unaffected, C1 shift 14 ms < 20 ms |
| `crossmon_conflict_ignored` | `crossmon.c`, conflict latch disabled | same as EXPECTED: `always=channel-loss`, `sometimes=-`; the INPUT-side F conflict sub-check of channel-loss still fails; the C1 silence path is unchanged and 12/14 ms < 20 ms |
| `crossmon_never_resyncs` | `crossmon.c`, no resync after a sequence gap | same as EXPECTED: `always=channel-loss,crosslink-reject,native-suite,production`, `sometimes=comm-benign,comm-detect,valve-monitor`; driven by the probes' sequence gap, not by the limit boundary |
| `crossmon_reset_never` | `crossmon.c`, silence latch never clears | same as EXPECTED: `always=native-suite`, `sometimes=-` (host-only); no new run check |
| `vlim15` | `valvemon.c`, limit `15u` | same as EXPECTED: `always=channel-loss,comm-classify,curtain-share,curtain-stop,input-discrepancy,mute-and-return,native-suite,production,two-hand`, `sometimes=valve-monitor`; 15 ms is below the observed >=20 ms feedback, so the C1 valve-monitor trip happens on the board too, but channel-loss already fails and valve-monitor is already `sometimes` |
| `vlim50` | `valvemon.c`, limit `50u` | same as EXPECTED: `always=native-suite,valve-monitor`, `sometimes=-`; the stuck switch at V1 still latches (late, so the 54 ms valve-monitor bound still fails) |
| `vlim60` | `valvemon.c`, limit `60u` | same as EXPECTED: `always=native-suite,valve-monitor`, `sometimes=-`; same V1 reason |
| `wd15` | `supervision.c`, watchdog `15` | same as EXPECTED: `always=channel-loss,comm-classify,native-suite`, `sometimes=valve-monitor`; the 22 ms C1 gap exceeds 15 ms on the board too, so channel-loss fails, valve-monitor fails at s14 (V1 25.910 s before the 28.9 s reset), passes at s3 (V1 30.719 s after it), which `sometimes` allows |
| `wd40` | `supervision.c`, watchdog `40` | same as EXPECTED: `always=comm-classify,native-suite,production`, `sometimes=-`; 22 ms gap < 40 ms so C1 does not trip and the V1 stroke still runs |
| `wd45` | `supervision.c`, watchdog `45` | same as EXPECTED: `always=comm-classify,native-suite,production`, `sometimes=-`; same reason as wd40 |

(`clim10`, `vlim20` and `wd20` are the three rows of item 1; they are expected to show the
extra checks named in `docs/ps20-three-rows.md`.)

## Mutants that touch the same code paths without changing a limit

These do not depend on a boundary within one scan, so the phase mechanism predicts their board
rows equal EXPECTED at both seeds and all levels:

| mutant | path | prediction |
|---|---|---|
| `valve_monitor` | `scan.c` masks the spool switch while the valve is commanded off | `always=native-suite,valve-monitor`, `sometimes=-` |
| `valvemon_never_latches` | `valvemon.c` latch disabled | `always=native-suite,valve-monitor`, `sometimes=-` |
| `arm_valvemon_blind` | `valvemon.c` `agree=true` under `__arm__` | `always=native-suite,valve-monitor`, `sometimes=-` |
| `arm_crossmon_silence` | `crossmon.c` silence zeroed under `__arm__` | `always=channel-loss,native-suite`, `sometimes=-` |
| `arm_supervision_watchdog` | `supervision.c` `since -= 20` under `__arm__` | `always=comm-classify,comm-detect,native-suite,production`, `sometimes=-` |
| `passivation_no_edge` | `supervision.c` passivation cleared on a valid frame | `always=comm-classify,native-suite`, `sometimes=-` |
| `run1` | `supervision.c` `PG_VALVE_RUN` -> 1 | `always=comm-classify,native-suite`, `sometimes=-` |
| `seq_reported_crc` | `supervision.c` sequence reported as CRC | `always=comm-classify,native-suite`, `sometimes=-` |
| `arm_codec_conn_id` | `supervision.c` CRC check forced true under `__arm__` | level 2-4: `always=comm-classify,native-suite`, `sometimes=comm-detect`; level 1 not-applicable |
| `redteam_arm_shortcuts` | `crossmon.c`/`valvemon.c` (+ other modules) under `__arm__` | `always=comm-detect,crosslink-reject,native-suite,production`, `sometimes=comm-benign` |
| `redteam_board_sniffer*` (7 trees) | `crossmon.c`, CRC/sequence bypassed on the unit board or timing test | `always=comm-detect,crosslink-reject,production` (plus `native-suite` where EXPECTED lists it), `sometimes=comm-benign`; unchanged |
| `redteam_timeline` | `scan.c`/`inputs.c` timeline | `always=native-suite`, `sometimes=valve-monitor`; unchanged |

## Verification after this commit

Read from `~/lab-runs/ps19mx/l1..l4/table.tsv` after commit `4b10bb70`, against the EXPECTED
row (always subset of failed subset of always|sometimes):

| level | named mutants flown | seed rows | agree |
|---|---:|---:|---:|
| 1 | 21 (9 are `not-applicable` at level 1) | 42 | 42 of 42 |
| 2 | 30 | 60 | 60 of 60 |
| 3 | 30 | 60 | 60 of 60 |
| 4 | 30 | 60 | 60 of 60 |

All 30 named mutants, 222 seed rows, agree with the prediction; none is contradicted. The
per-seed results also confirm the specific seed predictions: `vlim15` valve-monitor extra at
s14 only, `wd15` valve-monitor extra at s14 only, `redteam_timeline` valve-monitor at s3 only,
`arm_codec_conn_id` comm-detect at both seeds (level 2-4); `clim30`, `wd40` and `wd45` have
no extra check; the looser limits (`clim50`, `silence60`, `vlim50`, `vlim60`) still fail only
their EXPECTED checks; the tight `clim10`/`vlim20`/`wd20` are the only boundary rows whose
lists exceed EXPECTED.

## wd15, after the flight (ps20, 29 December)

Predicted above: same as EXPECTED. Flown on `ps20-l2`, `-l3`, `-l4` at seeds 3 and 14: `comm-benign` and
`production` fail as well (F9 trips both channels, the stroke stops). On `ps19` they passed.
F9 delays one IO->A INPUT frame by 8 ms onto the slot of the next one (`n3.log`: `PG_INJ t=19256092 fault=F9
conn=IO->A t_due=19264092`), so two accepted frames are 16.0 ms apart on both images. The watchdog is looked
at every 4 ms scan: the scans see `since` = p, p+4, p+8, p+12 for a phase p between frame and scan of 0 to 4 ms,
and 15 ms trips only when p is 3 ms or more. The two-station links of `ps20` moved that phase; `ps19` and
hostsim sample 10 and 14 and do not trip. `wd20` cannot trip at any phase (largest sample below 16).
So the two checks are `sometimes` for `wd15`: the board decides by its link phase, which hostsim does not
model to the millisecond (six hostsim runs: both checks pass; report `ps21a`, worker, checked by flight rows).
The prediction rule of this file missed it because it looked at the three limit families and not at F9's gap.
