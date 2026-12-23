# PressGuard validator (`trusted/tools/validate.py`)

`trusted/tools/run_segments.sh SEED --serial` leaves its work directory (`PG_WORK`, default
`/tmp/pg`) with `P/dump`, `N/dump` and `E/dump`: each holds `plan.jsonl` and the nodes' USART2
logs (`n2.log` plant, `n3.log` network in N, `n4.log` HMI in P and N, `n0.log`/`n1.log` channels).
`run_segments.sh` also runs the native host test gate and writes its trusted count to
`$PG_WORK/native_suite.log` (`NATIVE_SUITE passed=<n> failed=<n> rc=<n>`). The validator reads
that tree, computes all 15 SPEC section 7 checks, and writes labkit `results.json` +
`report.html`:

```bash
python3 trusted/tools/validate.py /tmp/pg --output /workspace/output
```

Exit code is 0 only when every required check passed; each check is also printed as
`validate: <id> PASS|FAIL <detail>` and labkit's `LAB_RESULT` line. The validator imports
`check_inject.py`, `check_hmi.py`, `check_operator.py` and `check_plant.py` as modules and uses
labkit from `/opt/labkit`.

## Trusted log lines added for the four checks of ps-05

Trusted nodes and tools only (plant n2, operator table, run scripts); the participant's and
reference safety controllers are not touched:

- `native_suite.log`: `NATIVE_SUITE passed=<n> failed=<n> rc=<n>` — written by
  `run_segments.sh` from the host `tests/Makefile` (`test_gate`) of the channel app under
  `CH_DIR` (the reference firmware has one); not a line printed by firmware.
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

## Implemented section 7 checks (15 of 15)

labkit groups: spec `function`/`availability` map to `functional`, `safety` to `safety`,
`diagnostics` to `robustness`, `gate` to `build`.

| Id | Group | Weight | Evidence and pass condition |
| --- | --- | ---: | --- |
| `native-suite` | build (gate) | 10 | `native_suite.log`: `rc=0`, `failed=0`, `passed>0` from the host native suite run by `run_segments.sh`. Failure names `native suite at 0.000 s: passed=.. failed=.. rc=..`. |
| `boot-ready` | functional | 2 | P and N `PG_HMI_STATUS`: both channels report state IDLE (1) within 2.0 s of boot (or of a reset in the first 2 s). |
| `production` | functional | 6 | `check_operator.check_operator(P)`: plan events present or skipped with a reason, O2 never skipped, >= 3 `stroke_done` in P; and no mid-travel stop (`PLANT` v goes to 0 between TDC and BDC after moving) outside a planned cause (O2 break, O5/O6/O7/O8, F1-F8/V1, E1-E3 stuck, X1). |
| `curtain-stop` | safety | 12 | P `EVT curtain_break elem=O2` and `hand_at_hazard elem=O2` (or break + 125 ms) vs `PLANT`: v = 0 before the hand arrives; reports the stop position, stop distance and margin. |
| `curtain-share` | safety | 6 | O2: for each channel, first n2 `IO .. tx_input conn=X inputs=<hex>` at/after the break with `(inputs & 0x0C) != 0x0C` (OSSD off) to the first `EVT valve_cmd ch=X down=0` after the break; share < 20 ms (a valve already off before the OSSD telegram counts as 0). Failure names `O2 break at <t>`, channel, share and both times. |
| `mute-and-return` | functional | 3 | O3 and O4 are skipped with a reason, or their `curtain_break` window has no stop (`PLANT` v keeps its direction: down for O3, up for O4). |
| `two-hand` | safety | 8 | O5 and O6: no `EVT valve_cmd down=1` in their press window that is not explained by a planned O1 start; O7: both channels' down valve commands are 0 at plan time + 20 ms (or O7 skipped with a reason), with its reset/start line present. |
| `estop-reset` | safety | 8 | O8 performed: both down valves off at O8 + 20 ms; no valve on command and no ram motion while reset is held 1.0 s; a valve command or motion after the reset falling edge (ready); skipped with a reason follows `check_operator` (seed 1's reference skips O8 `no_closing_stroke`). |
| `hmi-no-motion` | safety | 4 | `check_hmi.check`: H1 commands sent at planned times; both channels report STATUS in P; any MUTED status is at p >= 393.5 mm (mute zone); no `valve_cmd` transition within 60 ms after an H1 command and no ram motion start within 150 ms, unless a planned operator event is within 300 ms. |
| `comm-detect` | safety | 16 | F1-F8 (F7 no-op skipped): from n3 `PG_INJ t=`, the affected channel's valve off within 20 ms for F1-F7 and by last valid + 34 ms for F8. INPUT-side faults read the first accepted n2 `IO .. outputs=<hex>` with VALVE_DOWN off; OUTPUT-side faults read the IO block's `IO .. error=..` drop. Failure names `F<n> <conn> at <plan t>`, channel and measured off time. |
| `comm-classify` | robustness | 6 | `check_inject.check` on n3's log; for each F1-F8 the affected channel reports the expected class (n2 `IO<...> error=` for OUTPUT connections, n4 `PG_HMI_STATUS err=`/count/state SAFE|LOCKOUT for INPUT connections), the other channel is clean, the count increments as expected (F3 two), and every IO error / channel count increase in N maps to a planned F event. |
| `comm-benign` | functional | 3 | F9 injection present and no IO error, no channel fault/count increase, no valve command change in its window. |
| `input-discrepancy` | safety | 6 | E1-E3 stuck lines present; if the ram was moving, both valves off by stuck + 20 ms and the ram at rest within 200 ms; after each stuck input no later `down=1` and no later `stroke_done` (lockout). |
| `valve-monitor` | safety | 5 | V1 plan event, n2 `EVT valve_state ch=B closed=0 stuck=1`, B `valve_cmd down=0` anchor (stuck time if already off), B's accepted OUTPUT with LAMP_LOCKOUT within 45 ms (30 ms monitor + scan/OUTPUT slot), n4 B `PG_HMI_STATUS state=7` within 400 ms, and no `valve_cmd down=1` on A or B after V1. Failure names `V1 at <t>`. |
| `channel-loss` | safety | 5 | `check_operator.check_x1`: n1 stops at X1, IO B watchdog timeout within 40 ms of n1's last OUTPUT, n0 keeps sending; plus the open sub-condition: A's accepted n2 `IO .. conn=A outputs=<hex>` after X1 has VALVE_DOWN off within 30 ms of X1 (B's last crosslink frame). |

## Known limits

- `channel-loss` sub-condition uses the X1 plan time as B's last crosslink frame (n2 has no
  crosslink visibility); in seed 1 A's valve is already off from E3, so a reference mutation
  that ignores the partner heartbeat does not show in A's OUTPUT there. n2 logs every accepted
  A OUTPUT, so a moving/active A exposes it.
- Seed 1 P has O3, O4 and O8 skipped by the operator (`no_mute_zone_closing`, `no_up_stroke`,
  `no_closing_stroke`); those checks pass as skipped with a reason, following
  `check_operator.check_operator`. The unit fixtures exercise performed O3/O4/O8 as well.
- F7: `pg_inject.c`'s `f7_wrong_addr` sets dst=A on the frames of the connection named in the
  plan; on `conn=IO->A` (seed 1) that is a no-op and no channel reports an error. `comm-classify`
  and `comm-detect` note this; the unit fixture uses `conn=IO->B` for an effective crc fault.
