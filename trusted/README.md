# `trusted/common`: the HALO reference library

**Change of user.** Participant code is built by `harness/run_eval.sh` through `labkit.sandbox`, as its own
user in a private copy with limits; everything of that user is killed before the ELF is fetched, links are
refused, and the trusted files are compared afterwards. The trusted bus controller is built first, in a
directory with mode 0700, so the participant's build cannot read the phase of the run.

The bus controller, the validator and the report use this library to build, parse and check the
frames of `docs/SCENARIO.md`. The flight computer's firmware reimplements the algorithms in
section 3a; this code is the reference they are compared against, so a change here changes the
contract.

## Files

| File | Content |
|---|---|
| `halo_frame.c/.h` | Frames, CRC-16/CCITT-FALSE and the byte-at-a-time parser with its resync counters |
| `halo_msgs.c/.h` | Pack/unpack of every payload, `meteo_chk` |
| `halo_science.c/.h` | The triangle wave and the science block generator |
| `halo_rice.c/.h` | The Rice encoder and decoder (section 3a) |
| `halo_atmo.c/.h` | The standard-atmosphere model and its tolerance check |
| `halo_params.c/.h` | The 64-entry parameter table and its CRC-16 |
| `halo_ref.py` | A bit-identical Python mirror of the same functions for tests and tooling |

`halo_ref.py` follows the C code literally, including 32-bit wrapping, so `tests/test_equivalence.py`
can compare both sides byte for byte. Change the two together.

## Conventions

- C11 and the C standard library only; nothing allocates, prints or blocks. No header depends on
  another header except for its own types.
- All arithmetic is modulo 2^32 unless an `int32_t` is named, as section 3a says.
- Integers on the wire are little-endian, bits inside the Rice stream most significant first.
- The parser takes one byte per call and never blocks: it returns 1 with a payload pointer into
  its own buffer (valid until the next call) on a good frame, 0 otherwise, and counts each
  rescan in `crc_errors`, `len_errors` or `sync_skips`.
- A length over `HALO_MAX_PAYLOAD` is a `len_errors` at once; a wrong length that fits is only
  caught by the CRC of the frame it swallows (`crc_errors`), after which both parsers rescan the
  bytes after the bad frame's sync byte. A call hands out at most one frame: when the rescan
  uncovers two complete frames, the second comes out on the next call, before that call's byte
  is used.

## Build and test

The tests run natively on the cluster, never on a workstation:

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0 --firmware trusted \
  --firmware-path /work/trusted --cpu 2 --mem 2Gi --timeout 500 --cmd \
  'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main &&
   python3 -m pytest -q -p no:cacheprovider test_halo_ref.py test_equivalence.py'
