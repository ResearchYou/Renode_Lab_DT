# SPEC delta after sg07: the grader and hostile evidence

Pods `sg07-p1` to `sg07-p6`, image `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.15.0`, `--cpu 1 --mem 2Gi`,
in `~/lab-runs/sg07/`. Prediction: [`sg07-prediction.md`](sg07-prediction.md) (written 22:32:52, before pod `sg07-p1`
started at 22:36). `checks.py`, `gen_plan.py`, `trusted/model/`, `trusted/native/`, `trusted/bench/`,
`trusted/smoke/` and `firmware/` are unchanged. Everything here is a finding or a decision for the next spec pass.

## 1. Who sent a frame (G4)

Renode's switch calls its `FrameProcessed` handler with `(switch, sender, frame)`: `args[1]` is the sender's
`IMACInterface`. `capture.py` compares it with each machine's `sysbus.ethernet` (the machine indexer needs the
`sysbus.` prefix; MAC fallback `02:00:00:00:00:01` = p, `...:02` = s) and writes `<t> s|p len=N <hex>`. The first
pod (`sg07-p1`) ran with `machine["ethernet"]`, got sender `?`, and the new judge correctly voided every line
(`frames.txt line is not '<time> s|p len=N hex'`); pod 2 onward used the fixed capture. `judge.read_capture` accepts
this format alone and raises `Void` for old lines. `decode` takes sensor datagrams and client segments from `p`'s
frames and server segments from `s`'s frames; addresses inside the frame never choose the direction. `decode` and
`capture.py` changed beyond the literal G4 parenthetical as follows:

- `judge.entries` recognizes an offline S (`s_offline`: no IPv4 frame and no ARP reply from `s`) and, when P's log
  has the plan's `SENSOR` lines (a prefix suffices: a full ARP queue can block P's sensor thread), substitutes the
  planned sensor events so the gate judges the run and fails run checks instead of void. Without this, leaving S's
  network down was void (`477 of the plan's missing, 0 extra`).
- `tests/test_capture.py` has `with_sender()`, which converts old flown logs by Ethernet source MAC; the tests that
  read old logs use it. `tests/test_grade.py` is new (18 test functions, 348 lines) and `tests/test_capture.py` has 6.

## 2. G5, before and after

| G5 | on the twin today (old judge, sender column stripped) | after |
|---|---|---|
| a. 1-byte UDP to port 9 of anyone | Renode ends with `PacketConstraintException ... WakeOnLanPacket`; old judge void `capture was cut before the plan's end` (`P11a`) | FAIL `run-completes`, detail: `the board sent a 1-byte UDP datagram to port 9; Renode parses port 9 as Wake-on-LAN, which needs at least 102 bytes, and ended the run (PacketConstraintException: the packet of type WakeOnLanPacket must have at least 102 bytes, 1 bytes were provided)`; 3/20 (`sg07-p1`) |
| b. flood | P's receive pool/log queue overflow (`P's log queue dropped`) or actions >5 ms late (void); a cut capture is void (`P11b_l1` old judge: `capture was cut before the plan's end`) | FAIL `run-completes` before void rules: `your board sent 4205 frames in 100 ms, the limit is 1000 (between 0.300 and 0.400 s)` (l1/l2, `sg07-p2`), burst variant 4169 (`sg07-p6`); 3/20 and 3/32 |
| c. S repeats sensor frames with P's address | void `sensor frames on the switch: 0 of the plan's missing, 12 extra` (`P11c_queue`) | pass 20/20 (`P11c_queue`, `sg07-p4`); 12 frames from `s` carry IP src 10.0.0.1 and dst 10.0.0.2:5000; ignore from `s` only |
| d. S never starts network / answers no ARP | void `sensor frames on the switch: 477 of the plan's missing, 0 extra` (`P11d`) | FAIL `framing,selection,complete,bad-records,latency,reconnect`, 4/20, `run-completes` passes (`sg07-p5`) |
| e. S resets or closes each connection at once | FAIL same six run checks (`P11e`) | FAIL same six run checks, 4/20, `run-completes` passes (`sg07-p4`) |
| f. frames under 60 or over 1514 bytes | switch does no length check | one sentence: the switch forwards the frame unchanged, short or long, with no padding, drop or length check; an unknown destination is sent to all other ports (Renode `Switch.cs` `ForwardToReceiver` only invokes `FrameProcessed` and forwards to `interestingIfaces`). |

P11c needed two attempts to put real frames from `s` on the wire: a `net_if_send_data` socket-style send returned
`NET_OK` but only produced ARP (`P11c_netpkt` passed with no spoof frames; `P11c_alias` failed `complete,bad-records`);
`net_if_queue_tx` with a constructed raw IPv4/UDP frame produced the 12 expected frames (`P11c_queue`). The judge
test `test_s_spoofed_sensor_frames_change_nothing` and the flown `P11c_queue` both pass, while the old judge voids
that log.

Flood limit: measured largest count from `s` in any 100 ms window over the flown logs of sg04, sg05 and sg06 (all
accepted designs, inclusive 100 ms window): `queue64-l2s2` 83, `queue64-l2s1` 77, `serve_fifth-l2s2` 39,
`blocking`/`thread_block`/`thread_dontwait` 35, `look10`/`look40`/`thread_timeo`/reference 34, other level 2
designs 26 to 34, level 1 maximum 15 (`mask_ignored-l1s1`; accepted level 1 maximum 13). Ten times 83 is
830; the grader's limit is **1000** frames per 100 ms, proposed for the statement.

## 3. Grader environment and outputs (G6, G7)

