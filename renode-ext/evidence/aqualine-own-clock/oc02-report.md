# oc02 — AquaLine own-clock failure: where the exchange breaks and which repair piece fixes it

Start: 2026-12-29 05:57 (`date +%H:%M`).

No git tree changed. Work in `~/lab-runs/oc02/` (copy of `~/lab-runs/oc01/src`).

## Step 1 — diagnosis from the two recorded runs (no build)

Sources: `~/lab-runs/aql21/l1-pair-25093745/output/batch/reference@p0/output/logs/` (shared clock,
pass) and `~/lab-runs/oc01/l1-first/p1/output/batch/reference@p0/output/logs/` (own clocks,
fail). The monitor `n5.log` (`N5 FRAME ...`) logs every complete frame on the bus; `n0.log` is
the PLC's own event log (ONLINE / TIMEOUT / EXC only).

### First 2 s, aql21 (shared clock): 16 boot frames, then polls every ~20 ms

PLC boot transactions (request time -> answer time, both as nodes log them; request is
`N5 FRAME ... hex=<unit><fc>...`, answer is the next frame):

| request t (us) | unit | fc | answer t (us) | delta (ms) | next request |
|---|---|---|---|---|---|
| 3902 | 3 | 04 read | 15102 | 11.2 | 17902 u1 06 |
| 17902 | 1 | 06 write | 31102 | 13.2 | 33902 u1 05 |
| 33902 | 1 | 05 coil | 47102 | 13.2 | 49902 u2 06 |
| 49902 | 2 | 06 write | 67102 | 17.2 | 69902 u1 06 |
| 69902 | 1 | 06 write | 83102 | 13.2 | 85902 u1 05 |
| 85902 | 1 | 05 coil | 99102 | 13.2 | 101903 u2 06 |
| 101903 | 2 | 06 write | 119103 | 17.2 | 121903 u2 05 |
| 121903 | 2 | 05 coil | 139103 | 17.2 | **142007 u3 04** |
| 142007 | 3 | 04 read | 153103 | 11.1 | 155903 u3 05 |
| 155903 | 3 | 05 coil | 167103 | 11.2 | 169903 u4 04 |
| 169903 | 4 | 04 read | 190104 | 20.2 | 342905 u3 04 |
| 342905 | 3 | 04 read | 354105 | 11.2 | 370405 u4 04 |
| 370405 | 4 | 04 read | 390106 | 19.7 | 499406 u1 04 |
| 499406 | 1 | 04 read | 512107 | 12.7 | 514407 u1 06 |
| ... continues at 100-200 ms poll cadence (1013 frames in 30 s) |||||

The first 8 exchanges are `actions_boot` (`reference/firmware/src/actions.c:268-291`); the poll at
142.007 ms is the first scheduled item after it (`sched.c:340-345`).

### First 2 s, oc01 (own clocks): the same 16 boot frames, then 860 ms of silence

The boot exchanges are identical, within 1-2 us of their stamps (`N1 SENT t=31015` instead of
`t=31000`, `n1.log`):

```
N5 FRAME t=121903 len=8 st=OK gap=2790 hex=02050000ff008c09
N5 FRAME t=139103 len=8 st=OK gap=17190 hex=02050000ff008c09
N5 FRAME t=999913 len=23 st=OK gap=860800 hex=0510000000070e00000003000005dc000000000000925d
N5 FRAME t=1038412 len=8 st=OK gap=38466 hex=0304000000013028
N5 FRAME t=1049112 len=7 st=OK gap=10690 hex=0304020320c1d8
```

against aql21's same lines:

```
N5 FRAME t=139103 len=8 st=OK gap=17190 hex=02050000ff008c09
N5 FRAME t=142007 len=8 st=OK gap=2894 hex=0304000000013028
N5 FRAME t=153103 len=7 st=OK gap=11085 hex=03040205d5023f
```