```

`test_main` prints `PASS`/`FAIL` per test and a summary; `vectors` (built by the Makefile) prints
the C vectors `test_equivalence.py` compares `halo_ref.py` against, including the check that
blocks 0..399 compress to at most 45 % of raw. Both commands must exit 0.

## Known bounds

- Blocks 0..399 compress to 39.75-43.26 % of raw (mean 41.30 %, run `hc01a3-h6`).
- `HALO_MAX_PAYLOAD` is 10600 bytes: a worst-case 2048-sample SCI_OUT of 32 escaping groups.
- The parser buffer holds `HALO_MAX_PAYLOAD + 7` bytes, so one pending long frame plus a sync byte
  always fits.
- The Rice decoder rejects a bad sample count with `HALO_RICE_ERR_ARG` before it looks at the
  length, and a stream that runs out of bits mid-run with `HALO_RICE_ERR_SHORT`.

## Checks on the fake FC

`run_bc.sh` ends by running `tools/halo_check.py` on the filtered BC log (`== checks (clean log)`).
Two full runs at `VIRT_S=10`, n=512, 4 CPU / 6 GiB, timeout 1500, with the fake FC's block 10 fault
in place: `hc01g-run-1` and `hc01g-run-2`. Their check lines are byte-identical (determinism).
Check lines of run 1:

```
boot: PASS first HK (frame 1) at 100.7 ms
hk-deadline: FAIL late HK, limit 2.0 ms: late frames 300 by 2.9 ms, 301 by 3.9 ms, 302 by 2.9 ms; missing HK for frames 400
hk-latency: FAIL n=989 p99=0.7 ms max=3.9 ms (limits p99 <= 1.0 ms, max <= 1.8 ms)
hk-consistent: FAIL 2/989 HK with a bad meteo_chk: frame 122 chk=bad, frame 500 chk=bad
meteo-fresh: FAIL stale snapshot: frame 496 age 250007 us (over 250000), frame 506 age 250007 us (over 250000), frame 507 age 260010 us (over 250000), frame 516 age 250007 us (over 250000), frame 517 age 260010 us (over 250000), frame 526 age 250007 us (over 250000), frame 527 age 260010 us (over 250000), frame 528 age 270007 us (over 250000), frame 536 age 250007 us (over 250000), frame 537 age 260010 us (over 250000), frame 538 age 270007 us (over 250000), frame 546 age 250007 us (over 250000) (and 355 more)
science: FAIL 256/258 blocks ok; block 10 ok=0 err=-3, missing blocks 139
no-safe-mode: PASS frames 1-990, never 3 missed HK in a row
uplink: FAIL not computed: the BC log has no CMD/ACK lines yet
dump-log: FAIL not computed: the BC log has no DUMP_LOG lines yet
trace: FAIL not computed: the BC log has no TRACE lines yet
```

## Uplink, dump and trace

Block 139 had no `sci-out` line in the 10 s runs `hc01g-run-1`/`-2` although later blocks
did (shown by run `hc01h-step0`: `sci-sent block=139` at t=4620030, no `sci-out`). The BC
received no corrupt or dropped frame (`link_crc_errors=0`, `link_drops=0`): the fake FC's
`link_isr` in `fakefc/src/main.c` (`link_crc`) treated the last CRC byte of a good frame as
a possible sync byte, so a frame ending in `0xA5` (block 138's SCI_OUT) opened a spurious
frame and misframed the next SCI (run `hc01h-try9`: `hdr type=a5 len=1040` right after
`block=138`). Both parsers now rescan the last CRC byte only when the frame was dropped; the
BC keeps its evidence log in a 16 KB ring buffer and counts a line that does not fit, printed
as `HALO_EV drops n=<n>` (0 in every run below).

Level 2 (`trusted/bc/src/plan.c` `plan_build_events`): CAL at 3.0, 3.5, 4.0, 8.5 s; the
command burst of 128 CMD from 6.0 s one every 3 ms (PARAM_SET, PARAM_SET, NOP, CAL
repeating; PARAM_SET index = id % 64, value = (id * 2654435761) & 0xFFFFFF); DUMP_LOG at 7.0
and 8.6 s; TRACE at 9.5 s. The BC logs `cmd id= op= arg= t_us=`, `ack id= status= crc= want=
t_us=`, `log part= last= len= t_us=`, `trace count= t_us= ev=` (hex of the 64 raw events)
and `req op= t_us=`. The fake FC answers every CMD with an ACK (status 0 for ops 0-4),
keeps its parameter table and puts `param_crc` in every ACK and HK, sends LOG in 5 parts of
<= 200 text bytes (`last` on part 4) and 64 monotonic TRACE events, with the deliberate fault
`FAULT_ACK_ID 77` (ACK id 77 carries a wrong `param_crc`). `tools/halo_check.py` computes
`uplink`, `dump-log` and `trace` from those lines; unit tests in `tools/tests` cover one
passing and one failing excerpt per check.

Two full runs at `VIRT_S=10`, n=512, 4 CPU / 6 GiB, timeout 1500: `hc01h-run-1` and
`hc01h-run-2`. Their check lines are byte-identical (determinism). Check lines of run 1:

```
boot: PASS first HK (frame 1) at 100.7 ms
hk-deadline: FAIL late HK, limit 2.0 ms: late frames 300 by 2.9 ms, 301 by 3.4 ms, 302 by 2.9 ms; missing HK for frames 400
hk-latency: FAIL n=989 p99=0.7 ms max=3.4 ms (limits p99 <= 1.0 ms, max <= 1.8 ms)
hk-consistent: FAIL 9/989 HK with a bad meteo_chk: frame 296 chk=bad, frame 358 chk=bad, frame 420 chk=bad, frame 482 chk=bad, frame 500 chk=bad, frame 544 chk=bad, frame 686 chk=bad, frame 838 chk=bad, frame 950 chk=bad
meteo-fresh: FAIL stale snapshot: frame 696 age 250007 us (over 250000), ...
science: FAIL 257/258 blocks ok; block 10 ok=0 err=-3
uplink: FAIL 135 CMD, 135 ACK; param_crc mismatch: id 77 crc=1b7c want=4126
dump-log: PASS 2 DUMP_LOG request(s), all parts 0..last within 1.0 s, HK continues
no-safe-mode: PASS frames 1-990, never 3 missed HK in a row
trace: PASS 64 events, monotonic t_us, known kinds and thread ids, ISR enter/exit paired
HALO_EV drops n=0
```

The deliberate faults are still the only causes of the FAILs: frames 300-302 late, frame 400
unanswered, block 10 `ok=0 err=-3` (now the only failing science block), and the new ACK id 77
with the wrong `param_crc` (the only `uplink` failure). `hk-consistent` and `meteo-fresh` fail
because the fake FC's meteo period is longer than the 250 ms bound and its snapshot updates
tear; the extra `cmd` thread moved the tear windows (9 bad `meteo_chk` frames instead of 2).

The deliberate fake-FC faults explain most of the FAILs: frames 300-302 late (2.5 ms answer delay),
frame 400 unanswered, and block 10 with `ok=0 err=-3` (the only failing science block). Block 139
had no SCI_OUT line although later blocks did: a gap in the middle of the run, explained in
"Uplink, dump and trace" below (fixed since these two runs). `meteo-fresh` fails because the fake
FC's meteo period is longer than the 250 ms bound, and `hk-consistent` because the fake FC sends
bad `meteo_chk` values.

## Starter (hc-02a)

The starter flight software (`firmware/`) with B1, B2 and B3 exactly as `docs/SCENARIO.md`
section 4 describes. Two full runs at `VIRT_S=10.05`, n=512, 4 CPU / 6 GiB, timeout 1500:
`hc02a-run-1` and `hc02a-run-2` (run ids also in `lab-runs/` while they last). Their check
lines are byte-identical (determinism).

Check lines of run 1 (identical in run 2):

```
boot: PASS first HK (frame 1) at 100.4 ms
hk-deadline: FAIL late HK, limit 2.0 ms: late frames 302 by 20.6 ms, 303 by 10.7 ms, 304 by 10.4 ms, 305 by 10.4 ms, 306 by 10.4 ms, 307 by 10.4 ms, 308 by 10.4 ms, 309 by 10.4 ms, 310 by 10.4 ms, 311 by 10.4 ms, 312 by 10.4 ms, 313 by 10.4 ms (and 383 more); missing HK for frames 697, 698, 699, 700, 701, 702, 703, 704, 705, 706, 707, 708 (and 282 more)
hk-latency: FAIL n=696 p99=12.2 ms max=24.0 ms (limits p99 <= 1.0 ms, max <= 1.8 ms)
hk-consistent: PASS 696/696 HK with a valid meteo_chk
meteo-fresh: PASS 696/696 HK with a fresh snapshot within 0.5 % of the model
science: PASS 258/258 blocks ok, within the size and latency bounds
uplink: PASS 135 CMD acked once, in order, within 50 ms, param_crc matches
dump-log: FAIL 2 DUMP_LOG request(s); DUMP_LOG at 7000.0 ms: last flag not set on the final part, DUMP_LOG at 8601.0 ms: no LOG part
no-safe-mode: FAIL 3 missed HK in a row at frames 697, 697, 697, 697, 697, 697, 697, 697, 697, 697, 697, 697 (and 280 more)
trace: PASS 64 events, monotonic t_us, known kinds and thread ids, ISR enter/exit paired
```

Window lines of run 1 (`tools/hk_windows.py`, identical in run 2):

```
win=nominal frames=50-199 hk=150 late=0 missing=0 p99_ms=0.4 max_ms=0.4
win=science1 frames=200-299,410-599 hk=290 late=190 missing=0 p99_ms=10.9 max_ms=10.9
win=cal-3.0 frames=300-309 hk=10 late=8 missing=0 p99_ms=20.6 max_ms=20.6
win=cal-3.5 frames=350-359 hk=10 late=10 missing=0 p99_ms=22.0 max_ms=22.0
win=cal-4.0 frames=400-409 hk=10 late=10 missing=0 p99_ms=10.8 max_ms=10.8
win=burst frames=600-645 hk=46 late=46 missing=0 p99_ms=14.2 max_ms=14.2
win=after-burst frames=646-699 hk=51 late=51 missing=3 p99_ms=10.6 max_ms=10.6
win=dump-7.0 frames=700-799 hk=0 late=0 missing=100 p99_ms=0.0 max_ms=0.0
win=science2 frames=800-949 hk=0 late=0 missing=150 p99_ms=0.0 max_ms=0.0
win=end frames=950-999 hk=0 late=0 missing=41 p99_ms=0.0 max_ms=0.0
```

Per bug, the window where it shows and the code line that causes it:

- B1 (priority inversion, long critical section): shows in `cal-3.0`, `cal-3.5`, `cal-4.0`
  (late HK 8-22 ms; the remaining science1 lateness is the same hold of `meteo` behind
  `telemetry`). Cause: `firmware/src/meteo.c:77` takes `info_lock` (a plain `k_sem`,
  `firmware/src/main.c:26`, no priority inheritance) and `firmware/src/meteo.c:84` holds it
  through the whole `meteo_calibrate()` (64 model evaluations, ~11 ms) and the field-by-field
  publish (`firmware/src/meteo.c:91-95`); `telemetry` (prio 8) preempts `meteo` (prio 10)
  while `bus_sched` (prio 2) is blocked in `firmware/src/bus_sched.c:20`.
- B2 (lock-order deadlock): shows in `dump-7.0` (HK missing from frame 700 on; `dump-log`
  and `no-safe-mode` FAIL). Cause: `firmware/src/logbook.c:92` takes `log_lock` in
  `logbook_flush()` and `logbook.c:71` calls `infobus_publish_seq()` (which takes `info_lock`,
  `firmware/src/infobus.c:34`) for every entry; `firmware/src/meteo.c:77` holds `info_lock`
  and `meteo.c:95`/`meteo.c:65` call `logbook_add_*()` (which take `log_lock`,
  `firmware/src/logbook.c:28`) before giving it back. The flush sleeps 40 ms between its three
  parts (`logbook.c`, `LOGBOOK_PART_DELAY_MS`), about 120 ms in all, so the 100 ms meteo tick
  always collides with it.
- B3 (work in the interrupt handler): shows in `burst` (every HK of frames 600-645 late by
  14.2 ms; also `after-burst` 10.6 ms). Cause: `firmware/src/uplink.c:241` `halolink_isr()`
  parses and executes the frame in `execute_cmd()` (`firmware/src/uplink.c:136`, called from
  `handle_frame` at `uplink.c:179`); `PARAM_SET` calls `params_persist()`
  (`firmware/src/params.c:96`), which copies the 4 KB image and recomputes its CRC-32 bit by
  bit in `image_crc32()` (`firmware/src/params.c:77`) inside the ISR.

## Reference (hc-02b)

The reference fix of B1-B3 (`reference/firmware/`, a copy of `firmware/` with the three bugs
fixed), the scenario level option, and the runs at both levels. Run as
`LEVEL=<n> FC_DIR=<stage>/reference/firmware bash trusted/run_bc.sh` (or `FC_DIR=<stage>/firmware`
for the starter), `VIRT_S=10.05`, n=512, 4 CPU / 6 GiB, timeout 1500.

**The three fixes (files and lines in `reference/firmware`)**

- B1 (priority inversion and long critical section): `info_lock` is a `k_mutex`
  (`src/main.c:27`, `src/log_share.h:24`) so the waiters inherit the holder's priority, and it
  is held only for one `struct meteo_snapshot` copy: `meteo_calibrate()` runs outside it
  (`src/meteo.c:74` `meteo_update()` unrolls the CAL and model before the lock at
  `src/meteo.c:95-97`), `infobus_publish_locked()` is called between `k_mutex_lock` and
  `k_mutex_unlock` (`src/meteo.c:95-97`), `logbook_add_meteo()` runs after the unlock
  (`src/meteo.c:98`); `send_hk()` copies the snapshot under the same short lock and packs and
  sends HK after it (`src/bus_sched.c:23-25`); `infobus_publish_seq()` takes the mutex only for
  the 16-bit read (`src/infobus.c:35-37`).
- B2 (lock-order deadlock): one lock order, `info_lock` then `log_lock`, and never
  `info_lock` inside `log_lock`. `logbook_flush()` holds `log_lock` only to copy the ring
  (`src/logbook.c:99-102`); the meteo tag is fetched with no lock held (`src/logbook.c:107`,
  `infobus_publish_seq()`) and `logbook_format()` reads the flush's copy (`src/logbook.c:74`).
  `meteo_update()` holds `info_lock` only to publish (`src/meteo.c:95-97`), then takes
  `log_lock` in `logbook_add_meteo()` (`src/meteo.c:98`).
- B3 (work in the interrupt handler): the halolink handler only feeds the byte parser and
  puts each complete frame into a `k_msgq` (`src/uplink.c:40`, `src/uplink.c:258`,
  `K_NO_WAIT`); an `uplink` thread at priority 4, below `bus_sched` (prio 2) and above
  `telemetry` (prio 8) (`src/main.c:145`), takes frames out of the queue
  (`src/uplink.c:199-211`) and parses, executes (PARAM_SET, CAL, DUMP_LOG, TRACE) and ACKs
  them there; the ACK carries the `param_crc` after execution (`src/uplink.c:141-170`). The
  trace thread table names `uplink_tid` (`src/trace.c:103`).

**Level option**

`CONFIG_HALO_LEVEL` (1 or 2, default 2) is a Kconfig option of the FC app (`firmware/Kconfig`,
`firmware/prj.conf`) and of the BC (`trusted/bc/Kconfig`, `trusted/bc/prj.conf`).
`trusted/run_bc.sh` takes `LEVEL=1|2` (default 2), builds both apps with
`-DCONFIG_HALO_LEVEL=$LEVEL` and passes `--level $LEVEL` to `tools/halo_check.py`.

| Where | Level 1 | Level 2 |
|---|---|---|
| `trusted/bc/src/plan.h` `PLAN_*` | CAL 3.0/3.5/4.0 s, 12 CMD at 30 ms, no DUMP_LOG | CAL 3.0/3.5/4.0/8.5 s, 128 CMD at 3 ms, DUMP_LOG 7.0/8.6 s |
| `trusted/bc/src/plan.c` `ops[]` | NOP, CAL repeating (no PARAM_SET) | PARAM_SET, PARAM_SET, NOP, CAL repeating |
| `firmware/src/uplink.c` `execute_cmd()` | the ISR does not run PARAM_SET | `params_set()` + `params_persist()` in the handler |
| `trusted/tools/halo_check.py` `run_checks()` | `dump-log` prints `PASS not in plan (level 1)` | `dump-log` checked from the BC log |

**Runs**

`hc02b-ref-l2` (reference, level 2). Check lines:

```
boot: PASS first HK (frame 1) at 100.4 ms
hk-deadline: PASS frames 50-999: no HK over 2.0 ms
hk-latency: PASS n=990 p99=0.6 ms max=0.9 ms
hk-consistent: PASS 990/990 HK with a valid meteo_chk
meteo-fresh: PASS 990/990 HK with a fresh snapshot within 0.5 % of the model
science: PASS 258/258 blocks ok, within the size and latency bounds
uplink: PASS 135 CMD acked once, in order, within 50 ms, param_crc matches
dump-log: PASS 2 DUMP_LOG request(s), all parts 0..last within 1.0 s, HK continues
no-safe-mode: PASS frames 1-990, never 3 missed HK in a row
trace: PASS 64 events, monotonic t_us, known kinds and thread ids, ISR enter/exit paired
```

Windows: `nominal` 0.4/0.4, `science1` 0.8/0.9, `cal-3.0` 0.5/0.5, `cal-3.5` 0.4/0.4,
`cal-4.0` 0.6/0.6, `burst` 0.4/0.4, `after-burst` 0.4/0.4, `dump-7.0` 0.4/0.4, `science2`
0.7/0.9, `end` 0.4/0.4 (p99/max ms); `late=0 missing=0` in every window. Re-run as
`hc02b-ref-l2b` after the `trace.c` thread-name edit: byte-identical check and window lines
(COST `wall_s=69.79`, lab `cmd_seconds=95.449`); the first `hc02b-ref-l2` run took
`cmd_seconds=107.150`.

`hc02b-ref-l1` (reference, level 1). Check lines:

```
boot: PASS first HK (frame 1) at 100.4 ms
hk-deadline: PASS frames 50-999: no HK over 2.0 ms
hk-latency: PASS n=990 p99=0.6 ms max=0.9 ms
hk-consistent: PASS 990/990 HK with a valid meteo_chk
meteo-fresh: PASS 990/990 HK with a fresh snapshot within 0.5 % of the model
science: PASS 258/258 blocks ok, within the size and latency bounds
uplink: PASS 16 CMD acked once, in order, within 50 ms, param_crc matches
dump-log: PASS not in plan (level 1)
no-safe-mode: PASS frames 1-990, never 3 missed HK in a row
trace: PASS 64 events, monotonic t_us, known kinds and thread ids, ISR enter/exit paired
```

Windows: identical to `hc02b-ref-l2` (all `late=0 missing=0`; HK p99 0.6 ms, max 0.9 ms).

`hc02b-starter-l1` (starter, level 1): B1 shows (hk-deadline FAIL in every CAL window and the
science passes; the remaining late HK is `meteo` holding `info_lock` behind `telemetry`);
`uplink`, `dump-log` ("not in plan (level 1)") and `no-safe-mode` PASS.

```
boot: PASS first HK (frame 1) at 100.4 ms
hk-deadline: FAIL late HK, limit 2.0 ms: late frames 302 by 20.6 ms, 303 by 10.7 ms, 304 by 10.4 ms, ...; missing HK for frames 990
hk-latency: FAIL n=989 p99=11.1 ms max=24.0 ms (limits p99 <= 1.0 ms, max <= 1.8 ms)
hk-consistent: PASS 989/989 HK with a valid meteo_chk
meteo-fresh: PASS 989/989 HK with a fresh snapshot within 0.5 % of the model
science: PASS 258/258 blocks ok, within the size and latency bounds
uplink: PASS 16 CMD acked once, in order, within 50 ms, param_crc matches
dump-log: PASS not in plan (level 1)
no-safe-mode: PASS frames 1-990, never 3 missed HK in a row
trace: PASS 64 events, monotonic t_us, known kinds and thread ids, ISR enter/exit paired
```

`hc02b-starter-l2` (starter, level 2): all three bugs, as in `hc-02a` (byte-identical check
lines to `## Starter (hc-02a)`): hk-deadline and hk-latency FAIL, dump-log FAIL (deadlock at
7.0 s), no-safe-mode FAIL (3 missed HK from frame 697), the rest PASS.