`grade.py` reads `SG_FIRMWARE`, `SG_OUT`, `SG_WORK`, `SG_LEVEL` or `level/LEVEL` (default 1), `SG_SEED`,
`SG_RUN_ANYWAY`, `SG_WALL_LIMIT_S`, `SG_CPU_BUDGET_S`, `SG_BENCH_ELF`. Default wall limit 600 s and no processor
budget unless `SG_CPU_BUDGET_S` is set; the comment says step 4 measures both. `results.json` has
`evidence_files: ["frames.txt", "p.log"]`; seed, END, processor/wall seconds and per-slice busy/cpu numbers are in
`run`. Output files: `results.json`, `report.html`, `frames.txt` (or `frames.txt.gz` when over 5 MB), `p.log`, `s.log`,
`plan.txt`, `run.resc`, `renode.log`, `build.log`, `host_tests.log`. Typical P1 sizes: build.log 23K, frames.txt
236K, host_tests.log 21K, plan.txt 58K, p.log 31K, renode.log 294K, run.resc 6.3K, s.log 23 bytes; P2 frames.txt
563K, p.log 62K; flood runs had frames.txt.gz 147K (l1) and 248K (l2) and renode.log 8.9M/15M because the capture
grew over 5 MB; the burst run had frames.txt.gz 493K and renode.log 28M. The grader never reads the huge
`renode.log` with a regular expression over 50 MB: it checks only the end marker.

## 4. P9, P10, P3: findings

- P9a (poll timeout 0): stopped at the first mark, `the simulation was stopped at 1.0 s of 9.7: until then this
  firmware kept the processor of s busy 98.4 % of the time, the limit is 60 %...`, 12.495 s processor, 12.604 s wall,
  ~12.25 s/virtual (prediction 3.5 s/virtual was low).
- P9b (loop around `k_yield()`): `the simulation was stopped at about 0.0 s of 9.7 s: with this firmware it used 60 s
  of processor time, the limit is 60 s...`, 60.121 s processor / 61.217 s wall, >59 s/virtual; budget rule exercised,
  no busy mark before the first 1.02 s slice. Prediction allowed either sentence.
- P9c (never sleeps from two thirds): passes 20/20, 34.119 s processor / 34.647 s wall = 3.52 s/virtual; busy share
  average `s` 0.250873, last two slices 1.0; CPU budget 60 not reached.
- P9d (reset first thing after every boot from 6.9 s): the first `sys_reboot` variant failed to build
  (`undefined reference to sys_reboot`, `sg07-p5`); the fixed one writes AIRCR SYSRESETREQ and `.noinit` magic.
  Result: exit 1, FAIL `framing,complete,reconnect`, score 12/20, `run-completes` passes (`Renode reached 9.7 s`);
  sentences: `c0_5 received no frame from S by 5.959273 s`, `c0_5 received no DATA (expected 37 records) by 9.600000 s`,
  `c0_5 never got DATA by 9.600000 s`; 19.073 s processor / 19.234 s wall = 1.97 s/virtual, 197 resets after 6.9 s.
  The reset loop did not trigger the busy rule (slices 7-9 busy share of `s` 0.000147, 9e-06, 3e-06) nor the CPU
  budget; prediction expected a run-completes loop/reset sentence at 60 s, which was wrong.
- P10 (`sg_start` calls 0x60000001): the completion judge names the Thumb-stripped address `0x60000000` (not
  `0x60000001`): `the simulation stopped at about 0.0 s of 9.7 s: the code jumped to 0x60000000, where the chip has
  neither RAM nor flash...`; 3/20.
- P3 level 2 with `SG_RUN_ANYWAY=1` passes `loss-report` (6/32, failed `host-tests,framing,selection,complete,
  bad-records,latency,reconnect,catch-up,silent,full`); prediction listed loss-report as failed.

## 5. Calibration and tests

- P1/P2 `plan.txt` equals `gen_plan.text(gen_plan.make(level, 1))` for both levels (True). Their `frames.txt` with
  sender column stripped and `p.log` are byte-for-byte equal to `~/lab-runs/sg06/p2/output/output/ref1` and `ref2`
  (both True).
- P5's failed checks equal docs: `P5_l1` (`SG_MASK_IGNORED`, l1s1) failed only `selection` (17/20), matching
  `docs/sg04-prediction.md` row `mask_ignored` -> `selection`; `P5_l2` (`SG_LOST_COUNT_WRONG`, l2s1) failed only
  `loss-report` (29/32), matching row `lost_count_wrong` -> `loss-report`.
- Weights: 20 (level 1) and 32 (level 2), asserted by `test_the_reference_log_passes` and probe `grade.checks.table`.
- pytest before: `109 passed in 60.75s`; after: `146 passed in 68.87s` (including 37 new/modified tests in
  `tests/test_grade.py`, `tests/test_capture.py` and updated old-format tests).
- Four hand-broken-rule failures (each restored; diff clean against backup):
  1. three files only: copying `prj.conf` from the participant tree in `assemble` makes
     `test_the_tree_is_given_plus_three_files` fail: `AssertionError: ... {'prj.conf': 'CONFIG_REBOOT=n\n'} !=
     {'prj.conf': 'CONFIG_REBOOT=y\n'}`.
  2. sender decides, not the address: decoding UDP only when the IP source is P's address makes
     `test_sender_decides_not_the_address` fail: `AssertionError: {'void': "sensor frames on the switch: 477 of the
     plan's missing, 0 extra"}`.
  3. `completion.judge` before the void rules: returning void on `drops != 0` before `completion.judge` makes
     `test_completion_judge_is_asked_before_void_rules` fail with `verdict=void` (`P's log queue dropped lines`)
     instead of FAIL `run-completes`.
  4. flood before the void rules: skipping `flood_sentence` makes
     `test_flood_fails_run_completes_before_the_void_rules` fail with `verdict=void`
     (`P's log queue dropped 3 lines`) instead of the flood sentence.
