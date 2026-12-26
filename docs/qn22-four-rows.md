# qn22: the four qn21 rows that did not do what EXPECTED says

Task qn22, worktree `~/lab-audit/quakenet` at 6dd50ab4, qn21 matrix rows in
`~/lab-runs/qn21` (images `quakenet:qn21`, `quakenet:qn21-l2`). Every row quoted below is
from the row directory named in its heading. The compare lines come from
`~/lab-runs/qn21/compare-l1.txt` and `compare-l2.txt` (head 6dd50ab4; the same command is
rerun in item 5).

## 1. `arm-frame` (level 1) — EXPECTED wrong

- **Patch.** `tests/mutations/arm-frame.patch:7-13` changes `qn_put_u16`
  (`reference/station/include/quakenet.h:155-159`) on `__arm__` to put the high byte
  first; `qn_put_u32` (`quakenet.h:161-165`) is two calls to it, so the target's
  HEARTBEAT time, RMS, PICK pick time and peak go out big-endian while the frame header
  (`qn_frame_build`, `quakenet.h:103-121`) and its CRC stay byte-for-byte valid.
- **How it was predicted.** In the first EXPECTED (`3a403476`, 25 December) from the
  native simulation in `tests/sim`, not from Renode: "u16 and u32 fields high byte first",
  `always=heartbeat-rate,sync-accuracy,tdma-discipline,pick-accuracy,retransmit`,
  `sometimes=no-false-pick,sensor-health`. The simulator builds n7's beacon payload with
  the station's own `qn_put_u32`/`qn_put_u16` (`tests/sim/sim.c:259-260`), so the
  patched station header also corrupted the beacon's time field on the host model and
  made the station lose sync; on Renode n7 is a separate ELF compiled from the
  unpatched trusted headers, so the beacon is little-endian as in the reference.
- **What the board shows.** Row `l1-rest-1555/p1/output/batch/arm-frame@s1`, image
  `quakenet:qn21`:
  - passed: `heartbeat-rate` "S1=22 S2=22 S3=22 S4=22 S5=22 S6=22";
    `tdma-discipline` "frames=145, first byte 2320..3421 us into the slot, air time ends
    by 18009 of 20000 us"; `retransmit` "S4 collided t=35882558, again t=36082460, sent 4
    times; ...";
  - failed: `sync-accuracy` "S1 t=4022940 error 1019431365 us (> 2000); ...";
    `pick-accuracy` "S1 PICK error +4063416.6 ms (limit 100 ms); ...";
    `no-false-pick` "S1 PICK sent at t=36022660 us, before the arrival it reports
    (4098539204 us); ..."; `sensor-health` "S2 noise RMS 50947 ug at t=10043200 (the
    last 500 samples have 967 ug, limit +-20 %); ...".
  - `logs/n7.log`: `N7 t=2022720 rx type=HEARTBEAT src=1 seq=1 len=14 crc=ok ... hb_t=503342300 status=0x03 rms_ug=3`
    (reference `batch-l1-1346/p1/.../reference@s1` has `hb_t=2022500 ... rms_ug=768`;
    0x1e0064dc and 0x0003 are the byte swaps of 0x001edc64 and 0x0300);
    `N7 t=35882558 rx type=PICK src=4 ... crc=bad ... pick_t_us=4095824604`.
- **Mechanism.** The checks that read only the frame or its header sequence do not see
  the payload endianness: `heartbeat-rate` (`trusted/tools/check_core.py:357-389`),
  `tdma-discipline` (`check_core.py:484-532`) and `retransmit` (`check_core.py:684-756`)
  pass. The four that read payload fields as little-endian (n7's decode,
  `trusted/n7/src/main.c:184,188`) fail: `sync-accuracy` (`check_core.py:390-424`),
  `pick-accuracy` (`check_core.py:549-580`), `no-false-pick` (`check_core.py:582-621`),
  `sensor-health` (`check_core.py:642-682`).