`n0.log` on oc01 has no TIMEOUT / EXC between the ONLINE lines at t=143516 and the unit 4
timeout at t=9277509 (`PLC t=9277509 unit=4 TIMEOUT`). The field nodes' clocks run fine in the
silence: `n1.log` has `N1 STATE t=201015`, `t=401015`, `t=601015`, `t=801015`, `t=1001015`.
What does arrive at t=999913 is the absolute 1 s HMI slot (`next_hmi_us`, `sched.c:310-338`):
HMI write, then tank read at 1038412, unit 1 writes at 1051412/1066412, tank coil at
1081412, analyzer read at 1106913, dose write at 1129913, HMI at 1181415; all these
exchanges complete normally (request seen, answer sent at reply delay, APPLY on the echo).
Then silence until the next absolute HMI slot at 2011423. In 30 s the PLC sends only the
frames the HMI branch sends: tank read and analyzer read once per HMI slot, plus control
writes; unit 1's 500 ms poll (`action_poll_pump`, `sched.c:32`, `sched.c:340-345`) never runs
(`poll-coverage u1 scheduled 58 seen 0`).

### The failing step

Not a lost, split, late or unanswered frame: **the request is never sent**. After boot the
PLC's main loop fails to dispatch any poll whose slot is overdue; it only dispatches when an
absolute deadline (`next_hmi_us` at `sched.c:337` / `sched.c:262`, or an alarm deadline)
passes. Source (`reference/firmware/src/`, md5 same as the pack's `reference/src`):

- `main.c:45-48`:
  `uint64_t now = sched_now_us(); uint64_t due = sched_due(); if (due <= now) {`
- `sched.c:243-257` `slot_due()`: `uint64_t now = now_us(); ... return due < now ? now : due;`
  — for an overdue item it returns a **fresh** clock read taken inside `sched_due()`.
- `main.c:54`: `k_sleep(K_USEC(wait < SLICE_MIN_US ? SLICE_MIN_US : wait > SLICE_MAX_US ? SLICE_MAX_US : wait));`
  — `wait = due - now` is a few microseconds (`< SLICE_MIN_US = 1000`), so it sleeps 1 ms.
- `sched.c:341`: `if (items[i].unit != UNIT_HMI && due_us >= slot_due(&items[i]))` — the same
  race inside `sched_run`: `slot_due()` reads the clock again after `due_us` was computed, so
  `due_us >= slot_due()` is false as well. (Also `sched.c:311` `now_us() >= slot_due(&items[0])`
  is false, which is why at 999913 the HMI write goes before the tank poll.)

With the shared clock (`mach create`, aql21) the master time source stands still inside n0's
turn (own-clock README, "The cause": master advances by the minimum over all CPUs; under
serial execution it stands still until the last machine runs), so successive `now_us()` reads
inside one call are equal: `due == now`, `due_us == slot_due()`, the poll runs, and the frame
goes out at 142007 us. With a clock per machine (`Machine(createLocalTimeSource:true)`) the
clock advances between the two reads (own-clock README: sub-quantum steps, e.g. 458 ns; on
oc01 `N1 SENT t=31015` against `t=31000` on aql21), so `due > now` by the microseconds spent
inside `sched_due()`, and the loop sleeps 1 ms forever until an absolute deadline. Every
exchange that is sent is fine; the poll is starved at dispatch.

## Step 2 — copy and patch

Copy `~/lab-runs/oc02/src` from `~/lab-runs/oc01/src` (no `.git-credentials` in it). Added
`trusted/tools/SyncedUARTHub.cs` byte-identical to the spike (`md5 ff04741786556a341220f8689f7302e4`).
`trusted/tools/gen_resc.py` reads `AQL_OC` (default `stock`) and emits the five variants:

- `stock`: unchanged 742565b9 script (`mach create`, `CreateUARTHub "rs485"`, no include);
- `clock`: `OwnClock.cs` include + `CreateMachineWithClock`, stock hub (as oc01);
- `clock+hook`: `clock` + `machine SyncBeforeWrites sysbus.nvic` per machine after its platform;
- `clock+hub`: `OwnClock.cs` + `SyncedUARTHub.cs` includes, `CreateMachineWithClock`,
  `emulation CreateSyncedUARTHub "rs485" 200` in place of the stock hub;
- `all`: own clocks, hook, synced hub.

The environment reaches `gen_resc.py`: `docker/scripts/entrypoint.sh` and
`trusted/tools/run_plc.sh` do not filter variables (`run_plc.sh:70` calls `gen_resc.py` with the
container environment, which carries the row's third column; oc01 proved `AQL_PHASE_MS=0`
arrives the same way). Patch `~/lab-runs/oc02/oc02.patch` touches only `trusted/tools/gen_resc.py`
and adds `trusted/tools/SyncedUARTHub.cs`.

## Step 3 — generated scripts

On this machine, `AQL_OC=<v> python3 gen_resc.py --plc ~/lab-scratch/oc02/plc.elf --node
~/lab-scratch/oc02/node.elf --faults full --seconds 30 --advance-immediately --out-dir
~/lab-scratch/oc02/gen/<v>`; outputs under `~/lab-scratch/oc02/gen/<v>/aqualine.resc`:

- `stock`: lines 4,10,19,28,37,46 `mach create "n0"`..`"n5"`; no include; line 55
  `emulation CreateUARTHub "rs485"`.
- `clock`: line 4 `include @.../OwnClock.cs`; lines 5,11,20,29,38,47
  `emulation CreateMachineWithClock "n0"`..`"n5"`; line 56 `emulation CreateUARTHub "rs485"`.
- `clock+hook`: line 4 `include @.../OwnClock.cs`; the six `CreateMachineWithClock` lines; six
  hook lines `machine SyncBeforeWrites sysbus.nvic` (one after each machine's platform, lines
  10,20,30,40,50,60); line 62 `emulation CreateUARTHub "rs485"`.
- `clock+hub`: line 4 `include @.../OwnClock.cs`, line 5 `include @.../SyncedUARTHub.cs`; six
  `CreateMachineWithClock` lines; line 57 `emulation CreateSyncedUARTHub "rs485" 200`.
- `all`: lines 4-5 both includes; six `CreateMachineWithClock` lines; six
  `machine SyncBeforeWrites sysbus.nvic` lines (11,21,31,41,51,61); line 63
  `emulation CreateSyncedUARTHub "rs485" 200`.

## Step 4 — build

`lab build src --image renode-lab/aqualine:oc02 --dockerfile docker/Dockerfile --revision 742565b9`
(log `~/lab-runs/oc02/build.log`):

```
{"build_args": {}, "command": "build", "digest": "sha256:b7edef40e56277b93c9da1d687b360cafbfc35b9df7e2c430a0b9ba551a3563f", "dirty": null, "image": "10.0.0.1:5000/renode-lab/aqualine:oc02", "log": "/srv/lab/runs/_builds/renode-lab-aqualine-oc02-20261229T040542Z.log", "ok": true, "revision": "742565b9", "seconds": 55.8}
```

## Step 5 — five rows

`~/lab-runs/oc02/five.tsv` (labels with `+` accepted by `lab batch`), `lab batch --image
renode-lab/aqualine:oc02 --rows ~/lab-runs/oc02/five.tsv --pack
~/lab-reports/20261225/O1-packs-aql20/first-l1 --id oc02-five --out ~/lab-runs/oc02/five
--cpu 1 --mem 1200Mi --row-timeout 1500 --parallel 2 --full-output`. Both pods completed rc=0
(`oc02-five-p1` wall 496.14 s, `oc02-five-p2` wall 346.29 s; rows in
`~/lab-runs/oc02/five/table.tsv`):

```
label	exit	verdict	failed	seconds	peak_mib
reference@stock	0	pass	-	139	794
reference@clock	1	fail	poll-coverage,poll-period,response-timeout,corrupt-frame-rejected,offline-detected,scada-mirror,chlorine-band,dose-response,turbidity-interlock,failsafe-dose,alarm-word,dose-clamp,dose-antiwindup,pump-overtemp,interlock-invalid	169	849
reference@clock+hook	1	fail	poll-coverage,poll-period,response-timeout,corrupt-frame-rejected,offline-detected,scada-mirror,chlorine-band,dose-response,turbidity-interlock,failsafe-dose,alarm-word,dose-clamp,dose-antiwindup,pump-overtemp,interlock-invalid	175	857
reference@clock+hub	1	fail	poll-coverage,poll-period,response-timeout,corrupt-frame-rejected,offline-detected,scada-mirror,chlorine-band,dose-response,turbidity-interlock,failsafe-dose,alarm-word,dose-clamp,dose-antiwindup,pump-overtemp,interlock-invalid	172	870
reference@all	1	fail	poll-coverage,poll-period,response-timeout,corrupt-frame-rejected,offline-detected,scada-mirror,chlorine-band,dose-response,turbidity-interlock,failsafe-dose,alarm-word,dose-clamp,dose-antiwindup,pump-overtemp,interlock-invalid	178	865
```

Every row ran the image `10.0.0.1:5000/renode-lab/aqualine@sha256:b7edef40e56277b93c9da1d687b360cafbfc35b9df7e2c430a0b9ba551a3563f`.

## Step 6 — per-row results

`reference@stock`: **pass**, failed checks none (same as aql21 `reference@p0`), control sound.
`poll-coverage u1 scheduled 59 seen 58, u2 scheduled 30 seen 135, u3 scheduled 148 seen 145,
u4 scheduled 113 seen 112, u5 scheduled 30 seen 46`; `poll-period u3 median 201 ms p95 221 ms,
u4 median 201 ms p95 225 ms`. Wall 139 s. Own `aqualine.resc` (`five/p1/output/batch/reference@stock/output/logs/aqualine.resc`):
lines 4,10,19,28,37,46 `mach create "n0"`..`"n5"`, no include line, line 55
`emulation CreateUARTHub "rs485"`.

`reference@clock`: **fail**, the same 15 failed checks as oc01 `reference@p0`
(`poll-coverage,poll-period,response-timeout,corrupt-frame-rejected,offline-detected,scada-mirror,chlorine-band,dose-response,turbidity-interlock,failsafe-dose,alarm-word,dose-clamp,dose-antiwindup,pump-overtemp,interlock-invalid`; set diff against oc01 is empty). `poll-coverage` and
`poll-period` lines and `n0.log`/`n1.log` md5 are byte-equal to oc01 (`n0.log` md5
`d31f206138e43a482922c588a7592db2`, `n1.log` md5 `924b4778d9748eec5d65ec3ab69cbaea`):
`FAIL poll-coverage u1 scheduled 58 seen 0, u2 scheduled 29 seen 36, u3 scheduled 146 seen 29, u4 scheduled 110 seen 8, u5 scheduled 29 seen 34; u3 not read after 29.38 s; u4 not read after 9.50 s`;
`FAIL poll-period u3 median 1012 ms p95 1013 ms, u4 median 1011 ms p95 1033 ms`. Wall 169 s.
Own script (`five/p2/output/batch/reference@clock/output/logs/aqualine.resc`): line 4
`include @/workspace/harness/tools/OwnClock.cs`, lines 5,11,20,29,38,47
`emulation CreateMachineWithClock "n0"`..`"n5"`, line 56 `emulation CreateUARTHub "rs485"`.

`reference@clock+hook`: **fail**, same 15 failed checks; `FAIL poll-coverage u1 scheduled 58 seen 0, u2 scheduled 29 seen 35, u3 scheduled 146 seen 29, u4 scheduled 110 seen 8, u5 scheduled 29 seen 34; u3 not read after 29.38 s; u4 not read after 9.51 s`; `FAIL poll-period u3 median 1012 ms p95 1013 ms, u4 median 1011 ms p95 1030 ms`; wall 175 s. Own script (`five/p1/.../reference@clock+hook/output/logs/aqualine.resc`): line 4
`include @/workspace/harness/tools/OwnClock.cs`, six `emulation CreateMachineWithClock`, six
`machine SyncBeforeWrites sysbus.nvic` (lines 10,20,30,40,50,60), line 62
`emulation CreateUARTHub "rs485"`; `renode.out` has no error/exception/warning, and its frame
stamps move by the hook (first frame `N1 IDLE t=3939` against `t=3902` on clock).

`reference@clock+hub`: **fail**, same 15 failed checks; `FAIL poll-coverage u1 scheduled 58 seen 0, u2 scheduled 29 seen 36, u3 scheduled 146 seen 29, u4 scheduled 110 seen 8, u5 scheduled 29 seen 34; u3 not read after 29.37 s; u4 not read after 9.51 s`; `FAIL poll-period u3 median 1012 ms p95 1014 ms, u4 median 1012 ms p95 1032 ms`; wall 172 s. Own script (`five/p2/.../reference@clock+hub/output/logs/aqualine.resc`): line 4
`include @/workspace/harness/tools/OwnClock.cs`, line 5 `include @/workspace/harness/tools/SyncedUARTHub.cs`, six `emulation CreateMachineWithClock`, line 57
`emulation CreateSyncedUARTHub "rs485" 200`; hub adds its 200 us latency to replies (first
request `t=4043`, answer `t=15218` = 11.17 ms vs 11.30 ms without hub; reply arrival shifted
by ~100-120 us).

`reference@all`: **fail**, same 15 failed checks; `FAIL poll-coverage u1 scheduled 58 seen 0, u2 scheduled 29 seen 36, u3 scheduled 146 seen 29, u4 scheduled 110 seen 8, u5 scheduled 29 seen 34; u3 not read after 29.37 s; u4 not read after 9.51 s`; `FAIL poll-period u3 median 1012 ms p95 1014 ms, u4 median 1012 ms p95 1032 ms`; wall 178 s. Own script (`five/p1/.../reference@all/output/logs/aqualine.resc`): lines 4-5 both includes, six
`emulation CreateMachineWithClock`, six `machine SyncBeforeWrites sysbus.nvic` (11,21,31,41,51,61), line 63 `emulation CreateSyncedUARTHub "rs485" 200`.

So `reference@stock` passes and `reference@clock` fails with the exact oc01 set: the image is
sound and the failure is reproduced. **No variant with own clocks passes**; the two further
pieces (`SyncBeforeWrites sysbus.nvic`, `SyncedUARTHub`) each take effect on the run but neither
changes the 15 failed checks.

## Step 7 — best variant re-diagnosis (no passing variant)

All four own-clock variants tie on verdict and failed set; `reference@all` (both pieces) is
taken as the best, and the others show the same first-2-s pattern. On `reference@all`
(`five/p1/output/batch/reference@all/output/logs/`):

```
N5 FRAME t=139218 len=8 st=OK gap=17153 hex=02050000ff008c09
N5 FRAME t=1000068 len=23 st=OK gap=860839 hex=0510000000070e00000003000005dc000000000000925d
N5 FRAME t=1038547 len=8 st=OK gap=38444 hex=0304000000013028
```

The same 860.8 ms gap after the boot exchanges (`N1 IDLE t=139218`, then next frame at
1000068) with the nodes running normally in it (`N1 STATE t=201015`, `t=401015`, `t=601015`,
`t=801015`, `t=1000107`) and `n0.log` showing no TIMEOUT/EXC between
`PLC t=143516 unit=5 ONLINE` and `PLC t=9280509 unit=4 TIMEOUT`. The exchanges that do go out
(the 1 s HMI branch) complete normally. So the failing step is still the same: the poll
request is never sent, because `main.c:48` (`due <= now`) and `sched.c:341`
(`due_us >= slot_due()`) compare a clock value with a later read from `sched.c:245`/`:257`
on a machine-local clock that advances between the two reads. `SyncBeforeWrites sysbus.nvic`
fixes only the SysTick write/read offset (it moves stamps from e.g. `t=3902` to `t=3939` and
the unit 4 timeout from 9277509 to 9280509) and `SyncedUARTHub` fixes only the medium's
delivery time/latency; neither coarsens or freezes the clock reads in the PLC's scheduling
test. The further piece needed for the reference to pass is therefore not in the two spike
files: it is a firmware fix of that comparison (or a clock whose reads inside the turn are
equal), e.g. computing `now`/`due` once in a consistent way so an overdue slot returns a due
time `<= now` and `sched_run` accepts `due_us >= slot_due()`.

## Open / not done

- No variant passed, so the step-7 extra flights at `AQL_PHASE_MS=211` and `AQL_SEED=288545019`
  were not flown (not required by step 7 when no variant passes). Nothing is still running
  (batch pids finished; no pid).
- The image contains one extra trusted tool file (`SyncedUARTHub.cs`), so `trusted-inputs`
  counts 104866 files on oc02 against 104865 on aql21/oc01; the check still passes.