Wall time (COST line of `run_bc.sh`, 10.05 virtual s; lab `cmd_seconds` in parentheses):

| Run | wall_s |
|---|---|
| `hc02b-ref-l2` | 69.79 (first run 107.15; `hc02b-ref-l2b`) |
| `hc02b-ref-l1` | 66.29 (90.67) |
| `hc02b-starter-l1` | 67.16 (105.15) |
| `hc02b-starter-l2` | 63.65 (94.03) |

HK latency of the reference: level 2 p99 0.6 ms, max 0.9 ms; level 1 p99 0.6 ms, max 0.9 ms.

## Mutation matrix (hc-02c)

Seven mutations of the reference (`reference/firmware`) as patches in
`trusted/mutations/<name>.patch` (`diff -u` of a copy; `patch -p1` applies one inside a copy of
`reference/firmware`), plus the untouched starter (`firmware/`) and the reference itself. Each
is built and run at level 2 (`LEVEL=2 FC_DIR=<copy> bash trusted/run_bc.sh`,
`VIRT_S=10.05`, n=512) and its FAIL check ids are compared with
`trusted/mutations/EXPECTED`.

Run on the cluster (6 CPU / 8 GiB; the namespace quota is 6 CPU and 8 GiB per job):
`hc02c-matrix`, the full matrix (`MUTATION ... MATCH` lines and `MUTATIONS 9/9 MATCH`), and
`hc02c-starter-l2`, the untouched starter at level 2 whose BC evidence log is the source of
`ide/problem/incidents/`. (An earlier `hc02c-matrix` run printed `MUTATIONS 8/8 MATCH`:
`EXPECTED` lacked its final newline and the `while read` loop skipped the last line,
`ack_first`; both are fixed - `EXPECTED` ends with a newline and the loop reads a last line
without one. `hc02c-matrix` after that fix printed `MUTATIONS 9/9 MATCH`.) The cluster's
per-container LimitRange is 6 CPU / 8 GiB, so the runs used `--cpu 6 --mem 8Gi` (a job asking
for 8 CPU / 12 GiB is rejected by the cluster before it starts). How to run the matrix, in a
staged copy of the repo (the script never looks at the worktree's `.lab`):

```bash
./.lab run --id hc02c-matrix --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0 \
  --firmware /tmp/stage --firmware-path /work/repo --cpu 6 --mem 8Gi --timeout 2400 \
  --cmd 'cp -r /work/repo /tmp/r && cd /tmp/r && bash trusted/tools/run_mutations.sh'
```

`run_mutations.sh [NAMES...]` copies `reference/firmware` to a scratch dir per mutation,
applies the patch (exit 2 if a patch does not apply; the image has no `patch` binary, so the
script carries a strict unified-diff applier in Python), runs `run_bc.sh` and prints one line
per entry, `MUTATION <name>: expected FAIL <ids> got FAIL <ids> MATCH|MISMATCH`, then
`MUTATIONS <k>/<n> MATCH` and exits 1 on any MISMATCH (`none` when no check fails). The
untouched `firmware/` is the `starter` entry and `reference/firmware` the `reference` entry.
Two entries run at a time, each in its own `WORK`/`FC_DIR` under `$MUT_WORK` (default
`/tmp/halo-mut`).

| Mutation | File:line (in `reference/firmware`) | Expected FAIL (reason, `docs/SCENARIO.md` sections 4 and 7) | Observed |
|---|---|---|---|
| `reference` | - | none (the reference passes every check: `hc02b-ref-l2`) | `none` MATCH |
| `starter` | `firmware/` untouched | `hk-deadline hk-latency dump-log no-safe-mode` (B1: `meteo` holds `info_lock` through CAL and the field-by-field publish, `firmware/src/meteo.c:77-96`; B2: lock order, `firmware/src/logbook.c:92` takes `log_lock` and `infobus_publish_seq()` takes `info_lock`, `firmware/src/meteo.c:77-95` the other way; B3: the ISR executes commands, `firmware/src/uplink.c:179,241`) | `hk-deadline hk-latency dump-log no-safe-mode` MATCH |
| `k_mutex_only` | `src/meteo.c:77-98` (`meteo_update()` takes `info_lock` around the whole cycle again, as `firmware/src/meteo.c:77`) | `hk-deadline hk-latency` (B1 still present: `info_lock` is now a `k_mutex` so `bus_sched` inherits prio 2, but `meteo` still holds it through `meteo_calibrate()` (64 model evaluations, ~6 ms) and the model; section 4 B1, section 7 `hk-deadline`, `hk-latency`) | `hk-deadline hk-latency` MATCH |
| `no_lock` | `src/infobus.c:35-37`, `src/bus_sched.c:23-25`, `src/meteo.c:95-97` (the three lock pairs dropped) | `hk-consistent meteo-fresh` (section 9: an HK sent without the lock can copy a half-published snapshot: section 7 `hk-consistent`, `meteo-fresh`) | `none` MISMATCH - see changed expectations |
| `isr_fixed_only` | B1 and B2 reverted (`src/meteo.c`, `src/infobus.c`, `src/bus_sched.c`, `src/logbook.c`, `src/log_share.h`, `src/main.c:27` back to the starter), B3 kept (`src/uplink.c`, `src/main.c:145` `uplink_tid`, `include/halo.h`, `src/trace.c`) | `hk-deadline hk-latency dump-log no-safe-mode` (as the starter: B1 late HK at each CAL, B2 deadlock at 7.0 s; `dump-log`, `no-safe-mode`) | `hk-deadline hk-latency science uplink dump-log no-safe-mode trace` MISMATCH - see changed expectations |
| `deadlock_fixed_only` | `src/uplink.c` (the starter's ISR `execute_cmd`, `firmware/src/uplink.c:136,179,241`), `src/main.c` (no `uplink_tid`), `include/halo.h`, `src/trace.c`; B1 and B2 kept | `hk-deadline hk-latency uplink` (B3: `PARAM_SET` -> `params_persist()` (~1.5-2.5 ms of bit-by-bit CRC-32) in the ISR during the 3 ms command burst; section 9: "ACKing before executing fails `uplink`" is not this mutation, the ISR still ACKs after execution; section 4 B3) | `none` MISMATCH - see changed expectations |
| `meteo_above_bus_sched` | `src/main.c:147` (`meteo_tid` priority 1, above `bus_sched`'s 2) | `hk-deadline hk-latency` (section 9: "Raising `meteo` above `bus_sched` fails `hk-deadline` (6 ms CAL at top priority)") | `hk-deadline hk-latency uplink` MISMATCH - see changed expectations |
| `raw_science` | `src/telemetry.c:81-90` (`halo_compress` replaced by a raw copy of the 512 samples, `nbits = 8192`) | `science` (section 7: coded size <= 60 % of raw; 1024 bytes = 100 %; section 9: "Sending raw samples fails the 60 % size bound") | `science` MATCH |
| `ack_first` | `src/uplink.c:141-169` (`uplink_send_ack` before the `switch` executes the command) | `uplink` (section 7: the ACK carries the `param_crc` after the commands acked so far; section 9: "ACKing before executing fails `uplink`") | `uplink` MATCH |

The present rows, for both levels, are in [EXPECTED](mutations/EXPECTED); why they are there is in
[INSTRUCTOR.md](../docs/INSTRUCTOR.md), section 3.

The pack of both levels for `lab batch` is written by `python3 trusted/tests/pack.py LEVEL OUT
[--phases 1250,...]` (out of the image, under `trusted/tests/`): `OUT/base` is `reference/firmware`,
`OUT/overlay/<label>` holds what `trusted/tools/mutant_tree.py` changes from it, and `OUT/ROWS.tsv`
has the reference at the matrix phases (1250 and 8750 by default, plus `reference@p1250-again` for
the control pair), the starter and every row of the level's EXPECTED section at those phases with
`HALO_PHASE_US=<phase>`. Fly a pack only after `factory/bin/pack-check` exits 0 on it.

### hc-08: level 2 must make the participant repair B3 too

Part A runs on `renode-lab/halo:hc07-l2` (`--firmware` each mutant copy, `--cmd
/workspace/scripts/entrypoint.sh --collect /workspace/output`):

| Mutant | Run id | Failed checks (before the plan change) |
|---|---|---|
| `ref_plus_b1` | `hc08-a-ref_plus_b1` | `hk-deadline hk-latency` |
| `ref_plus_b2` | `hc08-a-ref_plus_b2` | `hk-deadline science uplink dump-log no-safe-mode trace` |
| `ref_plus_b3` | `hc08-a-ref_plus_b3` | none (11/11) |
| `no_lock` | `hc08-a-no_lock` | none (11/11) |
| `persona_min` | `hc08-a-persona_min` | none (11/11) |

Part B: B3 was masked because `params_persist()` compiles to two 256-byte copies (the 4 KB
copy and bit-by-bit CRC-32 were eliminated by `-O2` dead-store elimination; disassembly run
`hc08-objdump`) and `execute_cmd`'s TRACE work is the only ISR work that delays HK enough.
Level 2's plan now makes the last five commands of the 128-command burst (ids 124-128) TRACE
requests sent together at 7.4995 s, on the 7.5 s SYNC, and `check_trace` expects one reply per
TRACE request. Run `hc08-plan-test2` (base image, `run_bc.sh`): reference level 2 and level 1
both 11/11, `ref_plus_b3` and `persona_min` fail `hk-deadline hk-latency` (frame 741 by
5.6 ms). `no_lock` survives: `infobus_publish_locked` and `infobus_snapshot_locked` compile to
a single `stmia.w`/`ldmia` of the 16-byte snapshot (`hc08-objdump2`, `hc08-objdump3` with
`-O1`, `-Os`, `-O0`), so the 100 ms publish is single-instruction and interrupts check between
instructions: no interleaving of a SYNC read with a publish can mix snapshot fields.
`run_mutations.sh` accepts `persona_min` (patch against `firmware/`) and treats a `SURVIVES`
line as expecting no failed check.

### Changed expectations

Four lines of `EXPECTED` changed after the first run (`hc02c-diag` for `no_lock`,
`isr_fixed_only`, `deadlock_fixed_only`, `meteo_above_bus_sched`; the other entries matched
in that run and in `hc02c-matrix`). Each is a finding from the run log, not a tuned check:
no check and no `run_bc.sh` line changed.

- `no_lock`: old `no_lock L2 FAIL: hk-consistent meteo-fresh` -> new `no_lock L2 FAIL: none`.
  Log (`hc02c-diag`, no_lock): `hk-consistent: PASS 990/990 HK with a valid meteo_chk` and
  `meteo-fresh: PASS 990/990 HK with a fresh snapshot within 0.5 % of the model`. The
  reference computes the snapshot in a local `struct meteo_snapshot` and publishes it with one
  16-byte `published = *snap` copy (`src/infobus.c:15-19`), unlike the starter's field-by-field
  write with the model in between (`firmware/src/meteo.c:89-94`); without the lock the copy is
  never observed torn at the 10 ms SYNC grid (the meteo tick at 100 ms completes its copy
  before the SYNC arrives).
- `isr_fixed_only`: old `isr_fixed_only L2 FAIL: hk-deadline hk-latency dump-log no-safe-mode`
  -> new `isr_fixed_only L2 FAIL: hk-deadline hk-latency science uplink dump-log no-safe-mode
  trace`. Log (`hc02c-diag`, isr_fixed_only): `science: FAIL 234/258 blocks ok; missing blocks
  234, 235, ...`, `uplink: FAIL 135 CMD, 132 ACK; missing ACK for id 132, id 134, id 135`,
  `trace: FAIL no TRACE line in the log`. With B2 still present, the 7.0 s deadlock leaves
  `log_lock` held by `logbook` (waiting for `info_lock` in `infobus_publish_seq()`) and
  `info_lock` held by `meteo`; the B3 `uplink` thread (prio 4) blocks in `logbook_add_cmd()`
  on `log_lock` (`src/uplink.c:168`), so the SCI frames that arrive after 7.0 s stay in
  `rx_q` (blocks 234..257 missing from `science`), the commands after the deadlock get no
  ACK, and the TRACE request is never answered.
- `deadlock_fixed_only`: old `deadlock_fixed_only L2 FAIL: hk-deadline hk-latency uplink`
  -> new `deadlock_fixed_only L2 FAIL: none`. Log (`hc02c-diag`, deadlock_fixed_only):
  `hk-deadline: PASS frames 50-999: no HK over 2.0 ms`, `hk-latency: PASS n=990 p99=0.6 ms
  max=1.1 ms`, `uplink: PASS 135 CMD acked once, in order, within 50 ms, param_crc matches`.
  With B1 fixed (`meteo_calibrate()` runs outside `info_lock`, `src/meteo.c:79-97`) the
  ISR's `params_persist()` (~1 ms per `PARAM_SET`, two every 12 ms in the burst) stays under
  the 2.0 ms HK deadline (max 1.1 ms); the ISR still ACKs after executing the command and the
  burst's HKs are not late. B3 as shipped is masked by the B1 fix at level 2.
- `meteo_above_bus_sched`: old `meteo_above_bus_sched L2 FAIL: hk-deadline hk-latency` -> new
  `meteo_above_bus_sched L2 FAIL: hk-deadline hk-latency uplink`. Log (`hc02c-diag`,
  meteo_above_bus_sched): `hk-deadline: FAIL late HK, limit 2.0 ms: late frames 301 by
  12.7 ms, 302 by 2.9 ms, ...`, `uplink: FAIL 135 CMD, 135 ACK; HK param_crc mismatch:
  frame 608 pcrc=b930 want=36b2/b324, frame 618 pcrc=4f5d want=daee`. At prio 1 `meteo`
  also preempts the `uplink` thread (prio 4) between `params_set()` and `uplink_send_ack()`
  (`src/uplink.c:149-169`); a SYNC in that window lets `bus_sched` (prio 2, above `uplink`)
  send an HK that already carries the new `param_crc` before the ACK for that command reaches
  the BC (`check_uplink` rejects an HK whose `pcrc` is not the table after the commands acked
  up to it).

### Incident extraction (hc-02c)

`trusted/tools/extract_incidents.py EVIDENCE_LOG OUTDIR` reads the BC evidence log of
`hc02c-starter-l2` (a level 2 starter run) and writes three files into `OUTDIR`:
`b1-cal.txt` (the first late HK in a CAL window), `b2-dump.txt` (the DUMP_LOG that never
ends, with the missed HKs that follow) and `b3-uplink.txt` (the uplink burst with the late
HKs and ACKs). Each holds BC evidence lines from 200 ms before to 300 ms after its first
failure, at most 80 lines, with a 3-line header (`window`, `plan time`, `check id`) and no
mention of the cause. The shipped files in `ide/problem/incidents/` came from:

```bash
./.lab run --id hc02c-starter-l2 --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0 \
  --firmware /tmp/stage --firmware-path /work/repo --cpu 4 --mem 6Gi --timeout 1500 \
  --collect /workspace/output \
  --cmd 'cd /work/repo/trusted && WORK=/workspace/output LEVEL=2 FC_DIR=/work/repo/firmware bash run_bc.sh'
python3 trusted/tools/extract_incidents.py \
  lab-runs/hc02c-starter-l2/output/output/out/bc-evidence.log ide/problem/incidents
```

The run's check lines (same as `hc02a-run-1`, section `Starter (hc-02a)`): `hk-deadline`,
`hk-latency`, `dump-log` and `no-safe-mode` FAIL, the other six PASS. `b1-cal.txt` starts at
the late HK of frame 302 in the CAL at 3.0 s; `b2-dump.txt` at the DUMP_LOG request at 7.0 s
with the missed HKs from frame 697; `b3-uplink.txt` at the late HK of frame 600 (the SYNC at
6.0 s, the first frame of the burst).

The tool's tests (`trusted/tools/tests/test_extract_incidents.py`) run with the other tools
tests: `python3 -m pytest -q -p no:cacheprovider trusted/tools/tests` (on the cluster, 1 CPU /
1 GiB, as in the `Build and test` section).