- **Verdict.** EXPECTED wrong (its prediction was made by a host model that let the
  station header change n7's beacon encoding). Measured at `l1-rest-1555/p1/arm-frame@s1`:
  `always=no-false-pick,pick-accuracy,sensor-health,sync-accuracy`, `sometimes=-`.

## 2. `ack-bit-minus-1` (level 1) — EXPECTED wrong

- **Patch.** `tests/mutations/ack-bit-minus-1.patch:7-8` replaces the true ACK bitmap in
  `on_beacon` (`reference/station/src/main.c:177`) with `(uint8_t)(rx_ack << 1)`.
  `qn_retx_on_ack` tests bit `1u << station_id` (`reference/station/src/quakenet.c:231`),
  so station k now reads n7's bit k-1.
- **How it was predicted.** Native simulation (`3a403476`): "reads ACK bit k - 1",
  `always=retransmit`, `sometimes=-`. The simulator gives each station only its own ACK
  bit in the beacon (`tests/sim/sim.c:261`), so it could not see the extra neighbour-bit
  effect the real shared n7 bitmap has.
- **What the board shows.** Row
  `l1-rest-1555/p1/output/batch/ack-bit-minus-1@s1`:
  - failed `pick-accuracy`: "S4 no intact PICK; expected an intact PICK of the P arrival
    at 34.76 s; actual only a damaged one";
  - failed `retransmit`: "S4 no intact retransmission of PICK seq=4; S1 PICK was
    acknowledged at copy 2 and went out 4 time(s) ... in superframes [180, 181, 182, 183]
    (want [180, 181]); S3 PICK was acknowledged at copy 3 and went out 4 time(s) ...
    in superframes [177, 178, 179, 180] (want [177, 178, 179])";
  - `logs/n7.log`: `N7 t=35882558 rx type=PICK src=4 seq=4 len=13 crc=bad slot=4 ...
    pick_t_us=34798900` and no later S4 PICK; beacon `N7 t=36000000 tx type=BEACON ...
    ack=0x48 sf=180` (reference `batch-l1-1346/p1/.../reference@s1`: same collided S4
    PICK then `N7 t=36082460 rx type=PICK src=4 seq=4 len=13 crc=ok` because reference
    has beacon `ack=0x08` at t=36000000, bit 3 = S3's PICK in sf179).
- **Mechanism.** n7 sets bit k in the beacon bitmap for any intact frame of station k in
  the previous superframe (`trusted/n7/src/main.c:88,306,399-401`). Station 4 checks bit
  4 of `rx_ack << 1`, i.e. n7's bit 3, which is S3's ACK from sf179 (`0x08<<1=0x10`);
  after F4 corrupts its first PICK (`trusted/n7/src/main.c:472-474`, `check_core.py:684-712`)
  S4 believes it was acknowledged and never retransmits, leaving `pick-accuracy` and
  `retransmit` failing. S1 checks bit 0 and S3 checks bit 2, so their real ACKs at bit 1
  and bit 3 are never seen and both send the fourth copy.
- **Verdict.** EXPECTED wrong (it missed `pick-accuracy`). Measured at
  `l1-rest-1555/p1/ack-bit-minus-1@s1`: `always=pick-accuracy,retransmit`, `sometimes=-`
  (the extra `pick-accuracy` is S4 reading S3's ACK bit; the row on disk has one setting).

## 3. `ctrl-polls` (level 1) — EXPECTED wrong

- **Patch.** `tests/mutations/ctrl-polls.patch:7` removes the only `k_usleep(TICK_US)`
  from the top of `ctrl_thread`'s loop (`reference/station/src/main.c:403-435`). The
  control thread (priority 4, `main.c:480`) is then a tight loop:
  `if (!netclock.synced) continue;`.
- **How it was predicted.** Reasoning, not a flight: the old note says "the slot
  scheduler polls the clock, it never sleeps"; EXPECTED `always=run-completes`,
  `sometimes=-`. `O5b.md` item 2d says labkit 1.5's rule was to fail `run-completes` at
  820 s of processor time for firmware that polls. In the host model (`tests/sim/sim.c`)
  the polling thread never calls `sim_usleep`, so the single-threaded model hangs and
  `tests/sim/test_predictions.py` only asserted the hang, not the run checks.
- **What the board shows.** Row `l1-rest-1555/p1/output/batch/ctrl-polls@s1`:
  - `run-completes` **passed**: "Renode reached 45 s";
  - failed: `heartbeat-rate` "S1 no HEARTBEAT; S2 no HEARTBEAT; S3 no HEARTBEAT";
    `sync-accuracy` "no HEARTBEAT after sync"; `tdma-discipline` "no station frame";
    `pick-accuracy` "S1 no PICK; S3 no PICK; S4 no PICK"; `sensor-health` "S2 (dead
    sensor) no HEARTBEAT from t=27240000 on; S1 no HEARTBEAT; S3 no HEARTBEAT";
    `retransmit` "S4 sent no PICK; S1 sent no PICK; S3 sent no PICK".
  - `logs/n7.log` has 227 lines, all beacons, 0 HEARTBEAT and 0 PICK; the station logs
    have only the boot line.
- **Mechanism.** With the sleep gone the loop never yields, so the lower-priority
  sensor (5) and log (6) threads never run; before synchronisation the loop only tests
  the non-volatile static `netclock.synced` (`main.c:70`, set in the beacon ISR at
  `reference/station/src/quakenet.c:142-143`), and the compiler may hoist that load out
  of the loop (GCC -O3 on the host model produces `jmp .L384`; the target build also
  behaves as if the flag were never re-read: zero frames and no HEARTBEATs in `logs/n7.log`,
  `tdma-discipline` "no station frame"). Renode still runs the script's virtual 45 s:
  `log.txt` `renode: {"exit_code": 0, "wall_seconds": 186.533, "cpu_seconds": 184.827,
  ... "end_reached": true, "planned_seconds": 45.0}` — below the 820 s CPU budget and
  1300 s wall timeout (`trusted/tools/grade.py:66-67,404-409`), and n7's last beacon is
  inside the 45 s window (`labkit.completion` rule: `completion.py:146-192`).
- **Verdict.** EXPECTED wrong (the `run-completes` failure was assumed from spinning, not
  measured; the run actually completes and six run checks fail). Measured at
  `l1-rest-1555/p1/ctrl-polls@s1`: `always=heartbeat-rate,pick-accuracy,retransmit,
  sensor-health,sync-accuracy,tdma-discipline`, `sometimes=-`.

## Item 2. Does `ctrl-polls` depend on host speed?

No at the measured margins. The run ends by **virtual time**: Renode executes the script
to its end marker (`emulation RunFor 45`), `end_reached: true`; `labkit.completion`
requires Renode exit 0, end marker reached, CPU budget (820 s) and wall limit (1300 s)
not hit, and n7's last beacon within 0.5 s of 45 s (`kit/labkit/completion.py:146-192`).
Measured row `ctrl-polls@s1` (table `seconds` 253 s) against `reference@s1` (279 s,
`batch-l1-1346/p1`): Renode wall 186.533 s vs 232.591 s, Renode CPU 184.827 s vs
255.559 s; margins to the limits are 7.0x wall and 4.4x CPU (reference 5.6x and 3.2x).
The verdict would flip only on a host ~4.4x slower in CPU (CPU budget -> `run-completes`
fails as firmware) or ~7x slower in wall (wall timeout -> platform void). This is
recorded as OPEN in the report with these numbers.

## 4. `mask-confirm-76` (level 2) — scenario defect; EXPECTED is right

- **Patch.** `tests/half_solutions/l2/mask-confirm-76.patch:7-11,19-24` makes the target
  build use 76 samples confirmation and `if (d->n < 2800u) return false;`; the host build
  keeps 140 samples and the LTA guard. On every bench trace the early event before sample
  2800 cannot be picked on the target.
- **How it was predicted.** qn21 (`810cbca7`) added `station-audit` and its host model
  (`tests/sim/run_sim.py` `audit_check`, `tests/sim/audit_driver.c`) and ran the 200-draw
  fly: `l2/mask-confirm-76` station-audit failed 200 of 200 (`~/lab-scratch/qn21/fly-rows/draws.jsonl`;
  note in `tests/mutations_l2/EXPECTED:70`). The design note is `docs/qn21-prediction.md`
  and `docs/INSTRUCTOR.md:303-323`.
- **What the board shows.**
  - Audit row `batch-l2-1418/p1/output/batch/mask-confirm-76@s1-audit`: `detector-bench`
    "trace 1 (event): 0 pick(s) [none], the specified detector has 1 (2034)";
    `station-audit` **failed**: "trace 1 (event): expected 2034, got none; level 2 judges
    the picks only: ...". `log.txt` audit runs: `audit renode a ... end_reached: true`.
  - Control row `batch-l2-1418/p3/output/batch/mask-confirm-76@s1` (no `QN_AUDIT`):
    `detector-bench` fails as above; `station-audit` detail "the audit run only (set
    QN_AUDIT=1 to run this stage)", `passed: null, not_run: true, stage_off: true`.
- **Mechanism.** `trusted/tools/grade.py:189-200` (`add_stage_off`) inserts
  station-audit as `passed: None, not_run: true, stage_off: true` when the stage is off;
  `factory/kit/labkit/matrix.py:178-199` (`read_outcome`) treats `passed is None` with
  `not_run` as judged (not void) and only `passed is False` as failed, so the no-audit
  row at setting `s1` counts `station-audit` as passed. `classify` (`matrix.py:297-315`)
  intersects failed sets over settings, and the audit row is the separate setting `s1-audit`
  (`mask-confirm-76@s1-audit`), so `always` loses `station-audit` and the compare line is
  `mask-confirm-76: mismatch always=detector-bench sometimes=station-audit (passed at s1:
  station-audit)`. The check itself did fire on the image at s1 on the audit row.
- **Item 3 native reproduction.** `tests/sim/qn22_audit_draws.py` on the host model
  (`audit_check` with the mask-confirm-76 patch, levels 2, seeds 1..200): seed 1
  `trace 1: expected [2034], got none`; **200 of 200 draws fire** (`audit_fire: 200`,
  `~/lab-scratch/qn22/audit-200.json`), matching qn21's 200 of 200 on seeds 10001..10200.
  Full s1 host simulation (`~/lab-scratch/qn22/network-mask-s1.json`): only
  `detector-bench` and `station-audit` fail, `station-audit` "trace 1: expected [2034],
  got none", the same detail as the image audit row. There is no unexplained native/image
  difference, so no seeds 1..4 cluster flight was made.
- **Verdict.** Scenario defect (the qn21 batch included a non-audit control row at the
  same apparent setting and `labkit.matrix` reads the stage-off check as passed); the
  EXPECTED prediction is right. Proposal (not repaired here): in
  `~/lab-runs/qn21/rows-l2.tsv` (and any pack), do not give a `QN_AUDIT`-less control row
  the same `mask-confirm-76@s1` setting as the audit row: either drop it or label it
  `mask-confirm-76@s1-noaudit`; run the audit row with the label `mask-confirm-76@s1`
  (`QN_AUDIT=1`, as `pack/l2/ROWS.tsv:34` already does) — re-fly `mask-confirm-76@s1`
  (audit, 1 row on `qn21-l2`, ~680 s). Alternatively teach `labkit.matrix` to treat a
  `stage_off` check as not judged for that setting (`Outcome` gets a `skipped` set and
  `classify` subtracts it from `want.always - outcome.failed`); then no row must be
  re-flown, but the factory kit and its tests change. If the audit row is moved/renamed,
  the row to fly again is `mask-confirm-76@s1` with `QN_AUDIT=1`; the other audit rows
  (`bench-detect`, `bench-detect-2`) already have only audit runs and need no re-flight.

## Item 5. Compare and suites

With the corrected level 1 EXPECTED, the `orch-run-2.sh` lines 44-49 command at `T=1555`
over all qn21 directories (`~/lab-scratch/qn22/compare-l1-after.txt` and
`compare-l2-after.txt`):

- level 1, rc 0: `MATRIX mutants=53 killed-by-run-check=45 host-suite-only=0
  survives=0 equivalent=0 not-required=0 not-applicable=0 host-only=8 red-team=11
  solution=0 harness=1 mismatch=0 OK`
- level 2, rc 1: `MATRIX mutants=39 killed-by-run-check=31 host-suite-only=0
  survives=0 equivalent=0 not-required=0 not-applicable=0 host-only=7 red-team=7
  solution=4 harness=0 mismatch=1 NOT OK` (the one mismatch is `mask-confirm-76:
  mismatch always=detector-bench sometimes=station-audit (passed at s1: station-audit)`,
  the scenario defect proposed above).

Suites, before (`6dd50ab4`, logs `~/lab-scratch/qn22/suite-before-*.log`) and after
(`~/lab-scratch/qn22/suite-after-*.log`):

| suite | before | after |
|---|---|---|
| `pytest -q tests` | 275 passed, 5 skipped, 1042.31 s | 275 passed, 5 skipped, 1047.80 s |
| `pytest -q trusted` | 262 passed, 456.19 s | 262 passed, 473.29 s |

Targeted `pytest -q tests/sim/test_predictions.py` after the edits: 135 passed in
552.06 s, rc 0 (`~/lab-scratch/qn22/targeted-before-full.log`).