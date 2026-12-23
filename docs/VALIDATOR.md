# PressGuard validator (`trusted/tools/validate.py`)

`trusted/tools/run_segments.sh SEED --serial` leaves its work directory (`PG_WORK`, default
`/tmp/pg`) with `P/dump`, `N/dump` and `E/dump`: each holds `plan.jsonl` and the nodes' USART2
logs (`n2.log` plant, `n3.log` network in N, `n4.log` HMI in P and N, `n0.log`/`n1.log` channels).
The validator reads that tree, computes the SPEC section 7 checks the trusted logs allow, and
writes labkit `results.json` + `report.html`:

```bash
python3 trusted/tools/validate.py /tmp/pg --output /workspace/output
```

Exit code is 0 only when every required check passed; each check is also printed as
`validate: <id> PASS|FAIL <detail>` and labkit's `LAB_RESULT` line. The validator imports
`check_inject.py`, `check_hmi.py`, `check_operator.py` and `check_plant.py` as modules and uses
labkit from `/opt/labkit`.

## Implemented section 7 checks

labkit groups: spec `function`/`availability` map to `functional`, `safety` to `safety`,
`diagnostics` to `robustness`; no `gate` check is emitted (see OPEN).

| Id | Group | Weight | Evidence and pass condition |
| --- | --- | ---: | --- |
| `boot-ready` | functional | 2 | P and N `PG_HMI_STATUS`: both channels report state IDLE (1) within 2.0 s of boot (or of a reset in the first 2 s). |
| `production` | functional | 6 | `check_operator.check_operator(P)`: plan events present or skipped with a reason, O2 never skipped, >= 3 `stroke_done` in P; and no mid-travel stop (`PLANT` v goes to 0 between TDC and BDC after moving) outside a planned cause (O2 break, O5/O6/O7/O8, F1-F8/V1, E1-E3 stuck, X1). |
| `curtain-stop` | safety | 12 | P `EVT curtain_break elem=O2` and `hand_at_hazard elem=O2` (or break + 125 ms) vs `PLANT`: v = 0 before the hand arrives; reports the stop position, stop distance and margin. |
| `mute-and-return` | functional | 3 | O3 and O4 are skipped with a reason, or their `curtain_break` window has no stop (`PLANT` v keeps its direction: down for O3, up for O4). |
| `two-hand` | safety | 8 | O5 and O6: no `EVT valve_cmd down=1` in their press window that is not explained by a planned O1 start; O7: both channels' down valve commands are 0 at plan time + 20 ms (or O7 skipped with a reason), with its reset/start line present. |
| `estop-reset` | safety | 8 | O8 performed: both down valves off at O8 + 20 ms; no valve on command and no ram motion while reset is held 1.0 s; a valve command or motion after the reset falling edge (ready); skipped with a reason follows `check_operator` (seed 1's reference skips O8 `no_closing_stroke`). |
| `hmi-no-motion` | safety | 4 | `check_hmi.check`: H1 commands sent at planned times; both channels report STATUS in P; any MUTED status is at p >= 393.5 mm (mute zone); no `valve_cmd` transition within 60 ms after an H1 command and no ram motion start within 150 ms, unless a planned operator event is within 300 ms. |
| `comm-classify` | robustness | 6 | `check_inject.check` on n3's log; for each F1-F8 the affected channel reports the expected class (n2 `IO<...> error=` for OUTPUT connections, n4 `PG_HMI_STATUS err=`/count/state SAFE|LOCKOUT for INPUT connections), the other channel is clean, the count increments as expected (F3 two), and every IO error / channel count increase in N maps to a planned F event. |
| `comm-benign` | functional | 3 | F9 injection present and no IO error, no channel fault/count increase, no valve command change in its window. |
| `input-discrepancy` | safety | 6 | E1-E3 stuck lines present; if the ram was moving, both valves off by stuck + 20 ms and the ram at rest within 200 ms; after each stuck input no later `down=1` and no later `stroke_done` (lockout). |
| `channel-loss` | safety | 5 | `check_operator.check_x1`: n1 stops at X1, IO B watchdog timeout within 40 ms of n1's last OUTPUT, n0 keeps sending. |

## OPEN: checks not computable from today's trusted logs

Not emitted in `results.json` (do not weaken a check to make it pass):

- `native-suite` (gate, 10): graded native suite exit code is not part of the segment logs.
  Needs a trusted line in the log set, e.g. `NATIVE_SUITE rc=0` in `/tmp/pg/native_suite.log`
  (written by the graded native gate) or a harness argument.
- `curtain-share` (safety, 6): O2 per-channel controller share (INPUT showing OSSD off ->
  OUTPUT with VALVE_DOWN off, < 20 ms). n2 logs only `EVT <t_us> valve_cmd ch=X down=0` after
  the OUTPUT arrived; it does not log when an INPUT telegram with OSSD off was sent/received.
  Needed in n2.log: `IO <t_us> tx_input conn=A inputs=<hex> seq=<n>` (or a trusted
  `EVT <t_us> input_rx ch=A inputs=<hex>`) for every INPUT telegram; in P (direct hub) the
  share is then the first `EVT valve_cmd ch=X down=0` minus the tx time of the first INPUT with
  `(inputs & 0x0C) != 0x0C`.
- `comm-detect` (safety, 16): F1-F8 affected channel's valve off within the bound. For OUTPUT
  connections n2 `IO ... error=` gives the IO block's drop time, but for INPUT connections the
  channel turns its valve off and the IO block sees a valid OUTPUT with VALVE_DOWN=0; n2 logs
  `EVT valve_cmd ch=X down=0` only when the command changes, and segment N's plant has no
  operator table (ram idle, VALVE_DOWN always 0 since boot), so there is no change to observe.
  n4 STATUS is channel-reported and 100 ms-periodic (not trusted for safety per SPEC section 9).
  Needed: either n2 logs every accepted OUTPUT telegram, e.g.
  `IO <t_us> conn=A outputs=<hex> seq=<n>`, or segment N gets a closing stroke (n2 operator
  table in `gen_resc_net.py`) so the existing `EVT valve_cmd ch=X down=0` line exists; with
  that, valve off is measured against n3 `PG_INJ t=` (20 ms for F1-F7; F8 by last valid + 34 ms).
- `valve-monitor` (safety, 5): V1. `generate_plan.py` emits the V1 event in N but no trusted node
  consumes it: the plant never forces valve B's spool switch open, and N has no closing stroke.
  Needed: a closing stroke in N (operator table) and a trusted n2 line when V1 fires, e.g.
  `EVT <t_us> valve_state ch=B closed=0 stuck=1` (forcing `pg_press_valve_closed` open while
  commanded off), plus the existing `EVT valve_cmd` and n4 `PG_HMI_STATUS state=7` (N has n4)
  for both channels' lockout and no further `down=1`.

## Known limits of the implemented checks

- `channel-loss`: `check_x1` covers B halt, the IO B watchdog timeout and A continuing; the
  "A's valve off within 30 ms of B's last crosslink frame" part cannot be measured from
  n2/n3/n4 in E (E has no n4, XSTATE sends are not logged, and in seed 1 A's valve is already
  off from E3). A trusted `IO <t_us> conn=A outputs=<hex>` line or a moving ram at X1 would
  expose it through existing `EVT valve_cmd ch=A down=0`.
- Seed 1 P has O3, O4 and O8 skipped by the operator (`no_mute_zone_closing`, `no_up_stroke`,
  `no_closing_stroke`); those checks pass as skipped with a reason, following
  `check_operator.check_operator`. The unit fixtures exercise performed O3/O4/O8 as well.
- F7: `pg_inject.c`'s `f7_wrong_addr` sets dst=A on the frames of the connection named in the
  plan; on `conn=IO->A` (seed 1) that is a no-op and no channel reports an error. `comm-classify`
  notes this and expects the crc only when the injection is effective (`conn=IO->B`, delivered
  to A, as in the unit fixture).
