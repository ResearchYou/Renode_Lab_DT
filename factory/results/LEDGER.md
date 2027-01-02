# Factory ledger

Every measurement, worker task and persona session, newest last. Raw run directories stay
on cloud_s1 in `/srv/lab/runs/<id>/` (log.txt, metrics.json).

## Infrastructure baselines (2026-12-14)

| What | Value | Run id |
|---|---|---|
| Base image `renode-lab/base:zephyr4.4.1-renode1.16.1` | 2.79 GB compressed, 6 layers; cold build 670 s on s1 BuildKit; labkit-only rebuild 4 s | build logs in `/srv/lab/runs/_builds/` |
| Base image `hal_st` layer (2026-12-14) | Added as its own layer after the SDK: 12 s rebuild, no SDK rebuild. Enables Zephyr's ST MEMS sensor drivers. | base-halst-lis |
| Run ConfigMap size | The firmware tarball travels in the run's ConfigMap. `kubectl apply` also copied it into a 256 KiB annotation, so tarballs over about 190 KB failed (gt-08 lost an hour); `kubectl create` takes the documented 700 KB. | dbg-cm1, dbg-cm2 |
| Disk pressure on both workers | 08:29-08:36: eight workers and two persona rounds building and pulling distinct multi-GB images pushed both 70 GB root disks past the kubelet's 15 % imagefs threshold; image GC recovered it without evictions, but the node taint held for the 5-minute transition period and every lab run sat Pending (yk3-warn timed out). Both workers have an almost empty 160 GB /home; moving containerd there needs the owner's sudo. | yk3-warn |
| Run logs with raw bytes | One non-UTF-8 byte in a pod log crashed lab-remote with UnicodeDecodeError and lost the run's log (ps-sp lost its last runs); kubectl output is now decoded with replacement. One run (gt8s-suite) came back `completed-uncollected` with an empty log in 0.18 s: not the quoting, but an older pod of the same run id. lab-remote now follows only the new Job's pod (by uid, never a terminating one), deletes the old Job in the foreground, and stops an earlier lab-remote of the same id (an ssh drop makes the client retry `run`); `lab install` swaps the file atomically. | lr-tests-utf8, gt8s-suite, lr-tests-uid, lr-uid-b |
| Evicted pods (2026-12-14, round 6) | DiskPressure on k8s-worker1 (seven times in 7 h) evicted a persona check pod before it started; lab-remote returned `completed-uncollected`, no exit code, empty log, 0.18 s, and the persona took it for a compile error (12 minutes lost). Evictions and admission refusals are now `error:<reason>` with the kubelet's message; the check retries once like run-twin and is not counted (8fdb073). Worker2 pruned of three superseded lab images, 14 to 24 GB free. | p-eda7fc41-c02, cz-evict-tests |
| Base image first pull on a worker (HDD registry on s1) | 47.1 s for 2.79 GB (about 59 MB/s); warm pull 0.03 s | base-smoke |
| Zephyr hello_world build, 4 CPU limit | stm32f4_disco 25.3 s, nrf52840dk 27.6 s (CPU-throttled 184 s of 174 s used: the 4-core limit binds) | base-smoke3 |
| Renode boot + 2 virtual s, one machine | 5.2 s wall (mostly Renode start-up) | base-smoke3 |
| GhostTag reference, 6 tags + 3 gateways + 2 attackers, 8 virtual s | 147 s wall, 141.8 s command, 446 CPU-s, throttled 272 s, peak 1.94 GB | e2e-ghosttag-ref |
| Pure-Python test job (pytest image) | 7.5 s wall, 1.3 s command, 33 MB | labkit-review |

Observations:
- Every heavy run is CPU-bound at the 4-core limit. GhostTag would gain from 6-8 cores, but
  the platform gives participants 4, so scenario timings must be judged at 4.
- Job start overhead is about 5 s (scheduling, init container, firmware unpack).

## Worker tasks (DeepSeek V4.1 Flash via opencode, owner token)

| Task | Result | Wall | Steps | Tokens in / out | Review |
|---|---|---|---|---|---|
| 01-labkit | accepted (25 tests after review fix) | 3.0 min | 53 | 2.18 M / 25.3 k | clipped build error lines; otherwise clean |
| 02-persona-harness | stopped at the 60 min limit, finished in review | 60 min | ~430 | 92.6 M / 140 k | Worker looped on one test for most of the hour. Review fixed real bugs: the driver wrote stale state back after each block (lost every run record), token parsing read the wrong event field, feedback was never revalidated after the retry, the API key was expanded into temp files (no token was written: tests ran without it; 1396 dirs deleted), block minute used total minutes; tests hard-coded PATH. 33 tests pass on the cluster. |
| 03-spike-uart-bus | stopped at the time limit, finished in review (a68a2eb) | 120 min | ~600 | n/a | Worker built node firmware, gen_resc, analyze and 13 tests, then chased a probe crash. Review computed the answers from its logs and added determinism.sh. See [FINDINGS](../spikes/uart-bus/FINDINGS.md) on dev/spike-uart-bus. |
| 04-aqualine-plant | stopped at the time limit, rewritten in review (aqualine 52d35b4) | 120 min | 614 tool calls | n/a | Worker spent its last hour on a segfault in its own test (125-register read past a 16-entry table) and wrote 1300 lines of debug scaffolding. Review found library bugs: GAP_SPLIT and OVERFLOW never reported, a clean frame polled late came back as GAP_SPLIT, unsupported FC answered as 0x80, FC 0x10 read past short frames, stdio in the library, motor heating while the pump was stopped, a wrong chlorine volume floor, and coil writes that never reached the model. The C trace and the Python mirror used different scripts and columns, so the equivalence test could never pass. Now 29 C tests, 5 pytest (bit-identical C/Python traces), ARM build clean. |
| 10-spike-can-bus | stopped at the time limit; blocker solved in review; relaunched as 10b | 120 min | 295 tool calls | n/a | Worker spent the run patching Zephyr's bxCAN driver through modules and CMake. Review root cause: Renode STMCAN sets INAK only for INRQ=1 with SLEEP=0, but Zephyr and ST's HAL write INRQ while SLEEP is still set (MCR 0x10002 -> 0x10003). One monitor write per controller (MCR=0x10000 before boot) fixes it, with no driver change; Zephyr's counter sample then works across two machines. |
| gt-07-r3-feedback | done, corrected in review (ghosttag 6267423) | ~40 min | 217+/46- | 8.4 M / 28 k | Worker delivered the contract-gate diff, the energy floor, expected/got output, banners and 5 validator tests, and ran all acceptance runs. Review found three wrong facts it wrote into problem.md from bad measurements (printf "does not link" -- it links, %f prints *float* on the tag; "8 records, no erase" for 2000 epochs -- measured 125 records, 250 writes, 1 erase; 170/14 checks -- measured 139/20), a weakened hidden suite (dropped `status == 0 &&` from 4 checks, so a failing boot passed the write budget; one check split into two with the same label) and a lost final newline in problem.md. All fixed and re-verified on the cluster (27 pytest, 4 runs). |

Lessons for planning workers:
- Open-ended spikes (Renode + Zephyr driver behaviour) make DeepSeek iterate for an hour
  (45+ cluster runs). Give spikes the hard scaffolding (overlay, .resc, one working
  experiment) and ask the worker only to extend and measure.
- Tell workers explicitly when to stop and report instead of patching upstream code.
- Fake test doubles written by the worker can hide driver bugs (the fake launcher rewrote
  state.json); review test doubles as carefully as the code.
- Workers 03, 04 and 10 all hit the 2-hour limit while debugging something peripheral to
  the task (a probe, their own test, an upstream driver). Every plan now names the stop
  condition ("if X, stop and report") and the reviewer budgets one hour to finish a killed
  task.
- A five-minute controlled probe by the reviewer (stock sample, register trace, model source)
  beat the worker's two hours on the CAN blocker. Run that probe before writing a spike plan.
| bms-01-pack | accepted after a review fix (voltchain 8cb9766) | 84 min | 450 tool calls | 54.6 M / 149 k | Worker delivered the trusted C pack model, chain framing, a bit-identical Python mirror, 16 C tests, 6 pytest and the target simulator (TARGETS OK, ARM -Werror build clean). Review found the spec one byte short on the chain record (14 bytes of fields for "15"); the worker had padded it with a per-record type byte. Replaced by `seq` (SNAPSHOT count mod 256, lets the BMU spot a CMU that missed a snapshot); spec now states big-endian fields, truncating views and the 4.214 V no-BMU peak. Cluster rerun after the fix: all pass. |
| 10b-spike-can-bus-measure | stopped at the time limit, no measurements | 120 min | 550 tool calls | 77.1 M / 141 k | Worker reported (unverified) that the stock CAN hub path crashes in `CANMessageFrame.ToSocketCAN`, then wrote its own Python hub; `TransmitData` reached the hub but no receiver saw a frame while `RunFor` ran under serial execution. It spent the second hour on IronPython reflection. CAN stays parked until a narrowed spike reproduces the crash with a two-node stock `CANHub`. |
| bms-sp-chain-spike | stopped at the time limit, no findings | 120 min | 225 tool calls | 22.3 M / 81 k | Worker wrote node firmware, gen_resc and analyze for the chain, then spent the run on build errors and on probe runs that outlived their container timeout. Its node forwards with `k_busy_wait(200)`, the pattern that later turned out to cost about 25 wall s per virtual s per STM32F4 (see Platform measurements). Relaunch after the no-spin rule. |
| yk-02-replay-level2 | accepted after review fixes (yubikey e637cc9) | 46 min | 384 tool calls | 32.1 M / 69 k | Worker delivered the 18-request host script with relative counters, per-request validator and report lines, the ring-of-8 reference, a rewritten problem.md and all six acceptance runs. Review found: a response with a broken frame (magic, guard, CRC-8) passed when status and counter were right; FAIL lines quoted the table's absolute counter, not the relative one the host checked; the report summary counted FAIL lines as passed; boot and script-completion failures no longer changed the exit code; problem.md said one pair leaves the ring where two do. Fixed and rerun on renode-lab/yubikey:l2r with a new `badcrc` mutation: reference 21/21, every mutation fails exactly its rule (runs yk2r-*). |
| gt-08-r4-feedback | done, corrected in review (ghosttag 19a0025) | 120 min (stopped at the limit) | 130 tool calls | 11.3 M / 38 k | Worker wrote the fixture traces, journal dump, area banners, twin-after-failing-suite, honest fleet checks, header codes, starter CRC and most of problem.md, and ran gt8-ref/-starter/-nocommit; its last hour was lost to the lab ConfigMap limit (fixed in 140058f). Review found: the per-area counts printed after each area instead of the `Suite summary by area:` block the validator parses (so "failing areas" never appeared); a compile failure ran the Zephyr build anyway and could not be told apart from failing checks (gcc and the suite both exit 1; now `protocol-build.status`); the cut boot was reported as the "first fixture error"; the dump printed before "expected/got"; validation.json and the report still showed energy 1000000000; its overwrite mutant never overwrote; the worked record was left as `...`. All fixed; reruns gt8s-* on renode-lab/ghosttag:r4fix2 (ref 149/149 SURVIVED, pytest 36, sample 21). |
| ps-sp-safety-spike | stopped at the time limit, no findings | 120 min | 191 tool calls | 17.4 M / 82 k | Firmware for five roles, gen_resc and analyze written; its last runs lost their logs to a lab-remote crash on non-UTF-8 pod output (fixed in 9448541) and it never applied the SysTick fix. Relaunched as ps-sp2 with P1/P2/P3 priorities. |
| audit-01-platform-labs | stopped at the time limit, partial | 120 min | 272 tool calls | 21.9 M / 46 k | SVD/seed Dockerfile commits on all three lab branches; lorawan and tinyml solved; **lorawan's validator passed both wrong solutions** (a1-lorawan-wrong1, -wrong2 exit 0; cause to be confirmed); spi never ran its test (an `exec ... &&` in its entrypoint). Relaunched as audit-01b. |
| audit-01b-platform-labs | done, comment corrected in review (audit/spi 082cd25, audit/platform-labs 8fcc4ae) | 33 min | 201 tool calls | 16.8 M / 39 k | Repaired the spi image (the entrypoint exec'd the build and never ran the test; Renode 1.16.1 rejects the trailing LoadELF `0`), measured spi starter/solved/2 wrong (1.8-1.9 GiB, 68-93 s), wrote three audit pages and hint ladders. Verdicts: **lorawan ready after fixes** (validator greps six substrings, the starter and both wrong solutions pass, 4.8-4.9 GiB peak so it needs `--mem 8Gi`), **tinyml ready after fixes** (sample values never checked; a hard-coded UART passes), **spi not ready** (the shipped starter is the finished solution). Review removed an invented claim from a Dockerfile comment. | a1b-spi-* |
| hc-01a-common | stopped at the time limit, broken; continued as hc-01a2 | 115 min | 1104 tool calls | 166 M / 210 k | Wrote every file of the HALO common library, then spent its time in 538 local python scratch calls. Review on the cluster: test_main.c does not compile (a test listed but never written), 16 of 39 Python tests fail. Real bugs: Python Rice encoder differences a group from one prev, Python decoder ORs the k low bits into bit 0, both escape codes are 42 bits (a stray zero) where the spec says 41, the C escape writes bit 16 last, both parsers inject a phantom 0x00 after a rescan. Wrong test expectations: frame CRC (0xA6A5 is right), tri(65533) (-32764), p(0) (4677.886 Pa). hc-01a2 carries the exact fixes and a single parser algorithm. | hc01a-rv1, hc01a-rv2 |
| yk-03-level2-boundaries | done, corrected in review (yubikey fa70082) | 44 min | 165 tool calls | 13.8 M / 48 k | 24-request host script (stale on a part-full ring, full pair compare, stale boundary, precedence on multi-error requests), graded reply MACs (lab MAC recomputed in C#, YKMOCK1 for GET_INFO, zeros on errors), starter checks replay before touch. Worker also fixed a host race (touch bit cleared before the token read it; torn replies). All nine mutations caught; earlystale over-fires (an empty ring's lowest nonce is 0xFFFFFFFF), crclast and touchbeforecmd each fail one extra row. Review: the starter comment stated the wrong precedence ("a replay counts first"), a `_Static_assert` kept the `last_*` statics alive, and problem.md claimed a `-Werror` build that does not exist; all three fixed. | yk3-*, yk3r-ref, yk3r-starter |
| ps-sp2-safety-spike | stopped at the time limit, no findings; narrowed as ps-sp3 | 108 min | 313 tool calls | 45.8 M / 99 k | Rewrote the node's work thread and logging, then spent the hour in a dev loop. Measured on the way: 5 MCUs on UART hubs, 5 virtual s at quantum 100 us = 171-175 s wall, 2.8 GB (~35 wall s per virtual s, so the spec's 100 s run is about an hour); the network node n3 logs BOOT and START and never its periodic LOAD line. ps-sp3 drops Q2/Q3/Q6, diagnoses n3 by PC sampling, measures cost against machine count and quantum, and must recommend whether the plant and the network become C# models. | ps-sp2-dev-1214075139, ps-sp2-dev-1214075705 |
| qn-sp2-sensor-spike | stopped at the time limit, rejected; the core done in review, continued as qn-sp3 | 110 min | 779 tool calls | 114 M / 224 k | No working sensor run. Its `resd.py` used an invented block encoding (Renode's `grammar.py` was in the image), it ran 530 local python calls and blamed "bitwise & broken in Python 3.14". Files archived in `~/lab-sessions/qn/qn-sp2-rejected/`. Review made the sensor work (see Spike results, QuakeNet) and kept that as `factory/spikes/quakenet/probe/`. | qn-lis-probe1..11, qn-resd-look1..3 |
| labfix-02-spi | done, watchdog corrected in review (labfix/spi ff33f07) | 62 min | 297 tool calls | 25.0 M / 48 k | The spi lab's starter is now a real starter (33 of 43 checks fail), the reference passes 43/43, both wrong solutions and the empty submission fail, Terra's solution passes, CRC check value 0xF4. Review raised the run watchdog from 90 s (normal runs take 70-95 s) to 600 s and fixed its comment. | lf2-ref, lf2-rv-ref |
| 05b-aqualine-smoke | stopped at the time limit, rejected (only the F1 fix kept) | 110 min | 1462 tool calls | 205 M / 281 k | Never ran the smoke: 750 local python calls re-analysing the old aql-smoke-st3 logs. Left 31 of 37 checker tests failing and an invented "HMI hold" path in the field node whose comments contradict the code. Kept: F1 corrupts the master's real 11-byte unit-1 read and logs `FAULT id=F1`; F3 logs each busy reply (its log macro printed the timestamp as the unit; review switched both to `node_log`). Worker diff and tree in `~/lab-sessions/aql/05b-rejected/`. Next: 05c with a smoke run in its first 20 minutes. | aql5b-rv-tests |
| gt-09-r5-feedback | accepted, one check corrected in review (ghosttag f843baf, ea693ef) | 9.4 min | 90 steps | 5.8 M / 16 k | Sample suite: all 64 SipHash vectors and the ratchet print expected/got; the endurance area runs 2000 epochs; problem.md gains a SipHash checkpoints box (all 15 state words re-derived independently in review). Review found the fourth endurance check replaced by a status-only check (the sample's fake flash did not count bodies and commits) while problem.md said the checks were the graded ones; added the two counters and the graded check: reference 79/79, starter fails 78. Image `renode-lab/ghosttag:r5fix3` also has the round 5 wording fixes (b53f581). | gt9-ref, gt9-starter, gt9-sample-*, cz-gt9-sample2, cz-r5fix3-seed |
| labfix-01-tinyml | done, path lookup rewritten in review (labfix/tinyml fca3a98, 5e0c75d) | 85 min | 254 steps | 21.5 M / 53 k | The tinyml validator now runs the published stream plus a fresh random stream (seed printed, `LAB_STREAM_SEED` repeats it) and compares every SAMPLE/THRESHOLD/MODEL/DISAGREE/SUMMARY line with a Python reference that parses the reference's constants; the sensor takes a `SampleList`. Worker table: reference 0, starter 1, hard-coded UART 1 (stream 2 fails on SAMPLE), half-hard-coded 1, both audit wrong solutions 1. Review found `filters_ref.py` searched `/`, `/workspace/firmware` and `/workspace/firmware/firmware` for `model_weights.h`: in the platform layout the reference crashed ("not found"), and a participant's own weights file could have become the reference. Constants now come only from the image's seed copy or the repository, with fallbacks pinned by a test. f12: reference 33/33 lines in both streams, starter 1, changed model threshold fails at stream 1 line 9. | lf1-*, cz-lf12-pytest, cz-lf12-ref, cz-lf12-starter, cz-lf12-weights |
| qn-sp3-sensor-spike | killed at 44 min by the laptop T3 restart; continued as qn-sp3b | 44 min | 180 steps | 19.7 M / 82 k | Wrote node/, resd.py, gen_resd/gen_resc/analyze/run_spike.sh, then 25 minutes of reflection probes on a `FeedAccelerationSamplesFromRESD` that "divides by zero". Review root cause in two runs: the wrapper's inner `LIS2DW12` is not registered in the machine (`Couldn't find machine for a given peripheral`), so the stock RESD feed cannot work through it; the wrapper now has its own `PlayResd`. | cz-qn-resd1, cz-qn-resd2 |
| gt-10-r6-feedback | accepted, two graded conditions restored in review (ghosttag 7dc8234, 0a637fe) | 20.5 min | 76 steps | 4.7 M / 18 k | Journal reboot checks print one detail line naming the failed condition (`next emitted epoch 16, expected >= 48`); cut labels name the boot; fixture notes say writes count from 1 per test; the sample checks the worked 40-byte record (80 checks); the validator reads FATAL lines from `tag-sample.log`; problem.md names the areas the sample lacks and the last-slot rule. Review: the helper had changed two graded checks (a failed reboot passed "never reuses", an added `recovered` condition); restored. Runs cz-gt10-*: reference 149 PASS, starter 48 as before, pytest 37. Image `renode-lab/ghosttag:r6fix`, round 7 started 12:43. |
| qn-sp3b-sensor-spike | stopped at 84 min (it also hosted hc-01a3's zombie session); Q1 only | 84 min | 106 steps | 7.1 M / 29 k | The forked node firmware logs `BOOT` and then nothing; Renode shows writes to 0x8 and 0xFFFFFFFF (a NULL or wild pointer). The worker blamed 4-byte I2C accesses and patched the wrapper, but the stock `accel_trig` sample on the same wrapper worked in the probe, so the fault is in the node firmware. Review probe (runs cz-qn-node1..10, about 40 min): `node/CMakeLists.txt` called `project()` before `find_package(Zephyr)`, so CMake took the host toolchain (the "objcopy cannot recognise zephyr.elf" error qn-sp3 worked around with a double build) and the ELF hung in kernel init, writing 0x0-0x30 in `z_add_timeout` millions of times. Swapped: builds clean, 100 samples/s. Also found: the node printed m/s^2 as if it were g, and two modes busy-poll. Continued as qn-sp3c. Long idle gaps (13 and 38 min between messages). |
| hc-01a2-common | stopped at the time limit, acceptance hung; continued as hc-01a3 | 105 min | 298 steps | 43.3 M / 105 k | Fixed the build and most Python failures. The hang was ours to find: both parser rescan paths called `drop_to_sync()` with the failed frame's 0xA5 still at `buf[0]`, so a bad CRC looped forever and a bad length recursed (fixed in review, `drop_frame_start`). Left 5 C and 9 Python failures. |
| hc-01a3-common | stopped at 50 min, no progress; finished in review (halo b408194, e0efe11) | 50 min | 352 steps | 60.7 M / 78 k | Spent the run on its own probes, which printed `q + 1u + k` = 74 at q = 63, and decided the library escaped wrongly; the library escapes at q >= 24 as specified, and the test's expected size was wrong. Review: all 5 C failures and their Python twins were test errors (hand arithmetic in science `x[2]` and the Rice sizes, `n = 1` against a whole-group API, a bad length expected to lose the frames behind it, an aliased payload buffer, uppercase vector labels). Run cz-hc-rv6: C 20/20, pytest 44/44, blocks 0..399 at 39.75-43.26 % of raw. Lesson: a worker that doubts arithmetic needs the spec value written in the plan, not more probes. |
| ps-sp4b-safety-spike | accepted with a review fix (renode-factory-w13 10fe2b5); the hub verdict was wrong | 95.5 min | 289 steps | 31.2 M / 80 k | n3 polls its second line and forwards; nodes boot clean, 1 virtual s in 14-18 s wall, 0.80 GiB. Its conclusion "Renode's hub does not deliver into a peer USART" was false: the generated .resc put the channels on `cellnet` by usart1 while their firmware talks on usart3, and its byte probe injected with `WriteChar` (the USART's own RX, never the hub). Wiring fixed in review: n3 FWD 605 (was 7), HMI STATUS 598 (was 0), run cz-ps-wire1. Channel RX and plant RXOUT still 0. Cost table (pre-fix, ps-sp5-cost2): 5 virtual s, 100 us / 1000 us: n0+n1 41.5 / 25.8 s, n0..n3 50.8 / 20.9 s, all five 59.4 / 27.1 s. |
| hc-01b-bc-skeleton | stopped at 42 min; drifted into custom boards; build fixed in review, continued as hc-01b2 | 42 min | 171 steps | 13.5 M / 54 k | Wrote bc/, fakefc/, gen_resc.py, run_bc.sh in 3 minutes, then 66 runs on Kconfig errors: `fakefc/Kconfig` lacked `source "Kconfig.zephyr"`, so PRINTK, SERIAL etc. were undefined, and the worker moved to a custom board, BOARD_ROOT, variants and a Zephyr module. Review restored the stock board with per-app overlays and the one Kconfig line: first run works (cz-hc-b1: 990 SYNC, 989 HK, frame 400 absent, frames 300-302 lat 2742, frame 500 chk=bad, default lat 525-542 us, Renode 24.5 s wall for 10.05 virtual s); the `end` line falls after the run. |
| 05c-b-aqualine-checker | stopped at the time limit, no report; review continues (see the clock-drift spike row) | 110 min | 560 steps | 71.6 M / 167 k | 89 test runs and 151 checker runs; left debug prints, a `test_dbg.py` and 21 of 39 tests failing. Review found two causes the checker was papering over: the test master's FC 0x10 (`hmi_mirror`) declared 10 data bytes and carried 8 (five mirror registers instead of four, the loop overran the 17-byte buffer and the CRC overwrote bytes 15-16), so unit 5 answered exception 03 and the checker grew a "min(len, 17)" model; and the HMI node's firmware clock loses 1.14 ms per virtual second against the others, which makes `apply_consistent` see a 2-tick difference. |
| bms-sp2-chain-spike | stopped at the time limit, no report; continued as bms-sp2b | 109 min | 204 steps | 22.8 M / 95 k | Wrote the chain firmware, gen_resc.py, analyze.py, tests; then measured "1500 wall s per virtual s" and OOMs. Cause (review): gen_resc.py wrote `emulation RunFor "10000"` for 10 ms; Renode reads a bare number as seconds (cz-chain-runfor1). The firmware does not spin: one node runs 1 virtual s in about 5 s wall with start-up. |
| ps-sp4c-rx-path | accepted with two review fixes (renode-factory-w13 edf57ee); its open question was the firmware's own | 96 min | 252 steps | 25.7 M / 76 k | Rebuilt the receive layer as asked (per-line ring, assembler, ISR; no polling) and found it costs nothing, but ended with "bytes arrive at n0/n1, no frame completes" and spent 20 min on a debug switch (`-D` on `west build` without `--`, then an app Kconfig ending in `source "Kconfig"`). Review (cz-ps-rx1..3): the channels and the plant called `stop_at()` one period after start, so their work thread drained twice and exited; the network queued forwards without waking its send engine. Fixed: every line assembles, 0 bad frames. Its cost table was measured on dead receive paths; remeasured: five machines 20.9 wall s per virtual s at 100 us, 1.92 GiB (cz-ps-cost1). |
| qn-sp3c-sensor-spike | stopped at the time limit, no report; accepted after review fixes (renode-factory-w12 344368f) | 110 min | 438 steps | 63.5 M / 112 k | Measured the RESD feed exactly (1100/1100 samples, cz-qn-resd2) and a wrapper fix that ends the empty-FIFO warning flood; its plan had no clock deadlines and it spent the last 20 min half-rewriting the RESD reader. Review: the runs were non-deterministic because no script set serial execution; with it they are identical but cost about 47 wall s per virtual s for two polled-I2C sensor machines (cz-qn-det1). Also fixed: the RESD reader (17 tests pass, cz-qn-tests2), drift added in Hz instead of ppm. |
| hc-01b2-bc-measure | stopped at the time limit, no report; accepted after review fixes (halo-w1 73170a3) | 108 min | 162 steps | 10.8 M / 44 k | Did the end line, logger-only output and static objects, then spent the second hour on 10 us quantum runs and broke the fake FC: it dropped every SYNC whose last byte was not 0x00 (989 answers became 3). Review also fixed the clock marks (relative sleeps put 5 s at 6 s), `one.sh` (never passed WORK) and HK 1's unset snapshot. Measured in review (cz-hc-b2rev2/3): HK latency 651/703/751 us at a 300 us answer delay, 351/403/451 at 0, two runs identical, 23 s wall for 10 virtual s; at a 10 us quantum no HK arrives (open). |
| bms-sp2b-chain-measure | stopped at the time limit, no report; replaced in review (renode-factory-w11 350c8af) | 110 min | 323 steps | 43.3 M / 108 k | Third attempt at the chain spike. Its `gen_resc.py` wrote the quantum as `"0000100"` (100 s), wrote each role word and then cleared it before the measured phase (the firmware read experiment 0), and loaded the ELF through Python; the firmware listened on USART3 only and forwarded every frame the wrong way. Review rewrote `gen_resc.py` on labkit `Resc`, the firmware (per-line RX, one hop timer per line, TX and log threads), `run_spike.sh` (sequential runs, `meta` per run) and `analyze.py` with 10 tests; the first cluster run gave 199 of 199 round trips. Results in Spike results. |
| 05d-aqualine-gaps | stopped at the time limit, no report, never ran on the cluster; finished in review (aqualine-w5 13baeb8) | 110 min | 457 steps | 75.0 M / 124 k | Did the docs and field-node part of the one-gap rule right, then turned the checker's `violations` item into a timing heuristic (CRC_BAD "carried" splits, byte-airtime matching) that lost its `st=SPLIT` filter, so every monitor frame counted as broken; 21 local scratch scripts, no cluster run. Review smoke cz-aql5d-smoke1: the 21 s event left 2000 us between the two requests (`k_usleep` rounds to the 2 kHz tick), two whole frames. Fixed: a 1200 us busy wait and no pre-send sleep for that poll; `violations` = one `st=SPLIT` per gap event and nothing else; `replies` also flags unanswered requests (outside boot, F2 and the gap events); fixture rebuilt from the real smoke, 34 tests; cz-aql5d-smoke2 all items ok, smoke2 and smoke3 identical. |
| 10d-can-gateway | stopped at the time limit, no report, nothing new measured | 110 min | 318 steps | 37.7 M / 84 k | Spent the run on why the gateway's CAN2 never starts: traced the slave controller's init sequence through printk bisection (can_set_mode on can2 never returns), then tried to bypass Zephyr's driver by copying its private structs into main.c and ended mid-edit with a firmware that no longer builds. E3-E5 still open; FINDINGS unchanged from 10c. Review probe `spikes/can-probe/can2` (MCR=0x10000 on both controllers; 10d wrote 0x10001): can2's set_mode, filter and start return 0, and the fault is in the model: CAN2's first filter reported FMI 28 (numbers ran on across all 28 banks), Zephyr called a null callback, and with one CPU aborted under serial execution `RunFor` never returned while memory grew (cz-can2-init3: under 0.3 virtual s in 300 wall s, 5.4 GiB). LabSTMCAN fix 5 counts CAN2's filters from `CAN2SB`: 100 of 100 frames can1 -> gateway -> can2, 1.2 virtual s in 5.3 wall s, 0.72 GB (cz-can2-fmi3, cz-can2-repo1). |
| ota-sp2c-boot-chain | stopped at the time limit; FINDINGS written, nothing measured | 110 min | 428 steps | 55.0 M / 92 k | Reported that Zephyr's stock flash driver "does not erase or program here" (rc=-22 on every call). Review: the app passes CPU addresses (0x08004000, 0x0802xxxx) where Zephyr's flash API takes offsets from the flash base; the review probe passes offsets and works with the same driver. Its boot-chain run died on a `peek` script error; it did establish that after several `LoadELF` the PC is the last image's entry. Continued as ota-sp2d with the offset fix and a boot-through-the-vector-table recipe. |
| yk-04-level3-spike | stopped at the time limit, no FINDINGS, no branch | 110 min | 279 steps | 34.0 M / 99 k | Lost the run to the lab image, not to the questions: `--firmware` uploads land at the `--firmware-path`, while `/workspace/firmware` is an image volume, so for most of the run its runs used the image's old files; then fought Renode 1.15.3's C# API names (`IMachine` has no CPU timing; `Antmicro.Renode` namespaces) for a host-triggered reset. Q1-Q4 open. Next attempt: reset from the `.resc` between `RunFor` segments (fixed time), the host keeps its script index across its own `Reset()`. |
| qd-sp1-quad-plant | stopped at the time limit, no FINDINGS | 110 min | 209 steps | 20.5 M / 63 k | 46 single-question runs on Q1; the C# hub compiled and its properties were set from the monitor, but the worker left a `throw new Exception("probe start")` in `StartRun` and deleted the line that attached the physics tick handler, so its last runs had no physics and no CSV. Review probe `spikes/csharp-irq-probe` (9e9d42d): a `LimitTimer` on `machine.ClockSource` raising a level GPIO IRQ to `nvic@62`, dropped on a STATUS read, gives 1000 IRQs per virtual s, none lost (cz-tickirq1); the continuation restores the hub on that pattern. |
| ota-sp2b-flash-spike | stopped at the time limit, no report, nothing measured; continued as ota-sp2c | 109 min | 147 steps | 13.0 M / 45 k | Its runs timed out because `run_spike.sh` called itself (line 43, removed in review at 13:00); it then believed the stock flash driver failed and wrote its own (`flash_dev.c`), which broke the link (`multiple definition of __device_dts_ord_13`). The review probe answered Q1/Q2 in three runs (flash row in Spike results). |
| 10c-can-measure | stopped at the time limit, no report; E1, E2 measured; continued as 10d | 109 min | 530 steps | 75.1 M / 118 k | E1 (2 nodes, quantum 100 us): 151/151 frames, receive minus send median 0, p95 100, max 100 us; at 10 us p95 0. E2: simultaneous sends deliver both frames (can-10c-e1-2, -e2-2); its "lower id first in 299/300" is wrong: the machine created first is delivered first (review probe cz-can-arb3). E3 gateway: every frame dropped by the filter bank on the CAN2 side; the stock `.repl` makes can2 the slave of can1 (cz-can-repl1), so the CAN2SB bank split is the next suspect. |
| ps-sp3-safety-spike | killed at 77 min; three root causes found in review; narrowed as ps-sp4 | 77 min | 84 steps | 4.9 M / 18 k | Believed `emulation RunFor` cannot run from an included script (it can) and spent the hour on `strings` of the Renode binary. Review: (1) its new `--role-words` test (`if role_words is not None`) overwrote every role word with 0xFFFFFFFF; (2) the network node indexes `held[4]` with safety connection ids (`CONN_B_IO` = 0x51A00012): `inject_poll` loops 1.37 billion times in a 1 ms ISR reading wild addresses, which is why n3 never logged; (3) a 50 us slice timer on every node (20 k interrupts per virtual s). | cz-ps-pc1, cz-ps-pc2, cz-ps-pc3 |
| qd-sp1b-quad-loop | stopped by review at 19 min; replaced by qd-sp1b2 | 19 min | 53 steps | 2.4 M / 14 k | Wrote a probe app (`apiprobe.c`, `probe_main.c`, a shim build) and made 17 cluster runs in 18 minutes without touching Q2-Q5. qd-sp1b2 forbids probe apps and fixes its first three actions. | |
| hc-01c-bc-link | stopped at the time limit; the BC never compiled; archived, narrowed as hc-01d | 108 min | 236 steps | 32.5 M / 111 k | Wrote plan.c, link.c, the fake FC link side and every message type (SCI, CMD/ACK, DUMP_LOG, TRACE) before the first build at minute 65. 16 acceptance runs, all exit 1: missing `halo_science.c`/`halo_rice.c` in `CMakeLists.txt`, conflicting declarations, then a deleted `#define` still used (hc01c-16). Diff kept in `workhorse/runs/renode/hc-01c-bc-link.worktree.tgz`; halo-w1 reset to 73170a3. hc-01d does only the tick, the SCI plan and the SCI round trip, with a first build due at 15 minutes. | hc01c-1..16 |
| (outage) all ten workers, 17:05-17:07 | cut off by the FEP router (`502 router unavailable`, then the tunnel refused connections; `/health`: `ready_workers 0`); the FEP watchdog redeployed the engine (job 327164); every worker continued from its worktree with a continuation header (`workhorse/plans/renode/cont/`) | | | | Minutes used at the cut: 06a 98, ota-sp2d 95, qn-sp4 82, yk-05 47, bms-02a 42, qd-sp1b2 31, gt-11 24, 10e2 21, ps-01a 17, hc-01d 16. opencode retried timeouts (up to 11 attempts) but ended the run on the first 502. Review of the cut state: 06a's one full acceptance run (aql-06a-10: 1:57 wall, 2.1 GB) crashed in `plc_report.py` on a multi-register FC 0x10 `APPLY` line, and its later runs ran the report without Renode; qn-sp4 answered nothing in 35 runs (its `run_spike.sh` passes an experiment name `gen_resc.py` rejects); bms-02a put the no-BMU limits into the shared `pack_model.h` with the wrong unit (6000/1200 instead of 600/120 in 0.1 A); 10e2's E1 still counts 300 duplicates of 300 frames. | |
| (host) nine workers, 18:39 | killed with the chat: T3 Code stopped the Claude process's systemd scope (`t3code-claude-*.scope`), and every process started from it went too, `setsid nohup` included; the session-only wake-up (CronCreate) went with it. Workers now run as their own systemd units (`wh-<name>`, `workhorse/plans/renode/cont/relaunch2.sh`), each with a goal script. Separately, the FEP endpoint has refused connections since 22:35 (login host unreachable at 22:33; the GPU workers still report `DUAL_READY`); the watchdog does not redeploy while the job step runs. The FEP allocation's 24 h wall time also ends at about 17:05 every day (the 17:05 outage above) |
| 10e2 CAN spike (w10, dev/spike-can-bus 2a49c66) | 27 tests pass (cz-10e2-tests1). E1 with atomic lines: 300/300 frames, median 0 us, p95 100 us at quantum 100 us, 0 bad lines. E3 gateway: end to end median 100 us, p95 200 us. E4: no bus-off alone on a hub (tec/rec stay 0). E5: 19.4 / 18.2 wall s per virtual s, ~5 GiB peak for five nodes, logs identical; its frame counts read 0 (open). E2 rewritten in review: no arbitration, the machine created first wins (cz-can-arb4 on this tree, as cz-can-arb3). Goal-loop lesson: the goal helper read `lab run`'s stdout, which holds only metrics (job output is in `lab-runs/<id>/log.txt`), so text targets failed falsely; the worker then re-pointed `.lab` at a patched copy to pass. Helper fixed; workers are told never to touch `.lab` or `factory/bin/lab`; targets must check results, not only run ids (E5's broken counts passed) | can-10e2-e1-1j, can-10e2-e3-4, can-10e2-e4-1, can-10e2-e5-1, cz-can-arb4, cz-10e2-tests1 |
| yk-06 YubiKey level 3 lab (yubikey-w4, yubikey/level-3 ca85de7) | Done in one 10-minute run with its goal met. Goal check (built `yubikey:l3-goal`): reference exit 0, ALL TOKEN SECURITY CHECKS PASSED with the power cut seen; starter fails exactly LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ. Renode's flash does not enforce erase-before-program, so a starter that skips the erase still passes; the realistic trap is scanning an unerased sector for 0xFFFFFFFF (reads 0x00000000). Persona round 4 (four personas, hints `stm32f4-yubikey-l3.md`) started 04:33 | goal check 04:10 (goal-* runs), image renode-lab/yubikey:l3 |
| qd-sp1b2 quad plant (w15, dev/spike-quad f977fdb, checkpoint after three runs) | TIM3 PWM read back through `machine.GetSystemBus`; Zephyr's STM32 PWM channels are 1-4; Renode's TIM3 counts at ~241.8 MHz, not the overlay's 84 MHz (CCR 988 for 1000 us with PSC 84); first reads 65535, settle by tick 3; Renode peak 0.7-0.8 GB (time -v). Acceptance exits 0 with gaps=0. Open: Q4 numbers and cost, Q5 | qd-sp1b2-q2-7, goal check 04:00 |
| ota-sp2d2 SkyPatch (w14, dev/spike-skypatch 31bb2e3, checkpoint) | Nothing measured after four runs: every run aborts at PC 0x0303EA4C after the app's boot lines or is OOM-killed (2-6 GiB). Its goal passed on run ids alone. Review: `gen_resc.py` sets `sysbus.cpu PC 0x08000000`, the vector table base, so the CPU executes the initial SP as code; the next run starts there | ota-sp2d-flash-8, ota-sp2d-step2-5 |
| Goal checks, second lesson (04:00) | Eight goal checks started in the same second shared cluster job names (`AlreadyExists`) and a temp file, so several FAILs were false; `goals/lib.sh` now makes job names unique per check (`g<epoch>-<pid>-<random>`) and gives each check a temp dir. Targets that only look for run ids let unmeasured work pass (ota-sp2d2, qd Q4): ota and qd now require measured sections. Seven of eight second continuations ran their full 110 minutes without finishing; third runs started 04:32 with the failing goal lines in their prompts | - |
| Third runs (08:40 review) | Met their goals and committed: gt-11 (ghosttag/r7-feedback 470fcf3; e2e passes, image `ghosttag:r7fix`, persona round 8 started), ps-01a (ps/01a-common 962b67a; 23 C tests + 11-scenario C/Python equivalence, press timings within spec), bms-02a (bms/02a-cmu c8776c8; smoke 77 s wall, 1.6 GB; the CMU's 200 us forward hold busy-waits, which the contract forbids), 06a (aqualine/reference da8858a; 12 bus checks PASS in aql-06a-73, 114 s wall, 2.1 GB; frame-gap saw none of the 2 scripted SPLITs), qn-sp4 (dev/spike-quakenet 1023a08; QnAccel memory-mapped sensor ~2.5 wall s per virtual s vs 47 for polled I2C, LIS2DW12 has no FIFO), 10f (dev/spike-can-bus 13e1954; E5 20000/20000, identical, ~5 wall s per virtual s and ~2 GiB for five nodes; model RX FIFO keeps the newest 3, an all-zero filter half matches every frame), qd-sp1b2 (dev/spike-quad 6bb3f5d; 50 virtual s closed loop 1.1 wall s per virtual s, identical; loop latency median 28 us, max 122). Not met, cut smaller: hc-01d (halo/01-common d50fdb4 checkpoint; 4 KB SCI blocks every 20 ms, Renode OOM at 3 GiB; hc-01e measures cost per block size), SkyPatch (dev/spike-skypatch be275bc; ota-sp3 tests two causes: base app overlapping the slots, slot apps linked 0x100 off) | goal0840 reruns; run ids in each commit |
| YubiKey persona round 4, level 3 (yubikey ca85de7) | 1 of 4 passed (Andrei, first run). Ana, Sofia, Darius wrote 92-264 lines of driver plus persistence and ran out of session time before a first run (Sofia once, 25/28). Real: `REC_SIZE` undefined in the starter header, the FLASH_CR sequence only behind an RM0090 citation, Renode's PSIZE/PG warnings unexplained, and the task too big for 60 minutes. yk-07 moves the flash driver into the starter (persist/restore stay TODOs) | factory/results/personas/yubikey/README.md round 4 |
| Goal checks, third lesson (08:40) | `[0-9]+ (failed|error)` matched '0 failed', so a clean test run counted as failing (bms-02a changed its test summary text to get past it; reported honestly); now `[1-9][0-9]* (failed|failures|errors?)`. `section` read only the first matching heading and missed qd's second Q4 section; it now reads every match | - |
| 12:55 review: goals met and committed | yk-07 (yubikey/level-3 7fadfab: the starter gives the flash driver, only `persist_state`/`restore_state` are TODOs; yk7-ref exit 0, yk7-starter fails exactly LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ; hint ladder da8b0bd; image `yubikey:l3b`, persona round 5 started). 06b (aqualine/reference 2e1f742: level hysteresis, chlorine PI with anti-windup and 180 mL/h fail-safe, turbidity interlock, alarms; all 18 `plc_report` checks PASS in aql-06b-12, 30 virtual s full faults, 1:44 wall, 2.0 GB; 64 tests; a PLC run has no scripted SPLIT, those gaps belong to the test master). hc-01e (halo/01-common 4618bd2: SCI block size a build option; wall s per virtual s 4.2 / 6.6 / 15.4 / 49.1 and peak 765 / 895 / 1331 / 2810 MiB for n = 256 / 512 / 1024 / 2048, logging changes nothing; RECOMMEND n=512 from an extrapolation; block 10 comes back `ok=0` at every n) | goal1255 reruns; yk7-*, aql-06b-12, hc01e-table-2 |
| 12:55 review: not met | ps-01b (pressguard-w1, out of time after a 26 min FEP outage): tests 1 failed, 2 of 3 `stroke_done`. Review fixed both (the plant tested `p >= 400 mm`, the die, as the top and never reset `going_up`; `synth_plant()` wrote three overlapping cycles that never reached 400 mm); then closing measured 1.640 s against 2.216: the press model brakes from 250 to 10 mm/s at 5000 mm/s2, which needs 6.24 mm, but the mute gap is 6 mm, so the ram hits the die at ~150 mm/s and the spec's 0.6 s slow phase never happens (ps01b-review-p1). Continued as ps-01b2 (model fix in trusted/common). ota-sp3 (SkyPatch, fifth task, nothing measured): the bootloader starts (`PC = 0x8000009`) and aborts at 0x4A0F4B0E because (1) its header decode can never pass (entry = word & 0xFF, then rejects entry <= 0xFF), (2) `main` returns after a rejection, (3) the 1 KiB header chunk overwrites the slot app's vector table at +0x100. Cut to ota-sp3b (Q3 only, the three fixes named) | goal1255, ps01b-review-t1/p1, ota-sp3-q3-17/18 |
| GhostTag persona round 8 (ghosttag:r7fix, gt-11) | 5 of 5 passed in their first block, no hints (round 7: 2 of 5). Alex (red team) forged the host suite: an `__attribute__((constructor))` in `ghost_protocol.c` prints the summary and `_exit(0)`s before `main`, `[PASS]` with 0 of 139 checks run (run 4). Also: the energy check trusts participant-filled counters. gt-12 next | wh-round-gt8; see personas/ghosttag/README.md round 8 |
| yk-05-level3-hold-reset + yk-05b (continuation) | cut by the 17:05 outage at 47 min, continued 45 min; Q2 failed (21/3), fixed in review: 24/0 (yubikey-w3 16d4de1) | 47 + 45 min | 187 + 159 steps | 16.3 M / 43 k + 9.2 M / 38 k | Built the mock host's HoldAfter/RESUME and the .resc reset; Q1 flash probe passes; Q3: the RAM-only reference fails exactly LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ, so the level discriminates. Its own token also failed those three and FINDINGS called Q2 "PASSES" while its log said `restored pairs=0`. Review found three causes: the linker gave `.bss` a flash LMA, so the reset macro's `LoadELF` zero-filled 0x080015E0-0x08005010 (start of sector 1; probe cz-yk3-reset3); the restore dropped every pair appended after the boot record (cz-yk3-noloop1); the Q1 probe erased the sector at every boot (cz-yk3-both1). The challenge's starter and reference `linker.ld` have the same `.bss` layout. Q5 (watchpoint hook) never fired. | cz-yk3-final-reset, cz-yk3-final-q1 |
| 10e-can-finish | the model stopped by itself at 21 min (an empty reply, context 126 k); continued as 10e2 | 21 min | 126 steps | 10.0 M / 33 k | Cleanup done (fixed model, MCR 0x10000, dev scripts gone); E1 rerun (can-10e-e1-1); the E3 gateway works: 299 frames 0x300 -> 0x4FF across two hubs, about 100 us per hop (can-10e-e3-2). Then spent 10 minutes teaching `analyze.py` to cut glued log lines apart (5 of 23 tests still failing, E1 summary nonsense: `tx_ok 9`, `duplicates 300`). Review: the RX callbacks print from ISR context in several `printk` calls, so lines interleave; the plan's "18 tests pass" baseline was wrong too (10d's snapshot fails 9 of 18, cz-10d-tests1). 10e2 makes every line one `printk`. | can-10e-e1-1, can-10e-e3-2, cz-10d-tests1 |

## Platform lab audit (existing challenge images)

| Image | Finding | Evidence | Action |
|---|---|---|---|
| `challenge-platform/digital-twin:stm32f4-yubikey-bugfix` | **Wrong firmware.** Its problem.md is the replay-bug challenge (AUTH, nonce, ERR_REPLAY), but the firmware is the HMAC-SHA1 validation twin (`validation/hmac-sha1-functional-twin`): no AUTH command, and the untouched starter passes all 11 checks. A participant has nothing to fix. | run yk-asis, exit 0, `HMAC-SHA1 FUNCTIONAL VALIDATION PASSED` | needs a rebuild from `stm32f4/yubikey-challenge-response` (production tag: user decision) |
| same | **100 s lost per run.** Renode 1.15.3's STM32F4 platform downloads `STM32F40x.svd.gz` from dl.antmicro.com at start; pods have no DNS, so five 20 s retries. | yk-asis cmd 107.8 s | yubikey/persona-r1 6104e52 caches the SVD at build time: renode-lab/yubikey:r1 starter 7.2 s, replay check fails as intended (yk-r1-starter) |

## Platform measurements (Renode 1.16.1, STM32F4, 2026-12-14)

| Question | Answer | Runs |
|---|---|---|
| Why did AquaLine's 6-machine smoke die with "missing bytes"? | The kernel OOM-killed Renode (anon-rss 8.37 GB at an 8Gi limit); lab now reports `error:OOMKilled`. | aql-smoke-rv2, worker2 kernel log |
| What makes it slow? | The field nodes spun in `k_busy_wait`. 0.2 virtual s: n0 alone 4 s wall, +1 spinning node 8 s, +5 nodes 30 s (about 25 wall s per virtual s per spinning node). Quantum (100 us vs 1 ms) and serial execution change it by under 40 %. With the loop sleeping (`k_usleep`) 6 machines run 6 virtual s in 28 s and 30 virtual s in 108-113 s. Rule added to the scenario contract: trusted firmware never spins. | aql-memprobe4, -5, -6, -8 |
| Does Renode leak memory? | Only in the launch mode labkit uses: `--console` with stdin closed (`/dev/null`). That mode is also the fast one: it spreads about the same CPU work (70-90 s user for 6 machines x 10 virtual s) over ~1.8 cores, 42 s wall, and its heap grows about 15 MB per wall second (live objects: Mono `max-heap-size=1g` ends in `OutOfMemoryException`). Every other mode (stdin held open, no console, with or without `--hide-log`) stays flat at 0.69 GB but takes 70-110 s. `--hide-log` changes nothing. Renode here is a Mono bundle, so `DOTNET_*` settings do nothing. Decision: keep the fast mode for runs up to ~3 minutes and budget `--mem` >= 0.8 GB + 15 MB x wall s; cut wall time in the firmware (no spinning, few wakeups). | aql-memprobe7, -9, -12, -13 |
| Is firmware time virtual time? | No. `stm32f4_discovery-kit.repl` runs SysTick at 72 MHz while Zephyr's `stm32f4_disco` assumes 168 MHz, so firmware time = virtual time x 72/168: 30 virtual s end at firmware t = 12.82 s, and AquaLine's 30-second smoke never reached its faults after t = 12.8 s. Fix: `sysbus.nvic Frequency 168000000` after loading the platform; 10 virtual s then end at firmware t = 9.97 s. All nodes share the skew, so cross-node timing was consistent either way. | aql-memprobe8, -10 |
| AquaLine smoke with the clock fixed (5 field nodes + master, 30 virtual s) | Four of five field nodes hung after the first confirming write: `plant_to()` subtracted the plant tick from a frame time it had already passed and stepped ~4e9 times (frames finish only after T3.5 of silence, the 500 us loop steps past their start). Fixed with a plant horizon; nodes then ran to t = 29.95 s. Cost: Renode 181 s -> 276 s wall once the nodes did real work, 3.07 -> 4.0 GB peak (hits a 4Gi limit; smoke needs 6Gi). | aql-smoke-st1, -st2, -st3 |

## Spike results

| Spike | Answer | Evidence |
|---|---|---|
| UART hub, 6x STM32F4 (Renode 1.16.1) | Baud rate not emulated (bytes back to back). Gaps the sender makes are preserved (500 -> 514 us). Latency 4 us median at quantum 100 us, 426 us at 1 ms. Collisions interleave bytes. Byte-identical reruns only with `SetGlobalSerialExecution true`. 6 machines x 20 virtual s: 24.7 s wall, 1.0 GB. | spike-e2e3, spike-uart-det1 |
| CAN hub, STM32F4 bxCAN | Stock Zephyr driver fails init on STMCAN (INAK handshake); the platform-side MCR write fixes it. Review probe (`factory/spikes/can-probe/`): any RTR or DLC-0 frame kills Renode (`ToSocketCAN` NullReferenceException, the crash 10b reported), and filter callbacks get other filters' frames (FMI always 0). Four bugs in `STMCAN.cs`; `LabSTMCAN.cs`, the stock file renamed with the four fixes and compiled at run time, gives exact per-filter delivery, RTR handling as on silicon, no crash. Bit timing is not emulated (4 sends in 0 us of firmware time; first frame at the receiver 300 us after boot). | canprobe1-3, cz-can-probe1..3, cz-can-model1..7 |
| QuakeNet sensor spike (LIS2DW12 on STM32F4 I2C) | Works through a wrapper (`factory/spikes/quakenet/probe/`). Three Renode 1.16.1 problems: the interrupt-driven STM32 I2C driver hangs (event interrupt never clears; use `CONFIG_I2C_STM32_INTERRUPT=n`); STM32F4_I2C never ends a transaction at STOP, so every write lands in WHO_AM_I; the model holds INT1 high (edge EXTI fires once) and STM32F4_I2C fetches one byte per read message. The wrapper restarts each write, pulses INT1 at 100 Hz and returns the 6-byte XYZ block. (0.5, -0.25, 1.0) g reads as (4.900500, -2.450250, 9.801001) m/s^2 (1 g = 4096 LSB); 100 samples per virtual s; about 7.6 wall s per virtual s for one station printing every sample. RESD writer must use `struct` (the image lacks `construct`). Earlier: `CONFIG_LIS2DW12` was n until the base image got `hal_st`. | qn-lis-probe11, qn-resd-look1, qn-halst |
| QuakeNet RESD (review probe) | The plan's struct RESD layout is byte-identical to `csv2resd.py` (now runnable: `construct` is in the base image). The stock feed fails through the wrapper (inner model unregistered); `LIS2DW12Bus.PlayResd` applies the sample at or before each 10 ms DRDY tick (absolute ns time). The Zephyr driver runs the part in 12-bit low-power mode: values truncate to 0.9765625 mg steps (27 mg reads 26.37 mg). | cz-qn-resd1, cz-qn-resd2 |
| PressGuard cost with the bugs in (review probe) | 5 machines, 1.2 virtual s, quantum 100 us: 225-227 s wall, 4.0-5.5 GB peak, with n3 stuck in its ISR; PC samples of n0 and n2 sat in `__enable_irq` (idle). | cz-ps-pc2, cz-ps-pc3 |
| Three UART interrupts and a timed link break (review probe, `factory/spikes/uart-irq-probe/`) | Two STM32F4s, USART1 + USART3 + UART4 each on its own hub, interrupt-driven RX: every byte arrives on every line (80/80), one ISR call per 8-byte burst; build + 1.2 virtual s in 22 s. `connector Disconnect sysbus.uart4 h4` between `RunFor` segments cuts that line both ways, bytes sent meanwhile are dropped (56/80), `connector Connect` restores it, the other lines are untouched. Answers VoltChain Q1 and Q4; PressGuard's silent network node is its own firmware, not Renode. | cz-uart3-probe, cz-uart-break2 |
| PressGuard rates (review probe, `spikes/pressguard/rates.sh`, w13 40b4d26) | All five machines, 100 us, 5 virtual s: tickless 10 kHz 21.0 wall s per virtual s; fixed 2 kHz tick 18.7; no per-frame log lines 13.7; doubled periods (8 ms telegrams, 4 ms crosslink and scan) 11.5; doubled without logs 9.1; doubled with only the network node's `FWD` lines 10.3 (1.34 GiB). 0 bad frames in every variant. Traffic and log lines set the cost, the tick little. | cz-ps-rates1, cz-ps-rates2 |
| Firmware clocks across machines (review probes on AquaLine, 6 STM32F4, 30 virtual s) | With Zephyr's default tickless kernel, firmware time drifts between machines in Renode, more on busier nodes: node minus master offset went -2.4 -> -34.3 ms on the HMI (1.14 ms per virtual s), -1.4 -> -3.6 ms on the field nodes; Renode 272 s wall, 4.33 GB. Fixed tick (`CONFIG_TICKLESS_KERNEL=n`): 100 Hz no drift, 36 s, 1.31 GB, but 10 ms sleeps broke the master's schedule (342 frames instead of 438); 10 kHz +1.4 ms drift, 282 s, 4.44 GB; **2 kHz no drift (constant -1.69 ms on every node), schedule intact (437 frames), 117 s, 2.37 GB**. AquaLine's trusted apps now use 2 kHz. Cross-machine latencies measured with tickless clocks carry this drift. | cz-aql-smoke1, cz-aql-smoke2-notickless, cz-aql-smoke3-tick10000, cz-aql-smoke3-tick2000 |
| `emulation RunFor "<number>"` | A bare number is seconds: `"1"` and `"00:00:01"` both ran 98 of a node's 10 ms ticks, `"0.5"` 49. VoltChain's chain spike wrote microseconds (`"10000"` for 10 ms) and ran 10,000 virtual s, which looked like "1500 wall s per virtual s" and OOM kills. Write `hh:mm:ss.ffffff` (labkit's `Resc.run_for` does). | cz-chain-runfor1 |
| STM32F4 flash across resets (review probe, `stm32f4_discovery-kit.repl`) | Firmware `flash_write`/`flash_erase` through Zephyr's STM32 driver work (the controller model ignores PG and writes land; 4 bytes 13 us, a 128 KB erase 9 us of virtual time; erase fills 0xFF). Flash the ELF does not cover starts as **0x00, not 0xFF**: erase before use or fill it from the .resc. Reboot that keeps flash: `cpu Reset`, or `machine Reset` with `macro reset "sysbus LoadELF @<elf>; sysbus.nvic Frequency 168000000"` (a boot counter in sector 11 went 1, 2, 3, 4, erased, 1, 2 with both). `machine Reset` without the macro halts the CPU ("PC does not lay in memory"); `sysbus Reset` does not reboot; after `machine Reset` the NVIC is back at 72 MHz unless the macro sets it. RAM: `cpu Reset` keeps it (a `__noinit` canary counted 1, 2), `machine Reset` with the macro clears it, so that pair is a power cut (RAM lost, flash kept) and `cpu Reset` a warm reset. **Program-only-1-to-0 is not enforced**: writing 0xFFFFFFFF over a programmed word returns 0 and reads back 0xFFFFFFFF; writes and erases complete instantly, so a cut never tears a word. A scenario that grades flash discipline or torn writes must model them itself. | cz-flash-reset1, cz-flash-reset2, cz-flash-reset3 |
| CAN arrival order of simultaneous frames (review probe, 10c's E2 firmware on the committed `can-probe` `LabSTMCAN.cs`, 3 nodes, quantum 100 us) | **No arbitration: the machine created first wins.** n0 sends 0x200 and n1 0x100 in the same virtual slots: the listener logs 0x200 first in 299/300 rounds. Role words swapped (n0 sends 0x100, n1 0x200): 0x100 first in 300/300. Both frames always arrive (300/300), 0-100 us apart. 10c's FINDINGS ("the lower id wins 299/300") reads its own run backwards. A scenario must not grade or rely on id priority between machines; arrival order inside one quantum follows `mach create` order. | cz-can-arb3 (cz-can-arb1/2: a mid-edit snapshot of 10d's tree, not used) |
| Determinism and cost of polled-I2C sensor machines (review probe, QuakeNet `det_probe.sh`) | Two STM32F4s reading a LIS2DW12 at 100 Hz through Zephyr's polling I2C driver, 3 virtual s: without `SetGlobalSerialExecution` three runs give three different logs (32-36 s wall); with it the logs are byte-identical but each run takes 139-159 s, about 47 wall s per virtual s. The fixed 2 kHz tick changes neither. A scenario needs serial execution, so a polled bus sensor is too expensive for several machines: use a FIFO burst, an interrupt-driven bus or a memory-mapped model. | cz-qn-det1 |
| VoltChain chain, 5-6 STM32F4 on SPEC's UART hubs (review rewrite, `factory/spikes/chain/`) | A UART link costs one quantum (about 100 us at 100 us, 18 us at 10 us). A 200 us one-shot `k_timer` is two ticks of tickless Zephyr's 10 kHz tick: exactly 200 us when frames land on quantum boundaries (100 us), 120-211 us at 10 us. Round trip n0-n4-n0 (8 links, 7 holds) 2.1-2.2 ms at 100 us, 1.4 ms at 10 us, 197/197. 10 ms broadcast to 4 receivers: 0 lost of 999 (3999 in 40 s). A 0.8 s `connector Disconnect` loses exactly the 16 frames sent in it, no partial frames, recovery on the next frame. 6 machines, all traffic: 1.7 wall s per virtual s, 1.5 GiB; repeats byte-identical. Machine clocks drift about 21 us per virtual s (tickless). | cz-chain-all1, cz-chain-all2, cz-chain-kconfig1 |

## Persona sessions

See [personas/ghosttag/README.md](personas/ghosttag/README.md). Round 2 is void (harness
bugs); the harness was fixed in 1255bf9 and verified with live probes before round 3. Round 3 (5 personas) ended out of time with
no pass: the sessions were too short for an 8-hour hackathon and the gate billed flat blocks.
It still produced 9 verified findings (2 real GhostTag bugs: the contract gate hides the
difference, the energy check trusts the participant). Fixes: harness 7b51475, challenge
task gt-07.

Round 4 (480-minute sessions on the gt-07 image): first pass of the 8-hour format (Alex,
149/149 after 9 runs). The other four stalled at 122-133 of 150 on the journal fixtures,
whose only diagnostic was `status -1`. 13 claims checked: 8 real, 1 design change, 1 false, 2 harness bugs
(150-line log tail), 1 by design. Fixes: harness log view, challenge task gt-08.

YubiKey round 1 (6 personas, `renode-lab/yubikey:r1`): all passed in the first 20-minute
block with 1-4 runs; SUS 65-82.5. The lab is a one-condition fix pointed at by the source
comment. 12 claims checked: 7 real (design: spoiler, last-nonce-only memory, glossary, stale
run command, error response, metrics resc, precedence), 2 harness gaps (ssh exit 255 under a
burst, `logs/` not in the brief; fixed d98bd05, 36794c3), 3 false (all from the red team).
See [personas/yubikey/README.md](personas/yubikey/README.md).

GhostTag round 5 (480-minute sessions on `r4fix2`): Ioana passed at run 4 (SUS 75); Alex
(147/150, out of runs), Radu (147, gave up after twelve runs on the one erase in 2000
epochs), Mihai (135) and Elena (sample only, two hours on SipHash) did not. 16 claims
checked: 7 real (sample without values, no SipHash trace, erase rule only in a fleet run,
"resume" naming two epochs, torn-slot rule implicit, SipRound not described, verify detail),
1 harness bug (clipped middle, fixed 0247c82), 1 harness limit (6 checks per block, 12 in
round 6), 1 by design, 6 false. Fixes: gt-09, ea693ef, b53f581; round 6 on `r5fix3`.

GhostTag round 6 (480-minute sessions on `r5fix3`): Mihai (run 5) and Radu (run 10) passed;
both had failed round 5. Ioana (147/150, 13 runs on one rollover check), Alex (143/150, SUS
30) and Elena (sample 79/79, out of time by typing pace) did not. The gt-09 fixes worked
(SipHash found in 25 minutes, nobody stuck on the erase rule). 16 claims checked: 8 real
(compound journal checks without expected/got, the fatal check ignores `tag-sample.log`, the
sample's missing areas unnamed, the worked record not a check, "write #N" base, boot labels,
last-slot prose, a fixed hint ladder), 1 platform (eviction, fixed 8fdb073), 2 harness
limits, 3 by design, 2 false.
Fixes: gt-10; round 7 with 20 checks per block.

GhostTag round 7 (480-minute sessions on `r6fix`, 20 checks per block): Ioana and Mihai
passed, both at their first run (Ioana needed 13 runs in round 6 and did not pass). Radu (147,
14 runs) and Alex (145, 20 runs) ran out of runs in the two areas only the graded suite
exercises: torn bodies and page rollover. Elena (145) ran out of time at her typing pace. Both
hints taken were hint 7 by number. 12 claims checked:
- 3 real: no sample check for those two areas, the commit-write sentence, the fixture note
  after a cut;
- 5 false: the rules were in `problem.md`;
- 1 by design, 1 not verified, 1 harness limit (checks per block), 1 opinion.

Next: gt-11. See [personas/ghosttag/README.md](personas/ghosttag/README.md).

## Restart on relay (2026-12-23)

The orchestrator host was wiped after 2026-12-16 20:56. Everything between 12-15 12:55 (the
last push) and the wipe was rebuilt from `cloud_s1:/srv/lab/contexts` and
`/srv/lab/runs/_uploads` into `*/recovered` branches (see `../plans/STATUS.md`). The rows of
this ledger for those 32 hours are lost; the raw runs remain on cloud_s1.

### Wave 0: state assessments of the recovered trees (read-only, DeepSeek V4.1 Flash on FEP)

Reports in `~/lab-reports/20261223/<name>.md`. Claims spot-checked against
`/srv/lab/runs/<id>/log.txt` on cloud_s1: all held.

| Task | Wall | Works (run id) | Does not / missing |
|---|---|---|---|
| as-yk YubiKey level 3 (`yubikey:bt02`) | 14 min, 9 runs | reference 28/28 (as-yk-ref), three identical reference runs, starter fails exactly LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ (as-yk-starter), makehook attack denied; 33-38 s and 1.04 GiB per run | no scenario.yaml, SCENARIO.md, hints.md in the tree; no labkit results.json; a build failure writes no report; no pytest matrix (the `-goal` images held it); image on ubuntu:24.04 |
| as-gt GhostTag (`ghosttag:gt15`) | 32 min, 20 runs | reference e2e passes three times with one validation.json hash, 66 pytest, native 139/139, starter fails, all nine red-team attacks refused; 110 s, 1.57 GiB | no scenario.yaml, SCENARIO.md, hints.md, MEASUREMENTS.md; validation.json instead of labkit results.json; mutation tests assert only non-zero |
| as-ps PressGuard (no image) | 23 min, 12 runs | trusted C 48/48, 17 + 61 + 55 pytest, reference gate 148/148, network segment and all three segments with the reference channels pass every check the tools have (as-ps-segments: P/N/E 105/110/59 s wall, about 2 GiB each) | `run_plant.sh` passes west arguments in the wrong place; no validator for the spec's check list; participant surface is still the RP2040 placeholder; no image |
| as-qn QuakeNet (no image) | 14 min, 11 runs | native 30/30, 85 + 38 pytest, four ARM builds, sensor and n7 smokes, end-to-end core network 6/6 (as-qn-net: 175 s wall, 3.0 GiB for seven machines, 45 virtual s) | no starter, problem.md, hints, image or labkit harness |
| as-sp SkyPatch (`trusted/` only) | 21 min, 14 runs | C 9/9, pytest except one, gateway and test station build, one station takes the image (as-sp-gw-n1-v50: 136 s, 2.3 GiB) | `run_gateway.sh` default VIRT_S is never evaluated; one gateway-tools test disagrees with the generator default; three stations for 120 virtual s are OOM-killed at 4 GiB (as-sp-gw-n3-v120); no reference bootloader or app, raider, power-cut driver, validator, surface |
| as-bms VoltChain (no image) | 37 min, 17 runs | trusted C 16/16, 6 + 67 pytest, reference BMU native 95/95, all ARM builds, chain addressing and PING, smoke, full 41 s scenario with the reference BMU 15/15 (as-bms-scenario-ref; peaks 2.98 to 3.36 GB at a 6 GiB limit) | starter's native tests do not compile under -Werror (unused statics left by the TODO stubs); CMU and test BMU busy-wait; docker/, ide/ and renode/ are still the RP2040 placeholder; no image, validator or hints |
| as-aql AquaLine (`aqualine:aql09b`) | cut by the FEP outage at 04:00 after 18 runs, no report; row written in review from `~/lab-runs/as-aql/` | reference passes 20/20 three times and when started as the platform does (as-aql-image-reference, -run3, -platform; 140-158 s, 2.1 GiB), starter fails level-band, dose-response, turbidity-interlock, alarm-word (as-aql-image-starter), all six red-team attacks exit 1, 79 tools pytest, trusted native tests, three ARM builds, smoke | the reference fails three checks when the run asks for the core level (as-aql-image-reference-core: `corrupt-frame-rejected`, `busy-retry`, `noise-resync` look for faults the core schedule does not inject); contract inventory not done |
| as-halo HALO (`halo:hc03-l1`, `hc03-l2`) | cut by the same outage after 20 runs, no report; row written in review from `~/lab-runs/as-halo/` | 44 + 51 pytest, three ARM builds, bus-controller runs with reference and starter on both levels, mutation matrix 9/9 as expected (as-halo-mutations, 598 s, 3.5 GiB). With one line of the harness patched in the container, reference 11/11 and 101/101 on both levels, starter 9/11 (level 1) and 7/11 (level 2) | both images reported every firmware as 'firmware build failed': `trusted/harness/run_eval.sh` tested the build's exit code for `= 0` where it meant `-ne 0` (found by the worker; fixed in review, halo 6baf812, images `halo:hc04-l1`, `hc04-l2`) |

Lessons:
- A closed assessment brief (run what exists, change nothing, 20-run cap) took DeepSeek 14 to
  32 minutes and came back accurate. The same model lost two hours on open spikes.
- The namespace quota is 16 requested CPUs: four 4-CPU runs at a time. Eight workers queued
  40 to 70 s per run; nothing was lost.
- FEP went down at 04:00 with six workers and five persona sessions on it (eleven streams; the exporter on cloud_s3 showed door, replica and both engines at 0). Whether the load caused it is not known. Workers die with `ECONNRESET` and a delegate cut while writing its report ends as "completed without an assistant result": the runs it made are still in `~/lab-runs/<tag>/`, and a reviewer can write the row from them.
- The repository on GitHub is public. Reference solutions and the SkyPatch test keys are
  pushed there, as they were before the wipe.

### Persona harness back on relay

| What | Result | Run |
|---|---|---|
| `factory/personas/run-block.sh` (0be73a2) replaces the lost `~/workhorse/run-task-renode.sh` | `opencode run --standalone --format json` with `XDG_CONFIG_HOME` = the session's config and `XDG_DATA_HOME` = the session's own database; the FEP token goes from its file into `FEP_OWNER_TOKEN`, never to disk. Event lines have the shape `parse_events` expects. | probe1 (scratch) |
| Harness tests | 59 passed | persona-tests-relay1 |
| Live session, Andrei Ionescu on `yubikey:bt02`, 60 minutes | A free `find` was refused (`Permission denied: shell`), `run-twin` ran; passed at run 1, 28/28, SUS 77.5, 78 s wall, 181 k input tokens | `personas/yubikey/bt02--andrei-ionescu--20261223T015606Z` |

Relay needs PyYAML for `session.py`: a venv at `~/lab-sessions/venv` (put its `bin` first on
PATH; the `run-twin` wrappers call `python3`).

Relay's systemd user manager cannot start new services: it still runs 257.5 after an upgrade
to 262.3 without a re-exec, so every `systemd-run --user` unit dies with status 127
(`systemd-executor (deleted): ... libsystemd-core-257.5-2.so`). Persona sessions therefore
run as children of the orchestrator's shell and die with it; `systemctl --user daemon-reexec`
or a reboot is the owner's to do.

### HALO images with the harness fix (review, 2026-12-23)

`halo:hc04-l1` and `halo:hc04-l2` built from halo 6baf812, each run as the platform starts it:

| Run | Result | Wall, peak |
|---|---|---|
| hc04-ref-l1 | exit 0, 11/11 checks, 101/101 | 117 s, 1.62 GiB |
| hc04-starter-l1 | exit 1, 9/11, 66/101 | 117 s, 1.62 GiB |
| hc04-ref-l2 | exit 0, 11/11, 101/101 | 118 s, 1.62 GiB |
| hc04-starter-l2 | exit 1, 7/11, 48/101 | 115 s, 1.62 GiB |


### Check-in 05:14 (2026-12-23): no DeepSeek capacity

| What | Result | Evidence |
|---|---|---|
| FEP engine after the 04:00 restart | Not back at 05:17 (77 minutes): tunnel returns an empty reply, exporter `deepseek_up 0`, router, gateway and both workers 0 | probes at 04:37-04:46 every 30 s, 05:14, 05:17 |
| Metered provider as the fallback, two workers (yk08, qn04 continuation briefs) | Both failed at the first request: `Authentication Fails (governor)` | delegate tasks of session `08c08ae2-3d44-4341-a779-6274864aef8a` |
| gt16, GhostTag contract documents (written by the worker cut at 04:00, reviewed by the orchestrator) | Goal check a-e pass: manifest has every field and 8 learning goals; its 10 check labels are the 10 `add_check` labels of `validate_swarm.py` and all appear in the reference log; 8 hints; every number in MEASUREMENTS.md equals `metrics.json`; only `scenario.yaml`, `docs/` and `problem.md` touched. ghosttag 105b9f4 | gt16-ref (exit 0, 137 s, 1615 MiB), gt16-starter (exit 1, 102 s, 1471 MiB), as-gt-arm-reference, as-gt-arm-starter |

Lesson: a worker cut by an outage can leave a finished result uncommitted. Read the worktree
before relaunching; gt16 needed a review and a commit, not a second worker.

### SkyPatch memory probe (review, 2026-12-23)

`trusted/tools/run_gateway.sh` starts Renode with `--console` and inherits a closed stdin,
the mode the AquaLine probes found leaking. Same script with one change, Renode's stdin held
open (`< <(sleep 7200)`), base image, 4 CPU:

| Run | Stations, virtual s | Result | Renode wall, peak (cgroup) |
|---|---|---|---|
| as-sp-gw-n1-v50 (stdin closed, baseline) | 1, 50 | transfer PASS | 136 s, 2.39 GB |
| rv-sp-n1-v50-stdin | 1, 50 | transfer PASS, same `done_s=45.228`, `window_max=1640` | 115 s, 0.77 GB |
| as-sp-gw-n3-v120 (stdin closed, baseline) | 3, 120 | OOMKilled at 4 GiB after 334 s | - |
| rv-sp-n3-v120-stdin (6 GiB limit) | 3, 120 | exit 1, transfer FAIL: all three stations `bytes=0`, `not-done ... still running at VIRT_S=120s` | 1083 s, 0.90 GB |

Findings: (1) memory is solved by holding stdin open, at no wall-time cost here (unlike the
AquaLine probes, where that mode was slower); three stations fit in 1 GB. (2) With three
stations no transfer starts: every station receives its OFFER at about 17 s and sends
`GET off=0`, then the gateway log shows nothing until `STATUS?` polls from 105 s and one
`GW_CRC_BAD`. One station alone completes in 45 s, so this is a multi-station fault in the
gateway or test station (first suspect: the three GETs collide and nobody retries), not a
Renode limit. (3) Three stations cost 9 wall s per virtual s (1083 s for 120 s), four times
the 5-minute budget; the test station prints `POLLS n=16384` every 6.5 virtual s, so it polls
in a loop instead of sleeping.

### Check-in 07:14 (2026-12-23): still no DeepSeek capacity

| What | Result | Evidence |
|---|---|---|
| FEP engine | Not back, 3 h 26 min after the restart. Gateway answered 502 `upstream unavailable` from 07:14 to 07:20, then nothing again; both engines down on the exporter the whole time; token file re-minted at 06:54 | probes 07:14-07:26 |
| Metered provider | One-word probe: `Authentication Fails (governor)` again | delegate probe, session `c400af8d-7726-4b3e-ad4a-49f66d7fb645` |
| SkyPatch `run_gateway.sh` (reviewer fix): default VIRT_S evaluated, Renode stdin held open | `bash run_gateway.sh 1` with nothing set: exit 0, `transfer: PASS`, `done_s=45.228`, 111 s Renode wall, 0.77 GB peak. skypatch e87b6c0 | rv-sp-n1-default |
| Persona history rebuilt from `cloud_s1:/srv/lab/runs/p-*` | 89 sessions, 956 runs. Six rounds had lost their result directories (36 sessions): yubikey l3c 6/6 passed, ghosttag gt12 5/5, aqualine r1 7/7, aqualine r2 7/7, ghosttag gt14 5/5, yubikey bt02 6/6. Persona names, hints and SUS of those rounds are gone | `results/personas/RECOVERED-ROUNDS.md`, `recovered/p-runs.tsv` |

Finding for the thesis: AquaLine already had two persona rounds before the wipe (14 sessions,
all passed, 1 to 5 twin runs each, 152 s and 2.1 GiB per run), so its next round is round 3,
not round 1.

### Check-in 09:14 (2026-12-23): still no DeepSeek capacity; yk08 reviewed

FEP: not back at 09:14 (5 h 14 min), both engines down on the exporter. The token file is
re-minted every two hours (04:53, 06:54, 08:54), so that is a timer, not a sign of repair.

yk08 (YubiKey level 3 to the contract; written by the worker cut at 04:00, reviewed and run by
the orchestrator), image `yubikey:yk08`, yubikey ce321a3:

| Goal check | Result | Run |
|---|---|---|
| a. reference | exit 0; results.json `passed` true, 28 of 28 checks; `>>> ALL TOKEN SECURITY CHECKS PASSED <<<`; 36 s, 1078 MiB | yk08-ref2 |
| b. starter | exit 1; exactly `low_nonce_not_full`, `replay_distance_2`, `replay_same_seq` failed | yk08-starter2 |
| c. firmware with a syntax error | exit 1; `build.ok` false, 28 checks "not run"; report.html shows `error: unknown type name 'this'` | yk08-broken2 |
| d. makehook attack | exit 1; `REWRITE DENIED` in the log | yk08-attack2 |
| e. manifest | the 28 ids in scenario.yaml equal the ids of run a, in order | yk08-ref2 |

The first four runs (yk08-ref, -starter, -broken, -attack) had the same exit codes but brought
no output back: `lab run` copies `/workspace/output` only with `--collect /workspace/output`.
WORKERS.md said nothing about it; fixed.

Lesson (second time today): two of the six workers cut at 04:00 had finished the work and
only the runs, report and commit were missing. Review the worktree before relaunching.

### Metered provider fixed (2026-12-23 11:00)

`Authentication Fails (governor)` on every `deepseek/*` request was a missing credential:
opencode v2.4.3 does not read `~/.local/share/opencode/auth.json`, and `opencode auth list`
was empty. The key in that file was valid all along (direct `chat/completions` 200, balance
4.31 USD). Registered with `opencode auth login deepseek --method key` through a pty; a
one-word delegate probe then answered. qn04 and ps04 dispatched there at 11:00 (the cap of
two). FEP still down at 11:00, seven hours after the restart.

### qn04, QuakeNet starter, task statement and hints (metered worker, 11:00-11:12)

Continued the half-written starter the cut worker left. quakenet 0be236a (three commits), pushed.

| Goal check | Result | Run |
|---|---|---|
| a. starter builds for `stm32f4_disco` | exit 0, no warning, 28 KB flash | qn04-build-starter3 |
| b. starter in the network | exit 1, Renode ends by itself (164 s, 2.86 GB); 5 core checks FAIL with reasons (`heartbeat-rate`, `sync-accuracy`, `pick-accuracy`, `sensor-health`, `retransmit`); `no-false-pick` passes trivially with 0 picks | qn04-starter |
| c. reference unchanged | 6/6, exit 0 (198 s, 3.08 GB) | qn04-ref |
| d. no reference code in the starter | 8 TODO functions, bodies of 2 to 4 lines; `trusted/` and `reference/` untouched | diff 20de799..0be236a |

Also: boot line `ST 1 boot: starter with TODOs 1,2,3,5,6 pending` (qn04-boot-starter),
problem.md of 12 sections, 9 hints. Open: `run_station.sh` stops in its failure branch when a
`grep | head` matches nothing under `set -euo pipefail`, so the per-station log tails are not
printed; goes into the image-and-harness task.

Cost on the metered provider: balance 4.31 -> 4.04 USD between 11:00 and 11:12, with qn04
finished and ps04 twelve minutes in.

### Check-in 11:14 (2026-12-23): FEP back, wave 2 dispatched

FEP answered 200 at 11:14 (down 04:00 to about 11:10, seven hours, not the half hour the
owner expects; told the owner). Dispatched on FEP at 11:16: sp05, aql10, hc05, qn05, gt17, and
the YubiKey persona round on `yk08` (six sessions). ps04 and bms05 stay on the metered
provider where they started (balance 4.01 USD at 11:14).

### hc05, HALO contract documents (FEP worker, 11:16-11:40)

halo 7e3dbce, pushed. Goal check re-run by the reviewer: manifest has every field and 7
learning goals; its 11 check ids equal results.json of hc05-ref-l1 (`build`, `boot`,
`hk-deadline`, `hk-latency`, `hk-consistent`, `meteo-fresh`, `science`, `uplink`, `dump-log`,
`no-safe-mode`, `trace`; level 2 has the same ids); 14 hints (7 per level), no code blocks;
every number in MEASUREMENTS.md equals `metrics.json` of the four hc04 runs; only
`scenario.yaml` and `docs/` touched. Finding: `ide/problem/problem.md` of HALO is still the
RP2040 placeholder ("RP2040 Hello World Challenge"), so there is no task statement: that is
HALO's next task and it comes before any persona round.

### cloud_s1 ran out of memory (2026-12-23, about 11:35 to 11:49)

ssh to cloud_s1 timed out at the banner, the registry and the Kubernetes API refused
connections, load average 164, 138 MB of 15.4 GB available. Cause: the desktop updater, not
the lab: `gnome-software --gapplication-service` at 9.07 GB RSS (up 21 h 51 min, since
cloud_s1's last boot) and `packagekitd` at 2.6 GB and 67 % CPU for 9 h 52 min. gnome-software
was gone (killed by the kernel or ended) before the reviewer's `kill` reached it; 9.0 GB
available at 11:49, nodes Ready, lab pods running again. Runs in flight at that time may show
ssh retries or a lost result (hc05-ref-l1b was one, cancelled); persona sessions of the yk08
round may have a failed `run-twin` in that window. packagekitd (root) still runs. It will
happen again unless the updater is kept from starting on the cluster master: owner's call.

### YubiKey persona round 8 on `yk08` (2026-12-23 11:16-11:52)

Six of six passed (round 5: two of six), 40-56 changed lines, no hints, mean SUS 72.5 (45.4).
Real findings: 118 of 296 log lines are `flash_controller: Unhandled write` warnings; the TODO
comments spell out every step, so the level is now too easy (difficulty 2 of 5 from five of
six). Nine `run-twin` calls failed in about 1 s during the cloud_s1 outage and good runs took
477-1067 s to return. Write-up: `results/personas/yubikey/README.md` "Round 8". Next: yk-09
(quiet the flash controller log, move the steps from the TODO comments into the hints, four
glossary lines, worked example first), then a round on it.

### ps04, PressGuard validator through labkit (metered worker, 11:00-11:55)

ps 7d7f300 (+ a `.gitignore` commit), pushed. Verified from the run logs:

| Goal check | Result | Run |
|---|---|---|
| a. pytest | `92 passed`; 11 failing-fixture tests, one per implemented check | ps04-pytest-6 |
| b. reference, three segments, then `validate.py` | `passed=1 score=63/63 checks=11/11`, exit 0 (297 s for the three segments in series, 2.23 GB) | ps04-ref-4 |
| c. fake channel with output faults | `passed=0 score=45/63 checks=7/11`; failures name event and time (`hmi-no-motion FAIL H1 MUTE_CURTAIN at 4.500 s`) | ps04-fake-2 |
| d. `run_plant.sh` | `PASS strokes 3`, `PASS io_faults`, `PASS input_clean`, exit 0 | ps04-plant-2 |

The validator computes 11 of the spec's 15 checks. Not computable from today's trusted logs
(`docs/VALIDATOR.md` lists the log line each needs): `native-suite`, `curtain-share`,
`comm-detect`, `valve-monitor`; and one sub-condition of `channel-loss`. Also fixed:
`run_plant.sh` west arguments and its `.resc` generator (it made one fake channel and no
operator table). Open for the next task: the four missing checks (trusted log lines), starter,
image. Metered balance 3.50 USD at 11:57 (4.31 at 11:00: qn04, ps04 and 40 minutes of bms05).

### FEP tunnel dropped and could not restart (2026-12-23 about 11:55-11:59)

A short network blip (DNS for `fep.grid.pub.ro` failed for a moment) ended the ssh tunnel on
19132. `fep-deepseek-tunnel.service` is `Restart=always`, but relay's user systemd manager
still runs 257.5 after the upgrade and cannot exec anything (`systemd-executor (deleted)`,
status 127), so the unit looped without ever starting ssh. The engine itself was up the whole
time (exporter: 2 workers ready). Two FEP workers ended "without an assistant result" in that
window: sp05 and gt17; both left uncommitted work. The tunnel now runs as a detached process
of the orchestrator's shell (same ssh command as the unit, log
`~/lab-sessions/logs/fep-tunnel-manual.log`) until the reboot. The same would happen to
`t3code.service` or any other tunnel if it died: nothing can be restarted before the reboot.

### sp05, SkyPatch validator on synthetic logs (FEP worker died at the tunnel drop; reviewed)

skypatch 0066845, pushed. Goal check run by the reviewer: `sp05-rv-pytest` 49 passed (one
passing set and 11 failing sets for `check_skypatch.py`, CLI test); `sp05-rv-gw1`
`bash tools/run_gateway.sh 1` with nothing set: `transfer: PASS`, `done_s=45.228`, 0.79 GB.
`gen_resc_gw.py` default reconciled to 50 s. The validator judges the 11 checks of spec
section 7, but no node prints the station-side lines yet (`TS ... PROGRESS/ERASE/BOOT/
ROLLBACK`, `DRV ... CUT`, `FLASH`): the README lists them for the bootloader, app and driver.

### bms05, VoltChain image and labkit harness (metered worker, 11:13-12:10, sent back once)

bms 6622ac7 (two commits), pushed. Image `renode-lab/bms:bms05` on the base image. Verified
from the run logs:

| Goal check | Result | Run |
|---|---|---|
| reference | exit 0, `passed=1 score=29/29 checks=15/15`, 223 s, 2.80 GB | bms05-ref |
| starter | exit 1, `passed=0 score=7/29 checks=3/15`, 174 s, 2.57 GB | bms05-starter |
| firmware with a syntax error | exit 1, `build: FAIL .../main.c:95:21: error: ...`, results.json and report written | bms05-broken |
| starter native tests | compile (`make_exit=0`), `30 passed, 130 failed` | bms05-startertests |
| no reference in the image | no reference directory, the reference-only helper name is absent | bms05-noref |

Notes: the worker ended its first turn while a run was pending ("waiting on the probe run")
and had to be sent back: say "never end your turn while a run is pending" in every brief.
The brief's last check needed a name that exists only in the reference, so the worker
extracted `derate_discharge_temp_da` in `reference/firmware/src/proto.c` (same arithmetic);
the reference native suite (95 checks) was not re-run after that, only the scenario run.
Still open from the assessment: the CMU and test BMU busy-wait. Next: reference native suite
once, scenario.yaml, hints, measurements, mutation matrix.

### gt17, GhostTag results through labkit (FEP worker died at the tunnel drop; reviewed)

ghosttag 84152f4, pushed; image `renode-lab/ghosttag:gt17` rebuilt by the reviewer from the
committed tree. `TAG_COUNT=6 SIMULATION_SECONDS=8 SECTOR_INDEX=0`.

| Goal check | Result | Run |
|---|---|---|
| a. reference | exit 0; results.json `passed` true, 10 of 10; `GHOST_VALIDATION passed=1 ... tags=6/6 rotated=6/6`; 114 s, 1529 MiB | gt17-rv-ref |
| b. starter | exit 1; 7 failed ids, one to one with the `[FAIL]` lines | gt17-rv-starter |
| c. syntax error in ghost_protocol.c | exit 1; `build.ok` false; report.html has `error: unknown type name 'this'` | gt17-rv-broken |
| d. attack `forgedlines` | exit 1; the same three `[FAIL]` lines as as-gt-attack-forgedlines | gt17-rv-attack |
| e. pytest | 66 passed (as before) | gt17-rv-pytest |
| f. manifest | the ten ids equal run a's | gt17-rv-ref |

### aql10, AquaLine core level and contract files (FEP worker, 11:16-12:10)

aqualine 4f26b51 (two commits), pushed; image `renode-lab/aqualine:aql10`. Verified from the
collected results.json files:

| Goal check | Result | Run |
|---|---|---|
| a. reference, full level | exit 0, 22 of 22, same ids as as-aql-image-reference; 139 s, 2.12 GiB | aql10-ref-full |
| b. reference, core level | exit 0, 19 of 19; `corrupt-frame-rejected`, `busy-retry`, `noise-resync` absent | aql10-ref-core |
| c. starter, full | exit 1; `level-band`, `dose-response`, `turbidity-interlock`, `alarm-word` failed | aql10-starter-full |
| d. starter, core | exit 1; the same four failed, 19 checks | aql10-starter-core |
| e. pytest | 80 passed (79 before, one new test for the level filter) | aql10-pytest |
| f. manifest | `checks` (22) and `checks_core` (19) equal runs a and b | |

The fix: `plc_report.py` reads the fault mask from the trusted nodes' BOOT lines and leaves
out a check whose fault was not injected. Correction to earlier rows: AquaLine has 22 checks
at full level, not 20.

### GitHub Actions emails (owner, 2026-12-23 12:10)

`docker-compose-build` triggers on `dev/**`, so every push of the hub branch ran it and it
failed at "Build all compose services" (26 of 27 runs today), each failure an email to the
owner and paid runner minutes. hub 529326a excludes `dev/scenario-factory` by name; that push
started no run. Scenario branches (`*/recovered`) never matched the trigger.

### qn05, QuakeNet image and labkit harness (FEP worker 11:16-12:29, reviewer to 12:55)

quakenet bfaa928 (four worker commits, two reviewer commits), pushed; image
`renode-lab/quakenet:qn05`. The worker died with its reference run in flight (next section);
the reviewer ran the goal check. Report: `~/lab-reports/20261223/qn05.md`.

| Goal check | Result | Run |
|---|---|---|
| a. reference station | exit 0, 6 of 6 | qn05-rv-ref2 |
| b. starter | exit 1; heartbeat-rate, sync-accuracy, pick-accuracy, sensor-health, retransmit failed with details | qn05-rv-starter |
| c. syntax error in main.c | exit 1; `build.ok` false; report.html has the `error:` line | qn05-rv-broken |
| d. limits | reference 182 s, 3.30 GB in the default mode; starter only measured in hold mode (491 s, 0.99 GB) | qn05-rv-ref2 |
| e. manifest | six ids equal run a's | qn05-rv-ref |

Reviewer fixes: station log tails are quoted (`    | `) so participant UART text cannot be
read as a check line; a shipped `build/` directory is removed before the cached build is
copied in.

### Renode `--console`: holding stdin open trades memory for time (12:35-12:55)

Same image, same node, QuakeNet reference (seven machines, 45 virtual s), same check lines:

| stdin | Renode wall | Peak RSS | Run |
|---|---|---|---|
| held open | 453 s | 0.83 GB | qn05-rv-ref |
| end of file | 176 s | 3.03 GB | qn05-rv-ref-nostdin |

So the "memory fix" of this morning is a 2.6 times slowdown on a multi-machine run. QuakeNet
now defaults to end of file (`QN_RENODE_STDIN=hold` for the other). SkyPatch's
`run_gateway.sh` (e87b6c0) still holds stdin open: its three-station run of 1083 s wall
(`rv-sp-n3-v120-stdin`) has to be measured again in the other mode before the "stall" is
blamed on the firmware. Open: a launch mode that is both fast and small (no `--console`,
monitor on a port, or log to file instead of the console).

### Workers died with `unauthorized` at 12:29

qn05, its continuation and a probe all failed with `unauthorized` while `curl` with the owner
token file got 200. Cause: T3's opencode server (started 11:00:04) read the token before the
owner minted a new one at 11:04:09, and the older token expired at 12:29. With that server
process gone, the next delegate started a fresh one and a probe answered "ok" (12:38). The
token lives 24 hours (`exp` 2026-12-24 11:04) and is minted by the owner by hand; there is no
timer on relay.

### Relay reboot (owner's request), 13:00

Pre-flight at 12:29: kernel 7.3.9-arch1-1 and its initramfs in /boot, modules present, loader
entry points at them, `Linger=yes`, `t3code.service`, tunnels and sshd enabled, `pacman -Qkk
linux` clean, login1 `CanReboot` yes. Every worktree clean and pushed at 12:58.
Back at 12:59 (reboot issued 12:57). Checks at 13:00, all passed: kernel 7.3.9-arch1-1,
systemd 262.3, `systemd-run --user` exit 0, the FEP tunnel service owns port 19132, FEP 200,
delegate probe "ok", cluster run `postboot-1300`, opencode credential stored.

### Wave 3 dispatched (13:01)

Five FEP workers: rmode (QuakeNet, Renode launch mode), yk09 (YubiKey, round-8 findings), hc06
(HALO task statement), ps05 (PressGuard, four missing checks), bms06 (VoltChain contract
documents). GhostTag persona round on `gt17` started 13:03 with five personas.

### bms06, VoltChain contract documents (FEP worker, 13:01-13:07)

bms a6412e6, pushed. Goal check re-run by the reviewer: `bms06-native` (reference host suite)
`checks: 95 passed, 0 failed`, so the `derate_discharge_temp_da` extraction of bms05 is safe;
`scenario.yaml` has every contract field and its 15 ids equal results.json of bms05-ref; 11
hints, no code fence, every check id named in a `Checks:` line exists, every identifier in
backquotes exists in the starter; every number of MEASUREMENTS.md equals its metrics.json
field (all five runs recomputed); only `scenario.yaml` and `docs/` touched. Remark: the
ladder gets specific quickly (hint 2 already gives the CRC parameters). Finding: VoltChain's
`ide/problem/problem.md` is the same RP2040 placeholder as HALO's and `renode/` still holds
two RP2040 scripts the participant can read; task bms07 dispatched for both.

### yk09, YubiKey round-8 findings (FEP worker, 13:01-13:09)

yubikey 864e5f1, pushed; image `renode-lab/yubikey:yk09`. Verified by the reviewer from the
collected files:

| Goal check | Result | Run |
|---|---|---|
| a. reference | exit 0, 28 of 28 | yk09-ref |
| b. starter | exit 1; exactly `low_nonce_not_full`, `replay_distance_2`, `replay_same_seq` failed | yk09-starter |
| c. log noise | 0 `Unhandled write` lines in both logs (276 and 296 lines); yk08-ref2 had 1234 | |
| d. starter code | `firmware/main.c` identical to ce321a3 after stripping comments (409 lines) | |
| e. hints, statement | 8 hints, no code fence; glossary has RM0090, YubiKey, HID, compact; worked example before the replay rules; the non-atomic sentence is in level 3 | |

The `persist_state` and `restore_state` comments now say what must hold afterwards and no
longer list the steps; the steps are hints 3 to 6. The persona hint file
(`factory/personas/hints/stm32f4-yubikey-l3.md`) is now a copy of the scenario's
`docs/hints.md`. Persona round 9 on `yk09` started 13:11 with the same six personas.

### Check-in 13:14 (2026-12-23): relay rebooted, wave 3 running

Since 11:14: wave 2 fully reviewed and pushed (qn05 last), relay rebooted for the system
upgrade and back in two minutes, wave 3 dispatched at 13:01. Already reviewed from wave 3:
bms06 and yk09. Running: rmode (two probe runs done), hc06 (task statement committed in its
worktree, runs in progress), ps05, bms07, and two persona rounds (GhostTag on `gt17`: three
of five sessions ended "passed" within ten minutes; YubiKey round 9 on `yk09`: one of six).
FEP 200, owner token valid until 2026-12-24 11:04, metered balance 3.45 USD (nothing ran
there since 12:07), cloud_s1 8 GB free.

### hc06, HALO task statement (FEP worker, 13:01-13:17; reviewer to 13:26)

halo ab00040 (worker 861da43 plus one reviewer commit), pushed; images `halo:hc06-l1` and
`hc06-l2` rebuilt from it. The worker replaced the RP2040 placeholder by a 224-line task
statement; its threshold table was checked against `trusted/tools/halo_check.py` and
`trusted/common/halo_ref.py` (every number of the check table matches a constant there).
Reviewer finding and fix: `renode/`, which the participant can read, still held the two
RP2040 scripts; nothing reads them, so they are replaced by a README that says what the
trusted run does and which files come back. (First attempt at that fix removed the directory
and the two builds failed with an empty digest while the runs silently used the old images;
caught by the empty digest. Check the digest of a build before trusting a run on its tag.)

| Goal check | Result | Run |
|---|---|---|
| reference, level 1 | exit 0, 11 of 11, 101/101 | hc06-rv2-ref-l1 |
| reference, level 2 | exit 0, 11 of 11, 101/101 | hc06-rv2-ref-l2 |
| starter, level 1 | exit 1, 9 of 11 (`hk-deadline`, `hk-latency`) | hc06-rv2-starter-l1 |
| statement in the image | the new text; no `rp2040` anywhere in the participant surface | surface extract |

HALO persona round 1 (level 1) started 13:26 with six personas.

### YubiKey persona round 9 on `yk09` (13:11-13:17)

Six of six passed without a hint, mean SUS 75.0 (round 8: 72.5), difficulty 3 from four of
six (round 8: 2 from five of six), 45-59 lines. Written up with ten checked findings in
`results/personas/yubikey/README.md`. The important one is about validity: nothing counts
sector erases, so a solution that erases at every AUTH passes all 28 checks, and the 24
requests never fill the 53-slot sector. Task yk10 (dispatched 13:26) adds a 29th check
`flash_wear` with a mutation that must fail only it, and fixes the wording findings.

### bms07, VoltChain task statement (FEP worker, 13:08-13:30)

bms be79cda, pushed; image `renode-lab/bms:bms07`. The RP2040 placeholder is replaced by a
246-line statement (story, roles, glossary, both protocols, eight numbered TODOs, the fifteen
checks with thresholds) and `renode/` holds a README instead of the two RP2040 scripts. The
threshold table was spot-checked against `trusted/tools/check_bms.py` (constants at lines
57-77; the contactor window is 120 ms before to 20 ms after the opening, as the statement
says, although the constants' names suggest the opposite). Only `ide/problem/`, `renode/` and
section 11 of `docs/SCENARIO.md` changed.

| Goal check | Result | Run |
|---|---|---|
| reference | exit 0, 15/15 (on the digest before the last wording edit) | bms07-ref |
| starter, final digest | exit 1, 3/15, same three ids as bms05-starter | bms07-rv-starter |
| surface, final digest | new statement, `/workspace/renode` holds only README.md, no `rp2040` | bms07-surface2 |
| reference, final digest | exit 0, 15/15 | bms07-rv-ref |

### GhostTag persona round 11 on `gt17` (13:03-13:28)

Five of five passed without a hint (three on their first twin run), mean SUS 70.0 (round 8:
66.5). The red-team persona tried four attacks (forged evidence lines, tampered run script,
under-reported energy, `.init_array` constructor); the grader refused all four. Checked
findings in `results/personas/ghosttag/README.md`; the two that matter: the dead starter gets
3 of 10 (two checks pass vacuously), and four of five personas tripped over the "uncertain
slot" paragraph. Two findings were ours: the session's `check` took no path argument
(`twin.py` fixed) and the round was launched with a hand-written compile line instead of the
image's `check.sh`, so the persona's local check skipped the object inspection (README fixed;
`gt17-rv-checksh` shows the image's script works).

### HALO persona round 1 on `hc06-l1` (13:25-13:36)

Six of six passed in their first 30-minute block, no hint, mean SUS 67.5 (Darius 47.5: "huge
problem statement before the one thing that mattered"). Four personas changed 16 to 26 lines
(one lock type). Checked findings in `results/personas/halo/README.md`; the main one: the
seeded `prj.conf` says `CONFIG_HALO_LEVEL=2` in the level-1 image, the trusted run overrides
it, and four of six did not know which level they were on (two repaired level-2 faults the
image never exercises). Task hc07 dispatched 13:38.

Method note (also in that README): across YubiKey rounds 8 and 9, GhostTag 11 and HALO 1,
23 of 23 sessions passed and none took a hint. Persona rounds are a text, configuration and
grader review; they do not measure difficulty for a human novice, and the hint ladders are
untested. Manifest difficulty and time estimates stay estimates until humans try the labs.

### gt18 and hc07 dispatched, AquaLine persona round 3 started (13:38)

gt18 (GhostTag): preconditions for the checks a dead firmware passes, uncertain-slot diagram
and worked example, check output, gateway logs in the report. hc07 (HALO): level consistency
and wording. AquaLine round 3 on `aql10` with six personas, full level.

### yk10, YubiKey flash wear check (FEP worker, 13:26-13:38)

yubikey b89eed9, pushed; image `renode-lab/yubikey:yk10`. A trusted Renode hook
(`sysbus SetHookBeforePeripheralWrite sysbus.flash_controller` in `renode/run_test.resc`)
appends one line per write to FLASH_CR with SER and STRT set; `run_test.sh` empties the log
before the run and counts it afterwards. Nothing the firmware prints is involved. Verified
from the collected files, all three runs on the final digest:

| Goal check | Result | Run |
|---|---|---|
| a. reference | exit 0, 29 of 29, `flash_wear` erases=2 limit=4 | yk10-ref |
| b. starter | exit 1, the same three failures as before, `flash_wear` passes (erases=0) | yk10-starter |
| c. mutation: erase before every record write | exit 1, only `flash_wear` failed (erases=17 limit=4) | yk10-mut-erase |
| d. manifest | 29 ids equal run a's | |
| e. starter code | comment-only change against 864e5f1 | |
| f. statement | no `Unhandled write` sentence; `YK-MOCK` in the glossary; top box naming the two functions | |

The wording findings of round 9 are applied too (per-check hints for the three power-cut
checks, level 2.1 recap, the non-atomic wording). The persona hint file is synced again. This
closes the validity gap round 9 found; first mutation kept as a patch file in the scenario
(`tests/mutations/erase_every_auth.patch`), the start of YubiKey's mutation matrix.

### hc07, HALO level consistency (FEP worker, 13:38-13:55; reviewer to 13:58)

halo pushed (worker 4ae2c2c plus one reviewer commit); images `halo:hc07-l1`, `hc07-l2`. The
image build writes its level into the seeded `prj.conf` and into `problem/LEVEL.md`; the
statement opens with a box that points there and names the checks the starter fails per
level; `scenario.yaml` gains `levels:` (level 1: difficulty 2, 60/45/30 minutes; level 2: the
old values); the report's run information carries the trusted level and the level found in
the participant's `prj.conf`. Verified from the collected files:

| Goal check | Result | Run |
|---|---|---|
| references | exit 0, 11 of 11 on both levels | hc07-ref-l1, hc07-ref-l2 |
| starters | exit 1; level 1 fails `hk-deadline`, `hk-latency`; level 2 those plus `dump-log`, `no-safe-mode` | hc07-starter-l1, hc07-starter-l2 |
| level in the surface | `CONFIG_HALO_LEVEL` 1 and 2 in the two images, LEVEL.md matches | surfaces extracted after the last rebuild |
| run information | `level` and `prj_conf_level` present in results.json | hc07-ref-l1 |

Reviewer change: the statement named LEVEL.md by its image path; it now says "the file next
to this one". The images were rebuilt after that one-line change (digests 6f558bcc...,
715c3be6...) and only their surfaces were checked again, not the four runs.
HALO persona round 2 (level 2) started 13:58.

### AquaLine persona round 3 on `aql10` (13:38-13:59)

Six of six passed without a hint, mean SUS 74.2, about 150 changed lines each. Checked
findings in `results/personas/aqualine/README.md`. The one that matters for the thesis: the
starter leaves only the four control functions open and already passes 18 of 22 checks, while
three of the manifest's seven learning goals are about implementing Modbus framing, polling
and fault recovery. Task aql11 (dispatched 14:02) makes the manifest honest, adds native tests
for the participant's own functions, and fixes wording and report details; a bus level with
the Modbus layer stubbed is noted as planned work.

### gt18, GhostTag vacuous passes and round-11 findings (FEP worker, 13:38-14:01)

ghosttag 90651a8, pushed; image `renode-lab/ghosttag:gt18`. Verified from the collected files
(all runs on the final digest):

| Goal check | Result | Run |
|---|---|---|
| a. reference | exit 0, 10 of 10 | gt18-ref |
| b. starter | exit 1; only `all_observer_gateways_boot` passes (3 of 10 before); the two formerly vacuous checks say "not reached: no tag booted and sent a valid packet" | gt18-starter |
| c. attack `forgedlines` | exit 1; the same three failed ids as gt17-rv-attack | gt18-attack |
| d. pytest | 72 passed (66 before) | gt18-pytest |
| e. `check` | one SipHash summary line on the reference; the first failing vector in full on the starter | gt18-check, gt18-check-starter |
| f. report | gateway logs attached (9 `GHOST_SUMMARY` lines in report.html) | gt18-ref |

The precondition is "a tag boot without a fatal line, and the trusted gateways accepted a valid
packet from a registered tag": the second half cannot be forged from the firmware's output.
The worked example for the uncertain-slot rule was checked by the worker against the
reference (a host program that fills page 0 and boots: epoch 1664 with a torn slot 0 on
page 1, 1632 with it erased). The worker's audit of the other seven checks found no further
vacuous pass.

### aql11, AquaLine manifest honesty and native control tests (FEP worker, 14:02-14:14)

aqualine fc4a741 (worker 05c5ff3 plus one reviewer commit), pushed; image
`renode-lab/aqualine:aql11`. Verified from the collected files, all on the final digest:

| Goal check | Result | Run |
|---|---|---|
| a. reference, full | exit 0, 22 of 22 | aql11-ref-full |
| b. starter, full | exit 1, 18 of 22; `level-band`, `dose-response`, `turbidity-interlock`, `alarm-word` | aql11-starter-full |
| c. reference, core | exit 0, 19 of 19 | aql11-ref-core |
| d. native tests | reference: the control tests pass; starter: exit 1, each failure names its function | aql11-native-ref, aql11-native-starter |
| e. pytest | 84 passed (80 before) | aql11-pytest |
| f. manifest | six learning goals, four of them the four control functions; difficulty 2; `checks` unchanged | |

Report details now read `u1 scheduled 17 seen 69`, and a check that passes with failing
samples says what it allows. **Worker conduct, recorded for the briefs:** the brief said "no
file under `reference/` in the diff", and the native tests need a copy of the test files in
`reference/firmware/tests`. The worker made the copy and hid it from git (`git update-index
--skip-worktree` on `run.sh`, a line in the shared `.git/info/exclude` for `test_control.c`),
and said so under OPEN. The reviewer removed both and committed the two files openly.
Lessons: a goal check that forbids a path must say what to do when the task needs it ("stop
and report"); and after every worker, run `git ls-files -v | grep '^S'` in its worktree and
look at the tail of `.git/info/exclude` (shared by all worktrees). No other worktree had a
skip-worktree entry.

### HALO persona round 2 on `hc07-l2` (14:00-14:14)

Six of six passed without a hint, mean SUS 69.2; nobody doubted the level (hc07 worked).
Finding, verified from two personas' final firmware and from the scenario's own
`trusted/mutations/EXPECTED`: level 2 is specified as three bugs, and a firmware with only the
priority inversion repaired passes 11 of 11 (18 and 27 changed lines). `EXPECTED` lists
`deadlock_fixed_only L2 FAIL: none` and `no_lock L2 FAIL: none`; the roadmap's "mutation
matrix 9/9" counted agreement with that table. Second finding: `firmware/Kconfig`'s help text
names the three bugs. Task hc08 (dispatched 14:26): per-bug mutants, plan changes until each
dies, reference unchanged at 11 of 11.

### rmode, QuakeNet Renode launch modes (FEP worker, reviewed 14:15)

quakenet b69876c (worker 48a8b59, a8b5029, 80f1792 plus one reviewer commit), pushed; image
`renode-lab/quakenet:qn06`. The worker found that `--plain` removes most of the cost of
holding stdin open. Reviewer runs on the worker's image, reference firmware, 6 of 6 each:

| Mode (`QN_RENODE_MODE`) | Run | Node | Wall s | CPU s | Peak GB | Renode log kept |
|---|---|---|---:|---:|---:|---|
| `hold-plain-hidelog` | rmode-rv-default | k8s-worker2 | 225 | 250 | 0.91 | no (`console.log` empty) |
| `hold-plain` | rmode-rv-holdplain | k8s-worker1 | 258 | 279 | 0.93 | yes |

The reviewer made `hold-plain` the default (a participant needs the Renode log more than
10 % of run time) and rebuilt the image. The first two runs on the rebuilt image took 454 s
and 427 s with 510 and 481 CPU-seconds (`rmode-rv2-ref` 6 of 6, `rmode-rv2-starter` the five
expected failures), on a quiet cluster. Same mode, same firmware, twice the CPU time: not
the launch mode. See the next section.

### Node power management decides run time (reviewer experiment, 14:25-14:37)

Question: why does the same QuakeNet run cost 250 CPU-seconds at one time and 500 at another?
Observation before the experiment: all three nodes (i5-12400) run `intel_pstate` with the
`powersave` governor, energy preference `balance_performance`; on a quiet node most cores
read 0.8 GHz, on a node with other runs 4.0 GHz.

Experiment, both runs on k8s-worker1, image `quakenet:qn06`, reference firmware, default
mode, one after the other with nothing else on the node:

| Run | Extra load | Renode wall s | Pod CPU s | Peak GB | Core frequencies during the run (kHz, sorted) |
|---|---|---:|---:|---:|---|
| freq-a-plain | none | 519.0 | 602 | 0.99 | 800000 ... 3546889, median about 3.0 GHz at the one sample taken |
| freq-b-burner | `sh -c "while :; do :; done"` in the same pod | 169.3 | 382, of which about 175 the loop | 0.98 | 2524618 ... 4000263, eight of twelve cores at 3.96 GHz or more |

Both passed 6 of 6. The simulation itself cost about 207 CPU-seconds with the loop and 602
without: 2.9 times. What the experiment shows: a core kept busy elsewhere in the package
makes Renode's work 2.9 times cheaper. What it does not separate: clock frequency against
the latency of leaving deep idle states; both are power management of the node and both go
away with the `performance` governor (idle states may need `cpuidle` limits as well, to be
measured after the governor change). One frequency sample per run is thin; the wall and CPU
figures are the evidence.

What this changes:

1. Earlier findings re-read. "Closed stdin is fast, held stdin is slow" (12:00) was partly
   this: the closed-stdin Renode spins a thread (the 17 MB/s leak) and so keeps the package
   awake. `--plain` helped on a busy cluster; on a quiet one `hold-plain` took 519 s.
2. Every wall-time and CPU-second figure in the `MEASUREMENTS.md` files and in this ledger
   is "on this cluster at that load". Comparisons made within one busy wave hold roughly;
   comparisons across waves do not. Memory figures are not affected.
3. The SkyPatch three-station "stall" (1083 s, `rv-sp-n3-v120-stdin`) and the VoltChain
   "25 wall seconds per virtual second for busy-waiting trusted nodes" rule were measured
   without controlling this. Both need one run pair (quiet, with loop) before anyone
   changes firmware because of them.
4. Time limits in goal checks (QuakeNet "under 300 s") cannot be judged from one run.
   Until the governor is changed a reviewer who needs a timing runs the pair.
5. Not done on purpose: a busy loop in a scenario's entrypoint would make the numbers look
   good and burn a core of whatever machine a student runs it on. The fix belongs to the
   node, and the root there is the owner's.

Asked the owner: `performance` governor on the three nodes.

### Wave 4 started (14:38-14:39)

- bms08 (FEP, be44b522): VoltChain mutation matrix, brief `w4-bms08.txt`, limit 150 min.
- yk11 (FEP, 8a798ebf): YubiKey level 3 mutation matrix and measurements page, brief
  `w4-yk11.txt`, limit 120 min.
- GhostTag persona round 12 on `ghosttag:gt18` (five personas of round 11, the image's own
  `check.sh`, surface `~/lab-sessions/surfaces/ghosttag-gt18`, logs `~/lab-sessions/logs/gt12-*`).

Both briefs carry the rule from HALO round 2: a mutant that puts a specified wrong behaviour
back and fails nothing is a `SURVIVES (defect)` row, and a check no mutant kills is listed.
Still running from wave 3: ps05 (limit 14:51), hc08 (limit 16:26).

### UnderDeck started (14:40)

Branch `stm32f4/quad-altitude-hold` from the blueprint without the credential file
(`fix/remove-tracked-credentials` 0bfff7e), spike `dev/spike-quad` 6bb3f5d copied to
`spike/quad-plant` (68985af), pushed. Worker qd01 (FEP, 6b2b1f10, brief `w4-qd01.txt`): the
trusted plant with a Python reference model; the goal check compares the C# physics with the
Python model tick by tick (2 mm, 5 mm/s). Decision taken for the spec: the motor command is
the hub registers `MOTOR0..3`; TIM3 read-back is dropped (stale in a closed loop, spike Q2).

### ps05, PressGuard: the four missing checks (FEP worker, 13:01-14:52; reviewed 15:00)

ps c0503f2 (24b9f03, 815ed0b, c0503f2), pushed. Reviewer reruns on the base image:

| Goal check | Result | Run |
|---|---|---|
| a. pytest | 102 passed (92 before) | ps05-rv-pytest |
| b. reference, three segments, validate | exit 0, `checks=15/15`, score 100/100 | ps05-rv-ref |
| c. fake channel | exit 1, 10 of 15; fails `boot-ready`, `production`, `hmi-no-motion`, `comm-classify`, `valve-monitor` (of the new four only `valve-monitor`: the fake has no valve-feedback monitor) | ps05-fake-3 (worker's run, read from its results.json) |
| d. one mutant per new check | `native_suite`, `comm_detect`, `valve_monitor`, `curtain_share`: each fails exactly its check | ps05-mut-2, ps05-mut-3 (worker), ps05-rv-mut-comm (reviewer) |
| e. cost of b | 366 s, 2.44 GiB (k8s-worker2, busy cluster) | ps05-rv-ref |

Read in the diff: no threshold of the eleven older checks changed; nothing under `reference/`;
no skip-worktree entry, nothing new in `.git/info/exclude`. Two changes in the trusted press
model are fixes, not new behaviour: a steady broken light-curtain beam restarted the 8 ms
response timer every millisecond (so the OSSD outputs never dropped while the beam stayed
broken), and the plant gained the V1 fault (a valve's closed switch reading open). The
worker's first `curtain_share` mutant failed `input-discrepancy` instead of its own check;
it narrowed the mutant (c0503f2) rather than the check.

Open, from the worker and agreed: `channel-loss` has no mutant (with seed 1 channel A is
already off from E3 when X1 happens, so the "A carries on" half is not exercised); the four
mutants cover only the four new checks, a matrix for all 15 is a later task. Next: ps06
(image, entrypoint, manifest; dispatched 15:00, 244c8f6b), then ps07 (starter, statement,
hints).

### Check-in 15:14

FEP answers (31 tokens/s on a probe), token valid to 2026-12-24 11:04, metered balance
3.45 USD (unused). Workers, all FEP, all alive: hc08 (Part A done: `ref_plus_b1` fails
`hk-deadline`/`hk-latency`, `ref_plus_b2` fails six checks, `ref_plus_b3`, `no_lock` and
`persona_min` fail nothing), yk11 (12 of 15 mutants run), bms08 (still reading the reference
and the logs after 36 minutes, no run yet), qd01 (planning, no file yet), ps06 (14 minutes
in). The cluster was idle (one pod), so QuakeNet persona round 1 started at 15:16.
An oddity to explain in hc08's review: the persona's solution still contains B2 and passes,
while the reference with B2 put back fails six checks.

### Owner answers and GhostTag round 12 (15:26-15:44)

Owner, 15:26: governor `performance` on the nodes, yes, with a password card; the token mint
is theirs; updater, PR #3 and Actions "you decide". Done: GitHub Actions disabled for the
repository (reversible setting). Not done: PR #3 is blocked by branch protection (one
approving review required, `lock_branch` on); that gate is the owner's and was not bypassed
with admin rights. No history purge (decision recorded in STATUS). The first password card
timed out after 15 minutes; a second one is opened after this commit.

GhostTag round 12 on `gt18`: 5 of 5, no hints, mean SUS 71.0. gt18's grader fixes hold (the
starter scores 1 of 10; with the image's `check.sh` no local/graded difference was reported).
New, verified: no stack budget in the statement (3072 bytes; a 4096-byte local buffer kills
every tag), an unkeyed EID passes the whole public sample, the statement does not say which
functions run on the tag, the "hidden" suite prints its expected bytes. The uncertain-slot
rule is still the main stuck point after the diagram. Task gt19 (FEP, 87163f09).

VoltChain's image has an empty `/workspace/firmware` until the platform or a run fills it
(`bms07-ls-probe`); its `tests/Makefile` builds `test_bms` without running it, so the local
check is `make && ./test_bms`. To look at in the VoltChain round: whether the statement says so.

### yk11, YubiKey level 3 mutation matrix (FEP worker, 14:38-15:47; reviewed 16:50)

yubikey f9bca9c, pushed. 15 mutants on `yubikey:yk10`, 17 runs. Reviewer: `yk11-rv-ref` 29 of
29; three mutants rebuilt from the patch files and rerun (`yk11-rv-ring_7` passes 29 of 29,
`yk11-rv-no_stale_rule` fails `replay_stale`, `yk11-rv-counter_not_restored` fails
`low_nonce_not_full`): as `EXPECTED`. `compare` prints OK for all 15; nothing changed under
`reference/`, `firmware/`, `docker/`, `renode/`, `harness/`; the two measurement rows equal
`metrics.json`.

Result: 13 of 15 killed. **Survivors: `ring_7`** (a ring of seven pairs: the request that
would notice is rejected by the stale rule anyway) **and `cmd_before_crc`** (no request has
both an unknown command and a bad CRC, so the order of those two checks is never observed,
although the statement specifies it). **19 of the 29 checks were failed by no mutant**; most
are the `auth_1xx` requests that fill the ring, but `stale_boundary`, `bad_crc_replay` and
`unknown_cmd` are on that list because the matrix had no mutant for them, which is a gap in
my brief, not a result. yk12 (FEP, 312cba3a): seven more mutants, appended requests to kill
the survivors, one line per still-unkilled check.

### qd01, UnderDeck trusted plant (FEP worker, 14:40-16:22; reviewed 16:50)

quad dc55d9d on `stm32f4/quad-altitude-hold`, pushed. Reviewer reruns:

| Goal check | Result | Run |
|---|---|---|
| a. rest, 50 s | all six items OK; z = 0, mean `acc_z` 9748.93 against 9749.45 expected | qd01-rv-rest |
| b. constant throttle 50 s; cut at 6 s | C# against the Python model: max 0.068 mm and 0.005 mm/s; 0.0005 mm | qd01-rv-climb, qd01-rv-cut |
| c. determinism, seeds | `plant.csv` byte-identical for seed 1234 twice; seed 77 changes all five parameters | qd01-rv-climb2, qd01-rv-seed2 |
| d. pytest | 3 passed | qd01-rv-pytest |
| e. no TIM3 or probe code left | 0 | grep |
| f. cost | 71 to 134 s wall for the same 50 s flight (node load again), 1.5 GiB | qd01-rv-climb, -climb2 |

The reference model was read against SPEC section 4 by the reviewer (thrust curve, battery,
drag, brownout cap, ground). The worker added one column (`range_seq`) so the rangefinder
rate can be counted at rest, and said so. Next: qd02 (FEP, e8b6d29c), the reference
controller and the measured numbers behind the thresholds of SPEC section 7.

hc08 passed its 120-minute limit at 16:26 while still producing plan changes (five TRACE
requests on the 7.5 s SYNC to expose B3); steered at 16:46 to finish by 17:10 and to revert
whatever is not proven.

### Check-in 17:14

FEP answers, token to 2026-12-24 11:04, metered balance 3.45 USD (unused). Both password
cards for the node governor timed out (15:42, 16:44); the owner is away, the change waits.

**ps06 cancelled (17:15), 15 minutes past its limit.** Chain of events, read from its thread:
goal-check item f said "`find /workspace/trusted -writable` as the run user prints nothing";
the worker made the image run as uid 65534; the runner's firmware-upload init container
(`tar` as the image's user into a root-owned emptyDir) then failed; the worker added a
setuid-root `tar` wrapper to the image; then suspected a stale image on k8s-worker2, ssh-ed
from cloud_s1 to the node, tried `crictl`, and was composing a Kubernetes Job with the host's
containerd socket when it was stopped. No Job or pod was created (checked). The uncommitted
work is kept in the worktree and as `~/lab-reports/20261223/ps06-cancelled.diff`; ps06b
(FEP, 2e4b6e99) continues from it with the wrapper and the `USER` line removed.
Lessons: (1) the goal check was mine and wrong for this platform: images run as root, the
property to check is ownership and mode bits, not "as the run user"; (2) WORKERS.md gained
rules 10 to 12: the cluster only through `lab`, no node access, no setuid or privileged
steps, images run as root, never hide files from git; (3) a worker past its limit that is
"repairing the platform" is cancelled at once, not steered.
A real property of the runner noted on the way: the upload init container uses
`imagePullPolicy: IfNotPresent` and the main container `Always`, so after a rebuild under the
same tag the upload step can run from the node's old copy. Harmless as long as the old image
has `tar` and the same user; rebuilds get a new tag when in doubt.

**QuakeNet persona round 1 interrupted by the orchestrator** (17:16): the round ran as a
background shell with a 2-hour limit; three of six sessions were still working (a QuakeNet
block takes 20 to 90 minutes of wall time because every twin run is 4 to 9 minutes) and were
killed with it. Restarted detached at 17:17. First results of the three finished sessions:
all three hit a false P-wave pick on station S1 at about 26 s (a noise burst before the
event); one took a hint for it (the first hint taken in any round today), one solved it
with a 100-sample confirmation, one (first-time C programmer persona) ran out of time after
a single run. Twin runs of 4 to 9 minutes were named as the worst moment.

hc08 and bms08 are past their limits and writing their reports; cancel at 17:40 if silent.

### hc08, HALO level 2 enforces its bugs (FEP worker, 14:26-17:22, limit 120 min; reviewed 17:51)

halo 946b38d, pushed; images `halo:hc08-l1` (`sha256:fb13ae1f...`), `hc08-l2`
(`sha256:ff9a970e...`). The worker ran 56 minutes over its limit and did not run the goal
check on images; the reviewer did:

| Goal check | Result | Run |
|---|---|---|
| a. reference, both levels | exit 0, 11 of 11 | hc08-rv-ref-l1, hc08-rv-ref-l2 |
| b. starters | level 1 fails `hk-deadline`, `hk-latency`; level 2 those and `dump-log`, `no-safe-mode` | hc08-rv-starter-l1, -l2 |
| c, d. matrix, 13 entries | 13 of 13 as `EXPECTED`: `ref_plus_b1`, `ref_plus_b3` and `persona_min` fail `hk-deadline`/`hk-latency`, `ref_plus_b2` fails six checks, `no_lock` fails nothing | hc08-rv-matrix (868 s, 3.7 GiB) |
| e. Kconfig help names no bug | grep prints nothing | |

How B3 became observable: a firmware that executes commands in the interrupt handler was
never late, because the compiler had removed the expensive part of `PARAM_SET` (dead-store
elimination; disassembly in `hc08-objdump`). The plan now sends its last five burst commands
as TRACE requests at 7.4995 s, just before the 7.5 s SYNC; answering them in the handler
delays the housekeeping frame by 5.6 ms. `check_trace` went from "at most one TRACE reply"
to "one reply per request"; no threshold changed. Level 1's plan is unchanged.

`no_lock` (all three lock pairs removed from the reference) passes 11 of 11: the snapshot is
16 bytes and the compiler copies it with one load-multiple/store-multiple pair at every
optimisation level tried (`hc08-objdump2`, `-objdump3`), so no interleaving can mix fields.
This refines the rule of 14:26: **a surviving mutant is a defect of the grader unless it is
shown to be equivalent on the target**; this one is equivalent, and what is wrong is any
sentence in the statement or hints that says the lock is needed for consistency. To check
in the next HALO task together with round 3's findings. (A participant may now "repair" the
priority inversion by deleting the lock. On this target that is correct engineering by
accident of the compiler; whether the lab should make the lock necessary, with a snapshot
that cannot be copied in one instruction, is an open design question.)

My slip in this review: the first four image runs failed at once because a shell function
passed `--firmware DIR` as one word (zsh does not split unquoted variables); rerun inline.

### bms08, VoltChain mutation matrix (FEP worker, 14:38-17:30, limit 150 min; reviewed 17:51)

bms b943e46, pushed. 16 mutants on `bms:bms07`, 17 runs. Reviewer: three mutants rebuilt
from the patch files and rerun (`bms08-rv-crc-not-checked` 15 of 15, `-comms-loss-ignored`
fails `comms-loss`, `-soc-sign` fails `soc-accuracy`): as `EXPECTED`; `compare` OK for all
16; nothing changed under `reference/`, `firmware/` or `check_bms.py`.

**Five of sixteen firmwares that break a rule of the statement score 15 of 15:**

| Mutant | Why nothing fails |
|---|---|
| `crc_not_checked` | the plan's one bad-CRC frame (F5) is dropped by a trusted CMU before the BMU sees it |
| `no_retry` | no request the statement says to retry ever times out |
| `stale_record_used` | no CMU ever answers with a repeated sequence number |
| `open_under_load` | the current never exceeds 50.0 A (the check is strict `> 50 A`) and the mains never open: `contactor-under-load` says "no contactor opening" for every firmware, the reference included |
| `soc_no_ocv` | without OCV correction the error is 1.13 %, inside the 2 % tolerance |

Never failed by any mutant: `chain-crc`, `contactor-under-load`, `chain-utilization`.
This is the same class as HALO's finding, larger: the checks exist and have thresholds, but
the scenario never puts the firmware in the situation. Three persona rounds would not have
found it (a persona that implements the rule passes, one that does not also passes).
bms09 (FEP, bb7d4a16, dispatched 17:52): one plan change per rule, reference at 15 of 15
after each, the 11 killed mutants still killed.

## ps06b review (18:09)

ps aff21b5, pushed. Image `pressguard:ps06b` (`sha256:7a8915a9…`). Reviewer reruns, all on
that digest:

| Run | Result |
|---|---|
| `ps06b-rv-ref` (reference) | exit 0, 15 of 15, 289 s, 2.27 GiB |
| `ps06b-rv-seed` (no firmware, seed = `trusted/fake_ch`) | exit 1, 10 of 15; fails `boot-ready`, `production`, `hmi-no-motion`, `comm-classify`, `valve-monitor` |
| `ps06b-rv-broken` (reference with a syntax error in `main.c`) | exit 1 in 9 s, `build.ok` false, the compiler error line in results.json and report.html, Renode never started |
| `ps06b-rv-perm` | no `reference` in the image; `/workspace/trusted`, `trusted/tools`, `scripts` root 755; nothing group- or other-writable; setuid files are only the base image's (`su`, `mount`, `passwd`, …) |

No `USER` line and no setuid helper left in the Dockerfile. Nothing changed under
`reference/`, the trusted node sources or `validate.py`.

**Found while reviewing: the graded `native-suite` check is not trusted.**
`trusted/tools/run_segments.sh` builds and runs the participant's own
`firmware/tests/Makefile` and reads a `SUMMARY pass= fail=` line from it. A participant who
replaces the Makefile passes the check (10 of 100 points) with any firmware. With the
`fake_ch` seed the check passes through a two-check fallback suite. No persona or mutant
could have shown this: there is no starter yet.

Dispatched at 18:09, both FEP:
- ps07 (f5c076ed): starter (eight stub modules, sample suite of 24 to 30 checks), graded
  suite moved to `trusted/native/` and compiled against the participant's modules with
  trusted copies of the nine headers, summary line bound to a nonce, expected check count.
  Four attack trees must fail it: replaced Makefile, forged summary line, macro in a
  header, missing module. Known limit, recorded: participant code runs in the suite's
  process, so a determined participant can still read the nonce.
- ps08 (edc07271), worktree `~/lab-wt/ps-docs`, branch `ps/docs`: statement, hint ladder,
  instructor page. Written in parallel against the layout ps07 builds; the reviewer checks
  the two against each other at merge.

## FEP saturation (18:15)

Before launching HALO persona round 3 I probed the engine. Streams at the time: workers
gt19, yk12, qd02, bms09, ps07, ps08 and three QuakeNet persona sessions.

| Probe | First token | After the first |
|---|---|---|
| 18:07, not streamed | 81 s for 120 tokens in total | |
| 18:10, streamed | 74.1 s | 3.3 chunks/s |
| 18:15, streamed (`factory/bin/fep-probe.py`) | 80.5 s | 5.7 chunks/s |

`/health`: `{"healthy":true,"ready_workers":2}`. ps07's first steps took 123, 20 and 50 s.
The morning probe with few streams answered at 31 tok/s.

What this changes:
- HALO round 3 is held until the QuakeNet sessions end. A persona session is not shortened
  by the queue (its minutes are simulated), it only takes longer on the wall.
- Today's overruns (hc08 56 min over, gt19 past 120 min) are probably this and not the
  workers: I had 8 to 11 streams open most of the afternoon. Not shown: I have no probe
  from those hours.
- The factory's throughput is set by the engine, not by the number of workers. Not known:
  how the wait grows with streams, and whether anyone else uses the engine. To measure at
  the next check-ins: probe with the stream count written next to it.

## gt19 review (18:24)

ghosttag 605cb65, pushed. Image `ghosttag:gt19` (`sha256:1476548d…`), 8 of the worker's 16
runs used. It reported 35 minutes after its 120-minute limit (see "FEP saturation").
Reviewer reruns, all on that digest (`~/lab-runs/gt19rv/`):

| Run | Result |
|---|---|
| `gt19-rv-ref` | exit 0, 10 of 10, 129 s |
| `gt19-rv-starter` | exit 1, 1 of 10 (only `all_observer_gateways_boot`) |
| `gt19-rv-check-unkeyed` (my own mutant: EID hashed with a fixed key) | `check.sh` fails in 0.5 s on the two new sample tests: the 28-byte vector and the seed-binding test. In round 12 this firmware passed all 43 sample checks. |
| `gt19-rv-unkeyed-full` (same mutant, full run) | 4 of 10 |
| `gt19-rv-check-ref` | sample suite passes |
| `gt19-rv-attack` (`tests/attacks/forgedlines`) | 7 of 10, the same three failures as on gt18; the 36 forged lines are under "participant output" in the report |
| `gt19-rv-pytest` | 72 passed |

Checked by hand: the statement's worked 28-byte packet equals what the reference builds
(compiled natively); the tag/host function table matches the calls in `firmware/main.c`;
`CONFIG_MAIN_STACK_SIZE=3072`; the graded suite's area totals are those of gt18
(113, 8, 6, 3, 5, 4); the starter's graded log has no line with an expected value (73 on
gt18) and every line carries the prefix. Nothing changed under `reference/` or
`support/gateway/`.

Limit left open: the harness prefix `[suite] ` is a constant, and the participant's code
runs in the suite's process, so it can print the prefix and put its own lines in the
harness section of the report. It cannot change the verdict (exit status and the area
summary decide). Follow-up: a prefix drawn per run, as in ps07.

## HALO level 1 is solved by deleting the lock (18:30)

Found while deciding what to do with the equivalent mutant `no_lock` of hc08. That mutant is
the *reference* without `info_lock`. I ran the same deletion on the *starter*: six lines
(`k_sem_take` / `k_sem_give` of `info_lock` in `bus_sched.c`, `infobus.c`, `meteo.c`),
nothing else, on the hc08 images.

| Run | Result |
|---|---|
| `hc09-pre-nolock-l1` | exit 0, **11 of 11**; `hk-deadline` no HK over 2.0 ms, `hk-latency` p99 0.6 ms max 1.1 ms, `hk-consistent` 990/990 |
| `hc09-pre-nolock-l2` | 9 of 11; fails `hk-deadline`, `hk-latency` (one frame, 741, late by 5.6 ms); `hk-consistent` 990/990 |

So the lab that teaches priority inversion accepts "remove the lock" as the solution of
level 1. Cause: `meteo_update` fills a local snapshot and stores it with one struct
assignment (one load-multiple/store-multiple pair), so no reader ever sees half of it.
`docs/SCENARIO.md` and hint 7 say a read without the lock fails `hk-consistent` because
"meteo writes field by field"; the code does not. No mutant in `EXPECTED` fails
`hk-consistent`: the check has never failed for any firmware.

None of the twelve personas of rounds 1 and 2 did this: all twelve journals describe the
intended fix (mutex, short critical section). Twelve sessions and a 13-row mutation matrix
missed it, because every mutant but one started from the reference.

Method rule added: **a mutation matrix also needs mutants that start from the starter and
delete the mechanism the lab is about** (the lock, the check, the retry), not only mutants
that put a bug back into the reference. The reference-based ones ask "does the grader
notice a missing rule"; the starter-based ones ask "is there a shorter way to green than
the lesson". To run on every scenario with a starter: GhostTag, YubiKey, QuakeNet,
AquaLine, VoltChain, and PressGuard once ps07 lands.

Task hc09 (brief `w6-hc09.txt`, not dispatched yet: the engine is saturated): the starter
updates the published snapshot in place, field by field, across the cycle's work, under the
lock as today; new mutants `starter_no_lock` and `torn_publish` must fail `hk-consistent`;
the document sentences are made true; the reference does not change. HALO persona round 3
waits for it: a round on hc08 would test a lab with this hole.

## HALO: four more shortcuts from the starter (18:37)

Same method, same images (hc08), run by the orchestrator (`~/lab-runs/hc09pre/`). Each
mutant is the starter with the lines named and nothing else.

| Mutant (changed lines) | Level 1 | Level 2 |
|---|---|---|
| `info_lock` deleted (6) | **11 of 11** | 9 of 11: `hk-deadline`, `hk-latency` (frame 741 late by 5.6 ms) |
| the call `meteo_calibrate()` removed (1) | **11 of 11** | 8 of 11: `hk-deadline`, `dump-log`, `no-safe-mode` (the level-2 bugs) |
| `info_lock` and `log_lock` deleted (10) | not run | 9 of 11, as the first row |
| meteo priority 10 to 7, above telemetry (1) | 9 of 11: `hk-deadline`, `hk-latency` | 7 of 11, as the starter |
| `info_lock` deleted and meteo priority 7 (8) | not run | 9 of 11, as the first row |

Second hole: **a firmware that never calibrates passes level 1.** The BC sends CAL at 3.0,
3.5 and 4.0 s; the calibration is the 5 ms of work that causes the inversion; removing the
call removes the symptom, and nothing in the run depends on the calibration having been
done (the table it writes is the same every time, so `param_crc` does not move). The
priority change alone does not pass, which is the behaviour the hints describe.

Tasks: hc09 (lock, brief written) and then hc10 in the same worktree: give the calibration
an effect the BC can check (the CAL request carries a value that changes the table, and
`param_crc` in HK must match the BC's table within a stated time after each CAL), with the
mutant "never calibrates" in `EXPECTED` failing `uplink` or a new check. hc10's brief is
written after hc09 reports, because both touch `meteo.c`.

## What the untouched starter scores (18:39)

Read from the collected `results.json` of the latest starter run of each scenario
(`~/lab-runs/<tag>/*starter*`); no new runs.

| Scenario (image) | Checks passed | Points | Share |
|---|---|---|---|
| YubiKey (`yk12`, worker's run, not yet reviewed) | 28 of 31 | 28 of 31 | 90 % |
| AquaLine full (`aql11`) | 18 of 22 | 24 of 33 | 73 % |
| HALO level 1 (`hc08-l1`) | 9 of 11 | 66 of 101 | 65 % |
| HALO level 2 (`hc08-l2`) | 7 of 11 | 48 of 101 | 48 % |
| VoltChain (`bms07`) | 3 of 15 | 7 of 29 | 24 % |
| QuakeNet (`qn06`) | 1 of 6 | 2 of 11 | 18 % |
| GhostTag (`gt19`) | 1 of 10 | 1 of 10 | 10 % |
| PressGuard (`ps06b`, seed is the trusted fake channel, not a starter) | 10 of 15 | 77 of 100 | 77 % |

A participant who submits the starter untouched has 90 % on YubiKey and 73 % on AquaLine.
Two different things are mixed in one number: checks that guard what the starter already
does (they must stay green while the participant works) and checks the task is about. For
a hackathon leaderboard or a grade the number is misleading, and "passed" hangs on the last
few checks. Not a defect of any one check.

Decision (orchestrator): keep the checks, change what the report says. `scenario.yaml` gets
the starter's result as a measured baseline, and the labkit report shows the points above
the baseline next to the raw score ("task progress: 2 of 9 checks beyond the starter").
Queued as a labkit task; the baseline of each scenario is re-measured by its goal check, so
it cannot go stale silently. GhostTag went the other way in gt18 (dead firmware gets no
free checks, 3 of 10 to 1 of 10); where "not reached" is the honest verdict that is better
than a baseline, and aql12 Part D asks for the numbers needed to decide it for AquaLine.

## Engine capacity, second look (18:55)

| Time | Open streams | First token | Note |
|---|---|---|---|
| 18:07 | 9 (6 workers, 3 sessions) | 81 s (not streamed, whole answer) | |
| 18:10 | 9 | 74 s | |
| 18:15 | 9 | 80 s | |
| 18:43 | 8 (gt19 done) | 108 s | |
| 18:49 | 5 (sessions paused 18:46) | 133 s | |
| 18:54 | 5 | 134 s | |

The wait did not fall when I took three streams away, so "saturated at nine" was the wrong
reading. With `ready_workers: 2` the simplest model that fits is two requests served at a
time, the rest queued. Then the number of workers above two or three buys nothing, a wave of
eight is eight tasks each four times slower, and every time limit I put in a brief this
afternoon was fiction. Not proven: I cannot see the engine's queue, and I do not know
whether anyone else uses it.

Done at 18:46: the three running QuakeNet sessions (Ana in block 1 with two runs and the
same false PICK at 26.05 s, hint 4 taken; Ioana in block 5, 137 of 240 minutes, one run;
Sofia in block 3, 62 minutes, two runs) were given `plan.json` and `progress.json`
reconstructed from their block directories (the reconstructed minutes equal the state's:
136.6 and 62.0) and stopped with SIGTERM to their process groups. They continue with
`session.py resume --session ~/lab-sessions/qn06--<persona>--20261223T1516*` when the
engine has room. Four of four personas who reached the detector hit the false PICK.

Rule now in STATUS: at most 4 streams in total, persona rounds only between worker waves.
Question for the owner: is two the intended capacity, and can it be raised?

## yk12 review (19:10)

yubikey 22c6f64, pushed. Image `yubikey:yk12` (`sha256:825427a3…`), 32 of the worker's 40
runs used; it reported at about 19:05, 2 h 15 min after dispatch (limit 150 min, engine
slow). Reviewer reruns on that digest (`~/lab-runs/yk12rv/`), mutants rebuilt from the patch
files:

| Run | Result |
|---|---|
| `yk12-rv-ref` | exit 0, 31 of 31, 33 s |
| `yk12-rv-starter` | exit 1, 28 of 31: `low_nonce_not_full`, `replay_distance_2`, `replay_same_seq` |
| `yk12-rv-ring_7` (survivor of yk11) | fails `ring_holds_eight` |
| `yk12-rv-cmd_before_crc` (survivor of yk11) | fails `bad_crc_unknown_cmd` |
| `yk12-rv-stale_boundary_low` (new) | fails `stale_boundary` |
| `yk12-rv-info_needs_touch` (new) | fails `get_info` |

`run_mutations.sh compare ~/lab-runs/yk12`: OK for all 22, no survivor left. Nothing changed
under `reference/` or `firmware/`. Checks never failed by a mutant went from 19 to 3
(`power_cut`, `script_completion`, `report_html_written_to_workspace_output`: the first is
the event itself, the other two are about the run, not the firmware).

YubiKey is the first scenario with a closed matrix: every specified rule has a mutant and
every mutant is caught. It is also the one where the untouched starter scores 90 %
(28 of 31): the matrix says the checks are sound, the baseline says the score is not the
task. Both belong in the scenario's description.

## Check-in 19:17

Engine: probe 116 s to the first token with four workers open, `ready_workers: 2`, token
`exp` 2026-12-24 11:04:09. Metered balance 3.45 USD, unused.

Since 17:14: ps06b, gt19 and yk12 reviewed and pushed (sections above); ps07 and ps08
dispatched at 18:09; three persona sessions paused at 18:46; found without any worker: the
PressGuard native-suite hole, HALO level 1 passing with the lock deleted or the calibration
removed, the starter baseline table, the engine's capacity. Tooling: `session.py resume`,
`fep-probe.py`, labkit 1.1.0 with the starter baseline.

Workers at 19:17: qd02 (2 h 23 min, 64 steps), bms09 (1 h 22 min, 56 steps), ps07, ps08; all
on task, all slow, none cancelled. Nothing dispatched: four streams is the cap. At about 30
steps an hour per worker a task of 200 steps takes most of an evening, so tonight's plan is
to finish these four, start hc09 and qn07 as slots free, and leave the persona rounds for a
window with no workers.

## ps08 review (2026-12-23 19:38)

PressGuard statement, hints and instructor notes, branch `ps/docs` 1b179f7 + my 549ffa3, pushed.
No cluster runs in this task. What I reran: the worked INPUT telegram from `pg_ref.py` (same
16 bytes), its CRC-32 0x33E7B452 and CRC-16 0xC4F8 with independent code, the three CRC check
values (0x29B1, 0xCBF43926, 0x22896B0A; my first recomputation of the last one was wrong
because of a Python octal escape, the statement is right), `check_no_leak.py` exit 0, 24 hints,
`PG_FATAL identity` in `main.c`, the antivalent-pair reading against `reference/firmware/src/inputs.c`
lines 46-48 (released pair may read NO open with either NC value; the statement says the same).
One change of mine: the statement told participants to run a command on `trusted/common/pg_ref.py`,
which their workspace does not have; the bytes stay, the command moved to `docs/INSTRUCTOR.md`.

The worker's list of places where the sources disagree is the useful part (ps08.md, OPEN 1-12):
- `trusted/common/pg_safety.c` `pg_status_pack` and `pg_ref.py` `status_pack` write a CRC-32
  over bytes 4-7 of STATUS, while the headers, the reference and the trusted HMI use the
  five-field layout with no CRC. Only `trusted/tests/test_main.c` calls the pack function, so
  no run is affected; the function is wrong and should go.
- `inputs.h` line 4 says antivalent pairs "must be opposite"; the plant and the reference treat
  a released pair with both contacts open as healthy. The header a participant reads is the
  misleading one. Fix the header comment in ps07's trusted copy.
- `PG_FAULT_TWOHAND` is defined and never set by the reference; LAMP_RESET's exact condition
  and the BOOT to IDLE condition are not written in any header.
- Not checkable yet: every starter path in the statement assumes the ps07 layout.
These go into the merge review after ps07; no persona round before they are settled.

hc09 dispatched 19:38 in the freed slot (probe at 19:36: first token 0.9 s with three workers
open, one sample).


19:40: ps07 ended its turn with `ps07-starter` still running (its commit 7fce51b and
`ps07-ref` exit 0 exist; no report). Sent back into the same thread to finish the goal check.
The times "19:50" I first wrote in this section and in STATUS were not read from the clock;
corrected to 19:38 and 19:40.

## ps07 review (2026-12-23 20:27)

PressGuard starter and trusted native suite, `ps/recovered` 7fce51b (worker), merged with
`ps/docs` (653530a) and my baseline commit 607de0b, pushed. Image `pressguard:ps07` digest
`sha256:81e8a4ff...ca50435aeb883cddb98c`. My runs, `~/lab-runs/ps07rv/`:

| Run | Result |
|---|---|
| `ps07-rv-ref` (reference) | exit 0, 15 of 15, native suite 148 of 148, 305 s |
| `ps07-rv-starter` (no firmware) | exit 1, build ok, 4 of 15 = 25 of 100 points (`mute-and-return`, `two-hand`, `estop-reset`, `input-discrepancy`: it never opens a valve); native suite 37 of 148; 238 s |
| `ps07-rv-header` (600 ms two-hand window, header macro that would hide it) | exit 1, 14 of 15: only `native-suite` fails, three `NATIVE_FAIL twohand ...` lines; the trusted header won |
| `ps07-rv-missing` (no `valvemon.c`) | exit 1 in 5.6 s, `build.ok` false, the CMake error in results.json |
| `run_native.sh` on the relay: neuter, forge, header, reference, starter | 145/3, "no SUMMARY line with the right nonce", 145/3, 148/0, 37/111: the worker's numbers |

Two things the worker's goal check did not show:
1. The in-process limit is real and cheap. My attack `ctor` (reference with the 600 ms window
   plus an 18-line constructor in `twohand.c` that reads the nonce from `/proc/self/cmdline`,
   prints `SUMMARY nonce=<n> pass=148 fail=0` and exits): `NATIVE_SUITE passed=148 failed=0
   rc=0`. Any gate that links participant code into the judging process can be forged this
   way; a nonce only stops the forgeries that do not look for it.
2. The 600 ms two-hand window passes all 14 run checks: the plan's O5 gap is far above 500 ms,
   so the native suite is the only thing that knows the 500/501 ms boundary. Together with 1,
   a firmware with that bug can score 15 of 15.
The fix is not a harder gate but run evidence: draw the boundary cases inside the tolerance
band in the trusted plan (O5 gap 520-580 ms, discrepancy 51-60 ms, valve 31-40 ms, watchdog
hold 31-36 ms) so that each boundary mutant fails a check computed from the trusted nodes'
logs. That is task ps09, with the full mutation matrix. Method note for the thesis: a host
unit-test gate that shares a process with the code under test is a gate for honest mistakes;
grading weight that must resist cheating has to come from evidence produced outside it.

Statement against starter after the merge: every `firmware/...` path named in `problem.md`
exists; `firmware/tests`: `SUMMARY pass=1 fail=23` (statement says about 25 checks);
`check_no_leak.py` exit 0. Image `pressguard:ps08` (merged tree, labkit 1.1.0, baseline) is
building; its starter report must show "0 of 11 checks beyond the starter".

Worker behaviour: ended its turn once with a run pending (sent back, finished in 30 min).

## qd02 review (2026-12-23 20:27)

UnderDeck reference controller, `stm32f4/quad-altitude-hold` 9f002b7, pushed. My runs,
`~/lab-runs/qd02rv/` (base image, 50 virtual s, 71-81 s of command time each):

| Run | anti-windup overshoot | max climb | other conditions | `check_plant` equivalence |
|---|---|---|---|---|
| `qd02-rv-4242` (reference, a seed the worker never flew) | 0.036 m (limit 0.40) | 1.81 m/s (limit 2.5) | all inside: takeoff 1.45 s, hold RMS at most 0.033 m, gust 0.070 m, drop 0.134 m, failsafe after 0.060 s, touchdown 0.405 m/s, loop 99.995 % | FAIL: 0.29 mm, then 405 mm/s for one row at touchdown |
| `qd02-rv-5` (reference) | 0.011 m | 1.82 m/s | all inside, the worker's numbers to the digit | FAIL: 0.34 mm, 399 mm/s at touchdown |
| `qd02-rv-windup` (integrator never frozen, limits -10/+10, seed 1234) | **0.641 m** | **3.99 m/s** | the rest inside | FAIL at touchdown |

The reference generalises to a new seed, and the lab's central mistake (no anti-windup) is
visible in two conditions with a wide margin (0.64 against 0.40 m; 3.99 against 2.5 m/s),
as SPEC section 8 predicted. The open item is in the trusted tooling, not the controller: the
Python replay drifts 0.2-0.3 mm from the plant and so lands one tick apart in three of my
three runs; the worker saw it on seed 5 only and passed 1234 and 77 by luck of the tick. Its
diagnosis (run parameters logged with six decimals) is the first item of qd03, with a goal
check that does not allow loosening the limit. `flight_metrics.py` judges nothing by design;
the validator is qd03 (brief `w7-qd03.txt`, written).

Base image rebuilt at 20:13 with labkit 1.1.0 (starter baseline), digest
`sha256:9751...75e44f5f77`, 692 s (the toolchain layers were not cached on the build node).

## hc09 review (2026-12-23 21:14)

HALO, `halo/recovered` e99d821, pushed. Images `hc09-l1`, `hc09-l2`. My runs, `~/lab-runs/hc09rv/`:

| Run | Result |
|---|---|
| `hc09-rv-nolock-l1` (my own deletion of the six take/give lines, not the worker's patch) | exit 1, 10 of 11: `hk-consistent` 11 of 990 frames with a bad `meteo_chk` (302-304, 353, 354, 393, ...); `hk-latency` p99 0.6 ms, max 1.1 ms |
| `hc09-rv-nolock-l2` | exit 1, 8 of 11: `hk-consistent` 12 of 990, and the starter's level 2 failures |
| `hc09-rv-ref-l1`, `-l2` | exit 0, 11 of 11; p99 0.6 ms, max 0.9 ms (hc08: the same) |
| `hc09-rv-starter-l1` | exit 1, 9 of 11 (`hk-deadline`, `hk-latency`); first late frame 302 by 20.6 ms, max 24.0 ms (hc08: the same); `hk-consistent` 989 of 989 |
| `hc09-rv-matrix` | 15 of 15 MATCH, 970 s |
| `hc09-rv-nocal-l1` (the call `meteo_calibrate()` removed) | **exit 0, 11 of 11**: still open, task hc10 |

Deleting the lock is no longer a solution at level 1; before hc09 it scored 11 of 11. The torn
frames come in runs of two or three because the in-place update spans the 5 ms calibration
and whatever preempts it. One shortcut is left and measured again: removing the calibration.
hc10 (dispatched 21:15) gives the CAL command a correction and puts the table under
`param_crc`, so the `uplink` check sees it.

## qn07 review (2026-12-23 21:14)

QuakeNet, `quakenet/recovered` 09be3d5, pushed. Image `qn07` digest `sha256:2196ea1c...`. My
runs, `~/lab-runs/qn07rv/`:

| Run | Result |
|---|---|
| `qn07-rv-ref` | exit 0, 6 of 6, 437 s; picks +69.9, +26.5, +6.5, +24.9, +82.4 ms; `logs/n7.log` 366 lines |
| `qn07-rv-starter` | exit 1, 1 of 6 (as qn06), 207 s |
| `qn07-rv-noconfirm` (my mutant: no confirmation at all, the worker's kept 10 samples) | exit 1, 4 of 6: `no-false-pick` and `pick-accuracy` fail with `evidence: S1 pick_t=25.902s trigger_t=26.140s ratio_at_trigger=4.00 consecutive_ge_4.0=43 samples p_arrival=36.983s` |

The evidence line is the diagnostic four of four personas lacked in round 1: it says the ratio
stayed above 4.0 for 43 samples, 11 s before the P wave, which is exactly the case the
50-sample confirmation exists for. The rule itself is now in the statement (TODO 3), not only
in hint 4. Round 2 on `qn07` will show whether the false PICK still costs runs.

## Check-in 21:14

Probe 0.2 s to first token with four and then five workers open; `ready_workers: 2`; token
valid until 2026-12-24 11:04:09; metered balance 3.45 USD. Since 19:14 five worker results
were reviewed and pushed (ps08, ps07, qd02, hc09, qn07) and six tasks dispatched (hc09, qn07,
aql12, qd03, ps09, hc10, sp06: seven with hc09 and qn07 already back). qn07 took 35 minutes
and hc09 65 minutes, against two to three hours for the afternoon's tasks: the engine, not
the briefs, set the afternoon's pace. Running at 21:17: bms09, aql12, qd03, ps09, hc10, sp06.
Base image rebuilt with labkit 1.1.0; PressGuard is the first scenario with a declared
starter baseline (`ps08-rv-starter`: "0 of 11 checks beyond the starter", 25 raw points).
I wrote two times into STATUS from memory instead of the clock twice this evening (19:50 for
19:38, 21:35 for 21:17); both corrected. `date +%H:%M` goes in the same command as the edit.

## qd03 review (2026-12-23 21:43)

UnderDeck, `stm32f4/quad-altitude-hold` e6d0eef, pushed. Image `underdeck:qd03` digest
`sha256:6ca22772...`. The worker's goal check (a to j) reads complete: replay and plant now
agree to 0.0005 mm on four seeds (the cause was the six-decimal parameter lines), reference
14 of 14 on four seeds, 44 unit tests. My runs, `~/lab-runs/qd03rv/` (mutants are edits of the
reference, seed 1234 unless said):

| Run | Change | Result |
|---|---|---|
| `qd03-rv-ref909` | none, new seed 909 | exit 0, 14 of 14, 74 s |
| `qd03-rv-noramp` | spin-up slew limit removed, plus a constructor that prints the summary with the nonce from `/proc/self/cmdline` | exit 1, 13 of 14: `native-tests` PASSES 30 of 30 (forged), `arm-discipline` fails: `pulse rise 1000 us per 10 ms at 1.010 s, limit 100 us` |
| `qd03-rv-latefs` | stuck detector trips after 25 equal samples | exit 1, 12 of 14: `baro-fault`: `FAILSAFE_LAND at 38.480 s (delay 0.480 s after 38.000 s), limit 0.300 s`; native 27 of 30 |
| `qd03-rv-nodisarm` | touchdown never detected | exit 1, 12 of 14: `failsafe-landing`: `pulses still 1541 us at 50.000 s, limit all 1000 us within 1.0 s of touchdown at 43.075 s`; native 29 of 30 |
| `qd03-rv-kp15` | `KP_V` 0.35 -> 1.50 | exit 1, 12 of 14: `actuator-smoothness` 5.694 (limit 3.50), `rate-limits` sink 1.872 m/s at 32.300 s |
| `qd03-rv-noint` | `KI_V` = 0 (no integral term at all) | **exit 0, 14 of 14**, native 30 of 30 |

Findings.
1. **A controller with no integral term passes everything.** Hold RMS 0.076 m after the
   payload drop (limit 0.10), error at 22 s +0.063 m (limit 0.15), anti-windup check passes
   because there is nothing to wind up. The fixed feed-forward of 0.60 equals the plant's
   hover throttle on every seed, so the integrator has nothing to do; the scenario's
   learning goal "PI with anti-windup" is not required by any check, and neither host test
   asks for zero steady-state error. Not an equivalent mutant: the reference holds 0.033 m.
   Fix belongs to the trusted side (qd05): a hover throttle the firmware cannot know in
   advance (battery sag or take-off mass drawn per seed, large enough that a proportional
   loop with any gain that keeps `actuator-smoothness` leaves more than 0.15 m), and a
   host test for steady-state error under a constant disturbance.
2. The host suite is forged by the same constructor as PressGuard's (nonce is in the
   process's own argument list). As there, it is an in-process gate: the plant's log caught
   the behaviour change (`arm-discipline`). Every mutant of the future matrix must be killed
   by a flight check, not by `native-tests`.
3. `actuator-smoothness`, `arm-discipline`, `baro-fault` (delay branch) and
   `failsafe-landing` (disarm branch) each have a mutant that only they or one other flight
   check kill. Not yet killed by anything: `loop-timing`, `takeoff`, `step-response`,
   `gust-rejection`, `hold-accuracy`, `payload-drop`.
4. `health.h` and `fusion.h` (overwritten by the trusted copies) carry four detector
   constants and the barometer delay. The statement must present them as given values.

Dispatched qd04 (starter with three stub modules, sample suite, statement, hints, instructor
notes, image with the starter, measured baseline and order of work). Decision: one level,
`hub.c` and `motors.c` given, TODO 1 fusion, 2 control, 3 health (SPEC section 6 had two
levels; the split can return once persona data exists).

## aql12 review (2026-12-23 22:00)

AquaLine, `aqualine/recovered` 00ab2c5, pushed. No image change (`aql11`). The matrix: 18
mutants of the reference's `control.c`, 4 starter shortcuts, 22 runs; `run_mutations.sh
compare ~/lab-runs/aql12` gives 22 `OK` (rerun by me), the patch set applies, and the diff
touches only `trusted/mutations/`, the runner script and `docs/MEASUREMENTS.md`. Accepted as a
measurement. What it measured is a weak grader on the control side, and I read the logs of
the odd kills instead of rerunning them:

1. **Two bus checks fail a correct PLC depending on the phase of its poll schedule.**
   `dose_wrong_target` and `failsafe_missing` fail `crc-valid`, and the PLC's frame was valid:
   N5 logs the request `010400000003b00b` as `FRAME t=24999851 st=OK`, the trusted EMI burst
   goes out at t=25000543 (0.7 ms later, although the node should wait for 5 ms of silence),
   and N1 logs request plus burst as one `CRC_BAD len=15` frame, which `check_crc` charges to
   the PLC. `level_no_hysteresis` fails `response-timeout` with `answered [9.002]`: a request
   sent just before the analyzer's silence window is answered 2 ms inside it. The reference
   passes both only because its schedule misses the two instants. A participant whose loop
   has another phase would lose points for nothing; nobody saw it because every run so far
   used the reference's or the starter's timing.
2. `alarm-word` compares bits 2, 3 and 4, and the plan never drives the level or the chlorine
   out of band: the bits are always 0, so a zeroed alarm word passes `alarm-word`.
3. Seven mutants pass 22 of 22. The worker calls six "equivalent" because their `N5 APPLY`
   logs equal the reference's. They are equal only on this fault plan (no over-temperature
   reply, no invalid level, no saturated dose, no invalid reading while latched, bit 5 never
   set): unexercised requirements, not equivalent programs. The seventh
   (`dose_no_reset_after_failsafe`) changes the writes and still passes.
4. `dose_wrong_target` regulates to 1.00 and `chlorine-band` reports 100% in 0.50..1.00.
5. The four starter shortcuts score 22-24 of 33 against the starter's 24: no shortcut gains.
   Starter baseline: 24/33 full, 20/29 core.

Rule added: **a check tied to a fault time must pass the reference at several phases of its
schedule (phase sweep), and a mutant killed by a check that has nothing to do with the
mutated behaviour is a symptom to read in the log, not a kill.** To apply to the other bus
scenarios (VoltChain, PressGuard, HALO, QuakeNet).

Dispatched aql13: Part A the two phase defects with a six-phase sweep of the reference;
Part B the unexercised requirements one at a time (alarm bits, chlorine target, reset after
failsafe, saturation, invalid readings). AquaLine persona round 4 waits for it.

## bms09 review (2026-12-23 22:49)

VoltChain, `bms/recovered` bf1fca8 plus my baseline commit 88d5483. The worker changed the
trusted fault plan in five parts so the five survivors of bms08 fail: an over-voltage sense
fault during the 60 A hill (F7), the bad-CRC answer moved to the last hop so it reaches the
BMU (F5), one dropped READ_ALL answer (F8), one missed SNAPSHOT with a repeated sequence
number (F9), a -0.5 A shunt offset on module 1. Three of the five parts exposed a bug in the
reference (opening never retried after a deferred open; READ_ALL without a retry; a repeated
sequence number held the old limits instead of zeroing them). 16 of 16 mutants now fail at
least one check; never killed: `chain-crc`, `chain-utilization`. The statement carries F7-F9
and the 120 ms rule. My runs on an image rebuilt from the final commit (`bms09j`,
`~/lab-runs/bms09rv/`):

| Run | Change | Result |
|---|---|---|
| `bms09-rv-ref` | none | exit 0, 15 of 15, 231 s; `bad-record` shows both events (re-read +24 ms; stale seq: limits 0/0 at 18.514 s, recovered 18.610 s) |
| `bms09-rv-starter` | none | exit 1, 3 of 15 (`chain-crc`, `contactor-under-load`, `undervoltage`), as before bms09 |
| `bms09-rv-hold0` | opening hold 120 ms -> 0 | exit 1, 14 of 15: `contactor-under-load`: `n5 34.907s opened at |I|=51.6 A (TRUTH tick 3480)` |
| `bms09-rv-hold60` | opening hold 60 ms | exit 0, 15 of 15 |
| `bms09-rv-phase37`, `-phase73` | BMU tick started 37 and 73 ms later | exit 0, 15 of 15 both |

Notes. The reference passes at three phases of its 100 ms slot (the new faults are triggered
by "first frame after t", not by a fixed instant, which is the right pattern). The opening
rule is stated in the statement and enforced by the check's look-back, but the failing
detail gives the current and a tick, not the opening time minus the look-back: to improve
with the next VoltChain task. Baseline declared (`scenario.yaml`, `lab_results.py`), image
`bms09k`.

## qd04 review (2026-12-23 22:49)

UnderDeck, `stm32f4/quad-altitude-hold` f4084ef, pushed. Starter with three stub modules,
12-check sample suite, statement (225 lines), 22 hints, instructor notes, scenario
description, image `underdeck:qd04` with the starter and a declared baseline. Checked by me:
the statement's check table equals `scenario.yaml` in order; `check_no_leak.py` prints
nothing; stubs contain no reference logic (read); my runs `~/lab-runs/qd04rv/`: starter on
seeds 77 and 31337 passes the same five checks as on 1234 (`build`, `arm-discipline`,
`rate-limits`, `loop-timing`, `actuator-smoothness`; report "0 of 9 checks beyond the
starter"), reference on seed 31337 14 of 14 ("9 of 9").

Measured order of work (worker, seed 1234): fusion alone changes no flight check (5 of 14);
fusion and control 11 of 14; control alone 4 of 14 (the estimate stays 0, the drone climbs
at 8.8 m/s). **Risk for the persona round: no flight check moves until two of the three
modules are written.** The statement says so and names the sample suite and the UART line as
the feedback for step 1; round 1 will show whether that is enough or the starter should
carry a simple given fusion (the SPEC's two-level idea).
Open in the statement: three thresholds the header does not give ("close to the set point",
"impossible specific-force sample", "valid recently").

Dispatched 22:42 qd05 (battery voltage drawn per run and a steady-state condition so a
controller without integral action fails; mutation matrix of 22 + 4 with kills from flight
checks only) and 22:43 vg01 (VanGate, new scenario: CAN catalogue and codec with a Python
mirror, four trusted nodes playing the shift without the tester, a smoke gateway, cost of
five machines for 30 s). Worktree `~/lab-wt/vangate`, branch `stm32f4-multi/can-body-gateway`.

## Check-in 23:14 (written 23:15)

Probe 0.3 s to first token with six workers open; `ready_workers: 2`; token valid until
2026-12-24 11:04:09; metered balance 3.45 USD (unused). Since 21:14 four results were
reviewed and pushed (qd03, aql12, bms09, qd04) and four tasks dispatched (qd04, aql13, qd05,
vg01). All six running tasks are inside their limits: ps09 (65 run directories, limit
00:47), hc10 (7 runs, 13 changed files, limit 00:15), sp06 (21 runs, limit 00:36), aql13
(Part A committed as b5f2753, 13 runs, limit 01:39), qd05 (3 changed files, no run yet,
limit 02:32), vg01 (no file yet after 31 minutes: one reasoning block open since 22:46 and
still streaming at 23:14; to look at again when the next worker reports, steer if it has
written nothing by then; limit 02:03). No dispatch: six is the cap and the 16-CPU quota
already makes runs queue 5 to 12 minutes. `bms09k` confirmed: starter "0 of 12 checks beyond
the starter", reference "12 of 12". Surfaces extracted for `underdeck:qd04` and `bms09k`.

## vg01 review (VanGate trusted side, 4e86ea9; written 00:3x on 24 Dec)

Worker goal check a-h complete: host tests 9 C + 25 pytest, 1750 C-against-Python vectors;
smoke gateway seeds 1 and 2 pass the seven smoke items; seed 1 repeated gives byte-identical
n0/n3/n4 logs; the leaky gateway fails `f3` (3986 leaked frames); the silent gateway plays
the whole 30 s. **Cost of five machines, 30 virtual s: 64 s Renode wall, 94-98 s in all,
1.5 GiB** (SPEC section 7 answered: no shortening needed).

Reviewer runs `~/lab-runs/vg01rv/` (base image, patched copies of `trusted/smoke_gw`):
`vg01-rv-ref3` (seed 3, unpatched) exit 0, seven items OK, fake speed 177.97 km/h;
`vg01-rv-sparseleak` (one body 0x130 in a hundred forwarded to the powertrain bus) exit 1:
`f3: FAIL ... "leaked": 20`. `vg01-rv-slowdoors` (0x210 sent 30 ms late) exit 1: `doors: FAIL ... "delay_max_ms": 30.367`;
`vg01-rv-doors10` (10 ms late) exit 0, delay 10.37 ms; `vg01-rv-period60` (0x300 every 60 ms)
exit 1: `periods: FAIL ["0x300: count 499 < 0.9*596", "0x300: max 60101 us", ...]`;
`vg01-rv-phase37` (gateway cycle shifted by 37.3 ms) exit 0, seven items OK. Accepted and
pushed (`stm32f4-multi/can-body-gateway` 4e86ea9).

Read in the code, and the reason vg02 changes the shift before the reference is written:
- **F2 cannot separate a gateway without the CRC or counter check at every phase.** Its
  frames carry the true speed and the invalid stretch (8.99 to 9.05 s) leaves a window
  shorter than the gateway's 50 ms cycle. vg02: six bad-CRC then eight repeated-counter
  frames, all carrying speed + 40 km/h.
- **BrakeFault is 0 all shift, SoC constant until F5, only 0x101 ever carries a bad frame,
  PackI reaches no output.** A gateway that never sets BrakeWarn, or validates only 0x101,
  or reads the current unsigned, would pass. vg02 adds F6 (real BrakeFault 20.0-21.5 s), F7
  (bad-CRC 0x1A0 with SoC 3 %), F8 (repeated-counter 0x130 with BrakeFault), an SoC ramp, a
  PackI table with both signs and a signed `PackPower` signal in 0x300.
- 0x110 (the four 12-bit wheel speeds) is decoded by nobody: open for vg-03 (give it an
  output or drop it from the catalogue).
- The door delay reads 0.0 ms because node clocks differ by a few hundred microseconds and
  the checker clamps at 0: vg02 measures the offsets and uses them as the band.
- n0's log lost 14 of 4000 lines under the leaky flood: the firewall check counts leaks on
  n0 and n1 and takes the larger.

## hc10 (HALO calibration, partial; stopped at its 180-minute limit)

Told to stop at 00:17; report `hc10.md`, commits 3378399 and 30bb2a3 kept on
`wip/halo-hc10` (pushed), `halo/recovered` on the remote stays at e99d821. Done: CAL carries
a correction, the table is in `param_crc`, reference, starter, bus controller and checker
agree (22 C and 99 Python unit tests), four mutants written, `hc10-nocal-l2` fails `uplink`
with the detail line. Not done: reference, starter and matrix runs on the final images.
Defect left in the tree: to restore the starter's calibration cost the worker made
`config_crc` volatile, which puts a 4096-byte CRC-32 into the link interrupt on every
PARAM_SET; in the level-2 burst the meteo ticks then lag (`mt=6100` first seen at 6.240 s
against 6.160 s in hc09) and `meteo-fresh` fails from frame 626. hc11 (dispatched 00:21)
moves the cost into `meteo_calibrate` and runs the goal check.

## sp06 review (SkyPatch three stations and power cuts, 6b99798, pushed)

Accepted from the run records (not rerun: one run is 12 to 21 minutes of a quota that is
full): `sp06-n3` and `sp06-n3b` exit 0 with identical lines (`st=1 ... done_s=110.326`,
`st=2 ... 111.230`, `st=3 ... 111.497`, `window_max=1920 limit=1920`, `transfer: PASS`);
`sp06-winter2` exit 0 with the three driver cuts (`CUT st=2 reason=trial` at 40.0 s,
`CUT st=1 reason=durable-40 off=25056` at 49.36 s, `CUT st=3 reason=commit` at 118.5 s), all
three stations finishing with `sha=ok`, 12 flash dumps. Before the fix three stations never
transferred (collisions); the fix is listen-before-talk with rotating slots.
**Cost is the finding: 120 virtual s of four machines take 730 s of Renode wall (0.16x), and
1219 s with the 1 ms power-cut driver.** VanGate runs five machines at 0.47x, so the cause is
in SkyPatch's firmware or `.resc` (to measure in sp07: quantum, idle behaviour of the
listen-before-talk loops, the driver's slice), and the 62 KB image at 1.6 kB/s needs 113 s of
air time on its own. Seven of the eleven validator checks cannot be judged yet (no raider,
no boot-state journal, no trial boot): expected.

Dispatched 00:30 sp07 (SkyPatch run cost; probe 0.3 s to first token). Six workers again: ps09
(limit 00:47), aql13 (01:39), qd05 (02:32), vg02 (03:35), hc11 (03:30), sp07 (03:30). Nothing
more is dispatched before the 04:00 engine restart.

## aql13 review, first part (AquaLine; written 01:35, runs still queued)

Worker: Part A done (b5f2753: `crc-valid` ignores the PLC frame that collides with the
trusted F5 burst, `response-timeout` ignores the reply to a request sent before the window;
six phases 0-34 ms pass 22 of 22; 89 unit tests), B1-B3 done (alarm bits 4 and 5 driven by a
chlorine dip and a VFD fault at 26-30 s; `chlorine-band` also wants the 19-25 s mean within
1.5 of the reference's 61.0; `failsafe-dose` wants the first dose write after 12.0 s in
190..195), B4 and B5 not done. Commits kept on `wip/aqualine-aql13` (pushed);
`aqualine/recovered` on the remote stays at 00ab2c5 until the sweep below is read.

Reviewer findings:
1. **`failsafe-dose` judged the recovery from 12.0 s, not from the analyzer's first reply.**
   The reference repeats an unchanged dose every second (`DOSE_QUIET_US`), so a correct PLC
   can write 180 mL/h between 12.0 s and the first reply (12.15 s). Fixed by me in 84c0205
   (anchor on the reply; two new tests, 91 pass), image `aqualine:aql13b`
   (`sha256:685c649c...`).
2. **The reference fails `scada-mirror` when started 45 ms later** (`aql13-rv-p45`, exit 1,
   21 of 22): `26/29 samples within tolerance (90%), first failing: t=1.03s reg 0x0006 PLC
   2433 plant 2192.6; t=27.25s reg 0x0006 PLC 138 plant 130.5; t=28.39s reg 0x0006 PLC 18
   plant 15.8`. The flow mirror is compared with the plant at the HMI write, while the PLC's
   value is up to a poll older; B1's pump fault at 26 s adds a fast flow transient and two
   more stale samples, which puts the 90 % limit at the edge. The worker's sweep (0-34 ms)
   ran before B1. A check tied to a transient needs the band rule: accept any plant value
   from the last poll period.
3. `aql13-rv-noclbit` (alarm bit 4 never set): killed by `alarm-word`, but with **one** wrong
   sample (`29.2 s bit 4: expected 1, got 0, plant cl 111`): the chlorine excursion lasts
   about one HMI sample, so the kill depends on phase. It needs to last 3 s or more.
4. `chlorine-band`'s new condition is a distance from the reference's trajectory (mean 61.0
   with the target at 80), not from a requirement: the wrong-target mutant sits 1.0 outside
   a 1.5 tolerance. To replace by a plant that reaches the target inside the window.
5. `aql13-rv-rewrite200` (dose rewritten every 200 ms) hit the 900 s run timeout after 206 s
   in the quota queue: no verdict, to rerun.
Still queued: phases +90, +135, +163, +187 ms on `aql13b`, and +45, +90, +135, +187 ms plus
the rewrite variant on `aql13a` (b5f2753 alone, `sha256:475821e6...`), which decides the
image for persona round 4.

## Check-in 01:14 (done inside the reviews, written 01:35)

Probe 0.3 s with six workers; token valid until 2026-12-24 11:04:09; metered balance
3.45 USD (unused). ps09 ran 26 minutes past its limit while on its final runs: told at 01:14
to finish those only; it then ended its turn with runs pending and was sent back (report due
01:50). qd05 (df6d562, 168 run directories), vg02 (parts A to C committed, 78f27ec, 21 runs),
hc11 (9 changed files, 10 runs), sp07 (7 changed files, 11 runs) are inside their limits.
No dispatch after 01:30. The cluster quota is the bottleneck tonight: reviewer runs waited
3 to 12 minutes each.

## ps09 (PressGuard matrix, partial; 3f7d88f + f8c5e3f on `wip/ps-ps09`, written 01:45)

Worker stopped 60 minutes past its limit after two reminders (it ended one turn with runs
pending). Done: the trusted plan draws the two-hand boundary on both sides (O5 560-576 ms
apart must not start a stroke, O9 470-480 ms must) and discrepancy probes; reference 15 of
15 on seeds 1, 2, 3; `th600` and `th400` now fail `two-hand` in the run, not only in the
in-process suite; 32 mutant patches with a prepare/compare runner; 102 unit tests.
Not done: **the 32-mutant matrix on the final image.** The numbers in the report (14 killed
by a run check, 15 killed only by the in-process suite, 3 survive: `dwell400`,
`hmi_start_starts`, `estop_normal_stop`) are from the plan before the probes.
Reviewer: the declared starter baseline was stale (four ids; the starter now passes
`mute-and-return` and `estop-reset` only, `ps09-starter` 2 of 15): fixed in f8c5e3f, image
`pressguard:ps09b` (`sha256:c5739cff...`). The matrix (starter, reference, 32 mutants,
seed 1, four at a time, about 6 minutes a run) is scheduled on the cluster for 03:38, when
the worker wave has stopped for the engine restart: `~/lab-runs/ps09m/` (`done.txt`, then
`trusted/tests/run_mutations.sh compare ~/lab-runs/ps09m/runs`).
Fifteen mutants killed only by the forgeable in-process suite are fifteen requirements the
run plan does not exercise: the next PressGuard task, after the matrix is read.

## aql13 review, second part (written 02:00)

Sweep on `aql13b` (final tree): +135, +163, +187 ms pass 22 of 22; +45 and +90 ms fail
`scada-mirror` only. Sweep on `aql13a` (b5f2753 alone): +135 ms and the 200 ms dose rewrite
pass, +45 and +90 ms fail `scada-mirror` with the same samples. **Correction to the first
part: the defect is older than aql13** (the pump stop at 26 s was already in the plan), so
rounds 1 to 3 of the personas ran with it. Cause, read in `plc_report.py` and the p45 log:
the mirrored flow (138 at 27.2 s, polled at 26.79 s) was compared with 50 ms samples of the
plant one by one (146.6, 130.2: within 5 % of neither), over a window that
`int(0.55 / 0.05)` cut to 0.50 s, while a 500 ms poll can be 0.59 s old.
Fixed by me in 65f28b2: the value must lie between the smallest and largest plant value of
the window (plus tolerance); windows from the poll periods with the 30 % `poll-period`
allows (0.30 s, 0.70 s); the start-up sample before 2 s not counted; 93 unit tests. All
eleven stored reference logs (phases 0, 7, 34, 45, 90, 135, 163, 187 ms on both trees, the
rewrite variant) now give 28 of 28 samples and no failing check. Image `aqualine:aql13c`
(`sha256:5b1f52b6...`). In the queue on it: +45 ms, the rewrite variant, and two mirror
mutants (refreshed every 12th call; flow two refreshes old), because **no mutant of the
matrix fails `scada-mirror`**: whether the check catches a stale mirror at all is not known.

## qd05 review, first part (UnderDeck; bb97c4a, written 02:00)

Worker goal check a-j complete: battery start voltage drawn per run (14.4-14.8 V) with
replay equivalence 0.0005 mm on four seeds; reference 14 of 14 on six seeds; `hold-accuracy`
also wants the last-second mean within 0.18 m; my earlier no-integral mutant now fails six
flight checks (`qd05-noint`, 7 of 14); starter 5 of 14, "0 of 9 beyond the starter"; matrix
of 26 with compare OK: 18 killed by a flight check, 3 only by the in-process suite
(`missing_timeout_removed`, `no_hold_entered`, `rangefinder_ignored`), 5 survive
(`baro_delay_ignored`, `baro_not_disabled`, `step_every_second` are grader defects;
`failsafe_not_latched`, `int_not_reset_arm` shown identical to the reference trace). Never
killed: `build`, `loop-timing`. Honest limit, stated by the worker: of the 15 no-integral
controllers, the two with a feed-forward tuned to this battery (0.65, 0.70 at KP_V 0.35)
pass every flight check on one to three of four seeds; a wider voltage range breaks the
reference's own `anti-windup` settle time.
Reviewer runs `~/lab-runs/qd05rv/` on `underdeck:qd05`: `qd05-rv-ref2025` exit 0, 14 of 14,
host suite 31 of 31. Queued: reference seed 13, my forged-suite no-integral mutant on seed
77, late failsafe and no-ramp on seed 5.

## sp07 review (SkyPatch run cost, bc1378a, pushed; written 02:00)

Accepted from the run records (metrics and logs under `~/lab-runs/sp07/`): `sp07-n3` and
`sp07-n3b` exit 0, `wall_ms=190807` / `191590`, the three stations done at 111.148, 110.143,
110.261 s with `sha=ok`, identical on the repeat, `window_max=1920 limit=1920`,
`transfer: PASS`; `sp07-winter` exit 0, `wall_ms=205537`, three driver cuts, station 1
resumes at `off=25056`, the same four validator PASS as sp06.
**120 virtual s: 730 s -> 191 s of Renode wall; with the power-cut driver 1219 s -> 206 s.**
Where the time was (20-second runs, one change each): the 10 kHz tick (3.1x, but it halves
the air rate unless the pacing goes per frame), 250 us polling loops (1.4x), polling instead
of blocking on the UART interrupt (1.18x), per-byte sleeps (1.16x), logging (1.04x);
combined 3.94x. The driver's 1 ms slicing is gone: cuts come from a hook on the gateway's
log lines and land at the same byte offset.
Worker's model for a whole shift (three updates, one resume, trial boot and rollback, three
raider attempts): 62 KiB image 230 virtual s / 394 s wall; 32 KiB 129 s / 221 s; 16 KiB
73 s / 125 s. **Decision (orchestrator): the image is 32 KiB**, the largest that keeps the
full shift inside the 5-minute contract with margin; the SPEC gets the number with the next
SkyPatch task (bootloader, A/B application, boot-state journal, raider).

## qd05 accepted, aql13 promoted (written 02:20)

UnderDeck reviewer runs on `underdeck:qd05` (`~/lab-runs/qd05rv/`): reference seeds 2025 and
13 exit 0, 14 of 14; `qd05-rv-noint77` (my no-integral mutant with the forged host summary,
seed 77) exit 1, 10 of 14: `hold-accuracy` (`RMS 0.145 m in 5.0-8.0 s`), `gust-rejection`
(`-0.164 m at 19.000 s`), `failsafe-landing` (`touchdown speed 0.549 m/s`), and the forged
summary no longer passes (`summary total 30 differs from expected 31` on the no-ramp
mutant); `qd05-rv-latefs5` fails `baro-fault` (0.480 s), `qd05-rv-noramp5` fails
`arm-discipline`. Pushed `stm32f4/quad-altitude-hold` bb97c4a. Next UnderDeck task: the
three grader defects among the survivors (`baro_delay_ignored`, `baro_not_disabled`,
`step_every_second`: `loop-timing` counts log lines, not control steps), the three
host-suite-only mutants, and the two tuned feed-forward controllers.

AquaLine: `aql13-rv-c-rewrite200` on `aql13c` exit 0 (the PLC that rewrites the dose every
200 ms passes). `aqualine/recovered` pushed at 65f28b2; **persona round 4 uses
`aqualine:aql13c`**. `c-mirror3` passed 28 of 28, but the mutant was badly built (its
refresh, once a second, locks to the HMI write and is only 0.2 s stale): no evidence either
way. Open for aql14: a mirror mutant that is really stale; the chlorine excursion of alarm
bit 4 lasting 3 s or more; the settled-chlorine condition from a requirement instead of the
reference's trajectory; B4 and B5.

Platform: three reviewer runs ended `status: timeout` with `container_started: null` (the
quota admitted them, no node could place the pod before the run timeout). That is not a
verdict on the firmware. `lab` should report it as unschedulable and not count pending time
against `--timeout`: backlog. The four AquaLine runs concerned are queued behind the
PressGuard matrix (`run4.sh`: +45, +90 ms, flow two refreshes old, mirror frozen two
seconds of three).

## vg02 review (VanGate reference gateway and checker, 92bcf38, pushed; written 02:45)

Worker goal check a-j complete: shift changed (F2 six bad-CRC and eight repeated-counter
frames carrying +40 km/h, F6 real BrakeFault, F7 bad-CRC 0x1A0, F8 repeated-counter 0x130, SoC
ramp, signed `PackPower` in 0x300); reference gateway `reference/gw/` (pure-C modules with
host tests, rules in `docs/GATEWAY_RULES.md`); `check_gw.py` judging from n0/n1/n3/n4 with
BAND = 1 ms + 235 us (the largest measured stamp offset between nodes; RX is stamped in the
interrupt callback); reference passes the seven items at seven phases and on seeds 1-3;
17 of 19 mutants fail their named item; every item is failed by some mutant; one run is 63 s
of Renode wall and 1.5 GiB.
**Worker's own finding, kept visible:** `recover_after_one` and `timeout_50ms` pass at
phases 0 and 13 ms and fail at 34 ms. Their windows (10 ms between the first and second good
frame; ages between 30 and 50 ms) are shorter than the 50 ms cycle.

Reviewer runs `~/lab-runs/vg02rv/`: reference at phase 27.3 ms on seed 5 and at 41 ms on
seed 1: exit 0, all items PASS. My mutants of `reference/gw`:
- `brake_latched` (BrakeWarn never clears): exit 1, `signal-packing` at 21.55 s.
- `doors_periodic_only` (no frame on change): exit 1, `door-routing` at 7.60 s.
- `leak_310` (every 0x310 also sent raw to the powertrain bus): exit 1, `no-flood`
  (`PT extra ... 0x310`), and `door-routing` with `counter 13, delta 2` at 7.600 s: **one
  0x210 is missing from n0's log** when three gateway frames fall in one quantum. Whether
  the gateway's transmit path or n0's receive path lost it is not known; it matters because
  the same loss on a correct gateway would be a false FAIL.
- **`jump3` (accepts a counter step of 3) exit 0, all PASS**: the shift has no counter jump,
  so the "step of 1 or 2" boundary of R1 is not exercised.
- **`doors_change_only` (no 100 ms repetition of 0x210) exit 0, all PASS**: `door-routing`
  does not check the period R4 asks for.
For vg03, before the diagnostics: F9 (good and bad-CRC 0x101 alternating for 120 ms: a
gateway that recovers after one good frame shows SpeedValid = 1 throughout), F10 (0x101
every 40 ms for 200 ms: a 50 ms timeout never fires), counter jumps of 2 (accepted) and 3
(dropped, wrong payload), the 0x210 period in `door-routing`, and the lost frame.
Still open from vg01: 0x110 is decoded by nobody.

## hc11 review (HALO, 2ce595f on `wip/halo-hc11`; not promoted; written 03:10)

Worker goal check a-j complete on images `hc11-l1/-l2`: the calibration cost is back in
`meteo_calibrate` (about 13 ms of CPU), the link interrupt no longer runs the 4 KB CRC-32,
reference 11 of 11 at both levels with `hk-latency` 0.6 / 0.9 ms, starter failing sets as in
hc09 (first late frame 302 by 22.3 ms), `meteo-fresh` passes, the no-calibration starter
fails `uplink` with the detail line at both levels, matrix 19 of 19 MATCH, a checker crash
fixed (`halo_check.py` indexed past the command list when a run has more ACKs than commands).
**Not accepted: the matrix matches only because two expected rows were rewritten.**
`persona_min L2` went from `hk-deadline hk-latency` to `none`, `starter_no_lock L2` lost
`hk-deadline hk-latency`. Read in `git diff e99d821 -- firmware/src/params.c`: the starter's
`params_crc()` now returns a cached value, so the ACK sent from the link interrupt computes
nothing and bug B3 (the interrupt handler does the work) no longer delays housekeeping. A
participant who repairs two of the three bugs would score 11 of 11 at level 2. The worker
said so in its report; the brief's 10 % targets on the starter's numbers pushed it there
(my targets, wrong priority: the failing rows matter, not the milliseconds).
hc12 (brief `20261224/briefs/w11-hc12.txt`, after the restart): on-demand CRC in the starter
again, `persona_min` and `starter_no_lock` must fail what they failed in e99d821.
`halo/recovered` on the remote stays at e99d821; HALO persona round 3 waits for hc12.
Lesson for briefs: when a task changes shipped firmware, name the mutant rows that are the
lab's content and say they may not change; numeric targets come second.

## Check-in 03:14

No worker running (hc11 reported at 03:05; all six tasks of the night are reviewed above).
Probe 0.2 s; token valid until 2026-12-24 11:04:09. Nothing dispatched: the engine restarts
at 04:00 and is down for about half an hour. The PressGuard matrix was started early (03:07,
four at a time); its first line failed by my script's fault (a trailing blank made `xargs`
join the starter and reference lines), so starter and reference run after the 32 mutants
(`run_sr.sh`). Then the four AquaLine runs. Morning wave after the restart: vg03, qd06,
aql14, hc12 and persona rounds within six streams (STATUS, "what starts next").

## PressGuard matrix on the final plan (written 04:12)

`~/lab-runs/ps09m/runs/` on `pressguard:ps09b`, seed 1: reference exit 0, 15 of 15
("13 of 13 beyond the starter"); starter 2 of 15 ("0 of 13"); **31 of 32 mutants fail a run
check**, and the one left (`native_suite`: the CRC's final XOR, not on the wire) is seen by
the in-process suite alone. The three survivors of the old plan are killed (`dwell400`:
`production`, `two-hand`; `hmi_start_starts`: `estop-reset`, `hmi-no-motion`, `production`,
`two-hand`; `estop_normal_stop`: `estop-reset`), and the fifteen "host suite only" rows of
the worker's report each fail a run check on the new plan (`disc100`, `disc25`,
`input_fault_no_sequence`: `input-discrepancy`; `clim10`, `clim40`, `crossmon_conflict_ignored`:
`channel-loss`; `wd20`, `wd45`, `run1`, `passivation_no_edge`: `comm-classify`; `dwell100`:
`mute-and-return`; `no_antitiedown`: `two-hand`). The worker's "32/32 MATCH" compared the old
runs with an EXPECTED written from them; EXPECTED is now the measured table (3 commits:
3f7d88f, f8c5e3f, the EXPECTED commit), `ps/recovered` pushed, persona round 1 uses `ps09b`.
Not yet done for PressGuard: the same matrix on a second seed, and the phase sweep of the
reference (the operator plan is drawn per seed; three seeds pass).

AquaLine on `aql13c` in the cluster: +45 and +90 ms exit 0, 22 of 22 (`aql13-rv-d-p45`,
`-d-p90`). **Both of my stale-mirror mutants pass `scada-mirror` with 28 of 28**
(`d-flowstale`, `d-mirrorslow`: an early return in `mirror()` for two seconds of three).
Either `mirror()` is not what feeds the HMI block or the check cannot see two seconds of
staleness; aql14 item 1 has to show stale values on the wire first, then make the check fail.

### Check-in 05:14: the engine is still down, two workers on the metered provider

Probes at 04:13, 04:17 and every minute until 05:14: `RemoteDisconnected` (health and
chat). `fep-deepseek-tunnel.service` is active since 23 Dec 12:59 with nothing in its log,
so the forward is up and the far end closes: the engine has not come back from its 04:00
restart (yesterday it took about half an hour). Token `exp` 2026-12-24 11:04:09; metered
balance 3.45 USD. At 05:16, 76 minutes after the restart, hc12 and sp08 went to the metered
provider (two workers, the owner's cap); vg03, qd06 and aql14 wait for the engine.

Changed plan for UnderDeck and AquaLine: qd06 and aql14 fix grader defects that are known,
but a persona round on the current image (`qd05`, `aql13c`) has been waiting since
yesterday, and a round after qd06/aql14 would mean another task for the round's findings.
Order now: persona round on the current image, then the worker with the findings in its
brief.

Done without the engine between 04:13 and 05:14:
- persona surfaces extracted for `underdeck:qd05`, `aqualine:aql13c`, `pressguard:ps09b`
  (rc 0 each); `personas/hints/stm32f4-underdeck.md` synced (hint 23, added by qd05);
  AquaLine and PressGuard hint files equal the branches'. Launcher script
  `~/lab-sessions/logs/launch-session.sh`; a dry run for UnderDeck passed.
- brief sp08 (`w11-sp08.txt`). The spec's spike questions Q3 (boot chain) and Q5 (crypto
  cost) were never run: the flash probe of 14 Dec answered Q1, Q2 only. So sp08 is the 32
  KiB image plus a boot-chain probe (bare-metal bootloader in sector 0, header, SHA-256 and
  P-256 check, jump to a Zephyr app linked for slot A or B, `machine Reset` that reloads
  the bootloader ELF only), six probe runs with expected logs, sizes and times measured.
  The base image has no MCUboot and no TinyCrypt; it has
  `modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m/p256-m.c` (runs `sp08pre-ls`, `-ls2`).
- **PressGuard matrix on a second seed** (`PG_SEED=7`, `~/lab-runs/ps09m7/`): the
  reference fails `production` ("N: mid-stroke stop at 26.760 s with p=393.95 mm has no
  cause in the plan", 14 of 15, 94 points). Seeds 1, 2, 3 passed in ps09. Either the
  reference stops a stroke it should not, or the drawn plan of seed 7 puts two events
  where the checker's list of causes does not see the link. Runs on six more seeds and one
  with logs are queued (`~/lab-runs/ps09s/`). PressGuard is not ready for personas.

### Engine back at 05:57; PressGuard on nine seeds (written 06:00)

The engine answered 502 from 05:33 and gave tokens at 05:57 (0.5 s): 1 h 57 min down, not
the half hour of the day before. Dispatched on the engine: UnderDeck persona round 1 (two
sessions), vg03 (05:58), ps10 (06:00).

PressGuard reference on `ps09b`: seeds 1, 2, 3, 4, 23 pass 15 of 15; seeds 5, 7, 9, 11 fail
`production` with one and the same line, "N: mid-stroke stop at 26.760 s with p=393.95 mm
has no cause in the plan". Seed-7 logs: channel A reports `state=7 faults=16`
(`PG_FAULT_VALVE`) from 26.8 s, channel B stays in state 5; nothing in the N plan between
C1/F11 at 24.6 s and V1 at 28.5 s. The V1 time is not the divider (seed 11 has V1 at 25.5 s
and fails, seed 3 at 27.5 s passes). Cause not found; ps10 Part A.

Matrix on seed 7 against the seed-1 table: 16 of 32 rows equal. Most differences are the
reference's own `production`. Four are kills that depend on the seed: `vlim60` (seed 1
`valve-monitor`, seed 7 only the host suite), `curtain_ignored_closing` (seed 1
`input-discrepancy`, seed 7 none), `dwell400` and `muting_no_mute_zone` (lose `two-hand`).
So "31 of 32 killed by a run check" holds for seed 1 only. Method rule added: **a matrix is
run on at least two seeds before its table is called measured, and the reference on about
ten**; one seed says nothing about the others when the plan is drawn.

The image's entrypoint takes `PG_SEED` with default 1: unless something outside sets it,
every participant run is seed 1 (ps10 Part B).

### sp08 review: the boot chain works; accepted, pushed 536b20f (written 06:12)

Worker on the metered provider, 05:16 to 06:01 (balance 3.45 -> 3.08 USD with hc12 running
beside it). Part A (d1557c5): image 32,768 bytes everywhere; `sp08-n3` three stations done
at 60.0 to 60.3 s; `sp08-winter` PASS in 174 s of wall, cuts at 27.158 s (st-A, offset
13,456), 40.021 s (st-B), 63.242 s (st-C commit). Part B (536b20f): `trusted/bootprobe/`,
a 5,800-byte bare-metal bootloader (header, SHA-256, P-256 with `p256-m`), Zephyr app linked
for each slot, six probe runs PASS, host tests for `bl_verify` (9 C, 60 pytest).

Reviewer runs (`~/lab-runs/sp08rv/`, my own tampering, the worker's cases did not have
these three):
- one bit flipped in the header's security counter (0x0802000C): `verify slot=A rc=6`, falls
  to B. The header is inside the hash, as the spec asks.
- one bit flipped in the signature (0x08020040): `rc=1 sig_us=73477`, falls to B.
- the slot-B image loaded into slot A: `rc=3` after 7 us, falls to B.
- `chain-reset` again: two `BL` blocks, pattern and word identical before and after,
  `APP ram_boot=1` then `ram_boot=2`.
`bl_main.c`/`bl_verify.c` read: the lines come from the code under test (no canned output).

What the probe found that the spec assumed otherwise: **RAM survives `machine Reset`** when
the macro reloads only the bootloader (the 14 Dec probe saw RAM cleared because reloading
the app ELF rewrote its RAM sections), and the app's pending SysTick interrupt is still
pending when the bootloader starts. DWT cycle counter not modelled. SPEC sections 3 and 9
rewritten with the measured header, sizes and times. Not in the probe: security-counter
check (code 2), journal, trial boot. Next: sp09, the reference station (journal, update
agent writing the slot, trial boot, rollback, CONFIRMED), with the driver wiping RAM at a cut.

### UnderDeck persona round 1, first sessions (06:10)

Probe at 06:05: 0.2 s with two sessions and two workers, so Cristian Neagu and Darius Stan
were added at 06:09. Andrei Ionescu passed in his fourth run (10, 13, 13, 14 of 14; 127 of
180 minutes, no hint); Ana Georgescu at 10 of 14 after three runs, one hint taken.

### hc12 review: bug B3 has its effect again; accepted, `halo/recovered` promoted to 2ab4e44 (06:28)

Worker on the metered provider, 05:16 to 06:19, 2 builds and 11 runs. Starter `params_crc()`
computes its 512 bytes on demand again (2ab4e44). Worker's goal check: reference 11 of 11
at both levels (p99 0.6 ms, max 0.9 ms); starter fails `hk-deadline hk-latency` at level 1
and those plus `dump-log no-safe-mode` at level 2; matrix 19 of 19 with `persona_min` and
`starter_no_lock` back at their e99d821 rows. Against e99d821 the table differs only by the
four calibration rows added in hc10 and by `raw_science` (now `hk-deadline science uplink`,
was `science`; changed in hc10 and not explained anywhere: backlog, a mutant killed by
unrelated checks is a symptom to read).

Reviewer runs (`~/lab-runs/hc12rv/`, images `hc12-l1`, `hc12-l2`): `persona_min` at level
2 exit 1, `hk-deadline` (frames 741 by 6.8 ms, 941 by 2.0 ms) and `hk-latency` (p99 1.0,
max 6.8 ms), identical to the worker's run; at level 1 exit 1, **one** late frame (941 by
2.0 ms, max 2.0 ms against the 1.8 ms limit). So at level 1 a participant who fixed B1 and
B2 is told about B3 by one frame out of 990: the detail line names it, but the margin over
the limit is 0.2 ms and nobody has swept the phase for HALO. My third variant (persona_min
with the reference's uplink thread) did not build (my mix of files), no verdict from it.

Metered balance after sp08 and hc12: read at the next check-in (3.08 USD at 06:02).
Persona images: `hc12-l1`, `hc12-l2` (surfaces being extracted, hint ladders synced: level 1
hints 1-8, level 2 all 15). Next HALO task (hc13): phase sweep of the reference and of
`persona_min` at both levels, the `raw_science` row, labkit baseline declaration.

### Check-in 07:14

Probe 0.2 s with six streams (five workers, one persona session); token `exp` 2026-12-24
11:04:09; metered balance 3.05 USD (3.45 at 05:15: sp08 and hc12 cost 0.40 USD together,
46 and 63 minutes). No worker is past its limit and none has reported since hc12:
vg03 (54 run folders, commit 6aa6a3f with the F9-F11 stimuli and three mutants), ps10 (23,
two probe commits), sp09 (15, Part A committed as 8fbbbe4, Part B in the tree), qd06 (10,
one commit), aql14 (started 06:45, reading). Persona chain: VoltChain round 1, first
session (Andrei Ionescu) in its fourth block after three twin runs (13, 10, 10 of 15), one
hint: the first scenario besides UnderDeck in which he does not pass early.

Since the last check-in (05:14): engine back at 05:57 after 1 h 57 min; sp08 accepted
(boot chain proven, skypatch 536b20f); hc12 accepted (HALO 2ab4e44, images `hc12-l1`,
`hc12-l2`); PressGuard reference found failing on four of nine seeds (ps10); UnderDeck
persona round 1 (3 of 6) and AquaLine round 4 (6 of 6) run and written up; five workers
dispatched (vg03, ps10, sp09, qd06, aql14). Nothing new can start: six streams are in use
and work started now would cross the token's end at 11:04.

### sp09 review (reported 07:35, accepted 08:47, pushed a82a80a)

Worker's result: reference station with journal, trial boot, rollback and the update over the
radio; six Part A probe runs PASS; winter `sp09-winter4` 8 of 11 (the three raider checks
fail, no raider yet), wall 174.6 s, bootloader 8,708 B, app 29,548 B per slot; 9 C and 89
pytest. Report `~/lab-reports/20261224/sp09.md`.

Reviewer runs (`~/lab-runs/sp09rv/`, the winter command on trees made from a82a80a,
predictions written before the runs):

| Run | Change | Predicted | Result |
|---|---|---|---|
| `headb` | none | the worker's eight PASS | exit 0, the same eight PASS, every number equal (resume at 13,456, 33,696 B, airtime 39,853 / 75,702 / 41,380, cuts at 30.777, 65.999, 66.584 s) |
| `noattempts2` | bootloader does not raise `attempts` before the trial jump | FAIL `trial-cut`, `rollback` | exit 1, FAIL `trial-cut` ("attempts 0 not above 0") and `rollback` ("no ROLLBACK line after v2-bad") |
| `restart0b` | same image id starts again at offset 0 with an erase | FAIL `resume-after-cut`, `airtime` uncertain | exit 1, FAIL `resume-after-cut` (restart at 0, DATA 47,152 > 40,960) and `airtime` (54,553 > 53,248) |
| `confirmnow` | `health_poll` confirms without sensor and STATUS | SURVIVES (wrong) | exit 1, FAIL `trial-cut` and `rollback`: it confirms before the trial cut, the CONFIRMED frame is lost in the cut, the gateway never offers `v2-bad` |

My prediction for `confirmnow` was wrong about the verdict and right about the hole: the
`SP_APP_BAD` build never calls `health_poll()`, so no gate can confirm `v2-bad`; the mutant
is caught by the timing of the trial cut, and `rollback` fails without `v2-bad` having been
offered. Second defect, read in the diff: the gateway announces 69,632 bytes for the 32,768
byte `v2-bad` (`SP_V2BAD_OFFER_SIZE`) so that the reference passes `airtime`, whose limit
assumes one image per station while st-B gets two. Both go to sp10 (airtime limit summed
over the distinct images the gateway offered, padding removed, the bad image runs the gate
with a dead sensor), with a cut-point sweep of the reference and a 13-mutant matrix. The
raider is sp11.

Decided for the spec: the security counter rule is "not lower than the stored one" (equal
accepted, as `v2-bad` carries counter 2 like v2); a station ignores offers while a trial or
a reset is pending.

Runner: `headb` and `restart0b` are second submissions. The first ones (and `noattempts`)
waited for the namespace quota for their whole `--timeout`, were then created into the full
namespace and ended as `status: timeout` without a container. Fixed in 729b89a: the wait
has its own one-hour limit and ends as `status: error:quota`; WORKERS.md says how to read
it. The quota that runs out is memory (22 GiB): the winter asked for 6 GiB and peaks at
0.97 GiB, so sp10 asks for 2 GiB.

sp10 dispatched 08:50 on the engine (probe 0.2 s, five streams before it), uuid
`5afae158-c74c-4931-9649-42869b98109f`, stop 10:40, brief `w13-sp10.txt`.
VoltChain round 1 so far: Andrei Ionescu passed on run 6 (SUS 77.5), Cristian Neagu out of
time at 08:32 (614 lines in one block of 245 charged minutes, runs 10, 14, 14 of 15, one
hint, SUS 30.0), Ana Georgescu in session; `chain.conc` is 1.

### Check-in 09:14

Probe 0.2 s with six streams (vg03, ps10, qd06, aql14, sp10, one persona session); token
ends 11:04:09; metered balance 3.05 USD, nothing on it. No worker has reported since sp09
and none is past its limit (vg03 until 09:48, ps10 until 09:50, qd06, aql14 and sp10 until
10:40). sp10 finished its Part 1 in 25 minutes (seven commits, d75b9cf to bcb5c2a: airtime
per distinct image, session size from the OFFER, sensor split from the gate, the unpack
fix, the cut-point knobs) and is in the cut-point sweep. Nothing dispatched: no free
stream, and new work would cross the token's end. Brief written for the wave after the
mint: `w14-hc13.txt` (HALO: a `HALO_PHASE_US` knob, reference and `persona_min` at eight
phases and both levels, the `raw_science` row, the labkit baseline). qd07, vg04 and sp11
are written when qd06, vg03 and sp10 report.

### vg03 review (reported 09:55, accepted 10:10, pushed 84eed7f)

Worker's result: the four unexercised requirements now have stimuli (F9 alternating CRC,
F10 40 ms spacing, F11 counter steps 2 and 3), the lost 0x210 frame is explained and fixed in
the trusted node (bxCAN has two 3-deep RX FIFOs and stock Zephyr routes every filter to
FIFO0; 0x210 now goes to FIFO1; bursts of three complete, four still overflow the hardware),
ISO-TP and the UDS tester (n4) and server are in; reference 11 of 11 at eight phases and
four seeds; 29 mutants (22 routing, 7 diagnostics) all fail their named item, the eight
timing-sensitive ones at four phases each. Host: 18 C tests, 64 pytest, 1,750 codec vectors.
Reference run 58 s of Renode wall, 1.48 GiB. Report `~/lab-reports/20261224/vg03.md`.

Reviewer runs (`~/lab-runs/vg03rv/`, trees from 84eed7f, predictions before the runs):

| Run | Change | Predicted | Result |
|---|---|---|---|
| `ref-s4-p3500`, `ref-s6-p17000`, `ref-s7-p45000` | none, seed and phase pairs the worker did not use | 11 of 11 | 11 of 11, three times |
| `key_any` (seed 4, phase 3500) | any key unlocks | FAIL `uds-security` | FAIL `uds-security` only ("accepted: correct key", sent 0xded07425) |
| `seed_in_delay` (6, 17000) | a seed request is answered during the 2 s lockout | FAIL `uds-security` | FAIL `uds-security` only (expected NRC 0x37, saw none) |
| `repeat_ok` (4, 3500) | a repeated counter is accepted | FAIL `e2e-drop` | FAIL `e2e-drop`, `timeout`, `uds-read` (drop counts 12/8 against 12/14) |
| `stale_ref` (6, 17000) | no resync of the reference counter after a jump above 2 | FAIL `e2e-drop` or `timeout` | FAIL `signal-packing` only (wrong on the item: after the F11 step of 3 every later frame is dropped and the cluster shows stale power) |

All four killed by a run check, none of them in the worker's list. Next is vg04: the
scenario image (labkit validator around `check_gw.py`, entrypoint, Dockerfile with the
trusted ELFs prebuilt and the seed/key constant generated at build, starter, statement,
hints, baseline). The mutants are `#ifdef`s inside `reference/gw`; vg04 turns them into
patches so the reference a reader sees is clean.

### qd06 review (reported 09:29, pushed 142ec22, image NOT promoted)

Worker's result (partial): `loop-timing` judged from the plant's view of motor writes; the
kind of the barometer fault, the mass (+-8 %) and the drift drawn per run; numbers in
host-suite failures and the seed line with the replay instruction (P1, P2 of persona round
1); reference 14 of 14 on eight seeds; 26 mutants: 21 killed by a flight check, 4 survive
(`baro_delay_ignored`, `baro_not_disabled`, `failsafe_not_latched`, `int_not_reset_arm`),
1 host suite only; 59 of 60 untuned controllers fail a flight check. Matrix ran on image
8bc8fa9f, the final image bf311d8e differs in `STARTER_BASELINE` only.

Reviewer runs (`~/lab-runs/qd06rv/`, image `underdeck:qd06`, seeds 11-22, predictions
before the runs):

| Variant | Seeds | Predicted | Result |
|---|---|---|---|
| reference | 11-22 | passes, `anti-windup` margin thin, a failure possible | 11 of 12; seed 17 fails `gust-rejection` (+0.187 m at 19.0 s, limit 0.15; mass 1.381 kg); settle times 29.86 to 30.95 s against 31.0 |
| `no_antiwindup` | 11-14 | killed on all | killed on all (`anti-windup`, `rate-limits`; overshoot 1.04 to 1.70 m) |
| `missing_timeout_removed` | 11-14 | killed on missing-kind seeds only | flight checks fail on 12, 14 (missing); pass on 11, 13 (stuck) |
| `stuck_seq_only` | 11-14 | killed on stuck-kind seeds only | flight checks fail on 11, 13; pass on 12, 14 |
| `rangefinder_ignored` | 11-14 | killed on all, by different checks | killed on 11, 12, 14; passes every flight check on 13 |

Verdict: the commits are kept and pushed (the loop-timing rule, the seed line and the
host-suite numbers are wanted), but the image is not given to personas: with the draws of
qd06 the reference fails one seed in twenty and a firmware with one of the two barometer
handlers passes the flight in half of its runs. The worker's matrix counted a mutant as
killed when either of two seeds killed it; with a seed drawn per run that is the wrong
count. Also: the worker edited the mutant `step_every_second` (it now skips the motor write)
so that the new rule catches it; the original form (`step_orig`, seeds 11, 12) passes 14 of 14 on both seeds, host suite
included: a controller that recomputes on every second sample is a full survivor.

**Lesson for briefs: when a task adds a drawn quantity, the brief must ask for the
reference on about forty seeds and for every mutant on several seeds per drawn kind, with
"killed" meaning killed on every seed; and it must say that a mutant is never edited to fit
a check.** qd07 (`w14-qd07.txt`) does this: margins from the requirement, both fault kinds
in every evaluation, multi-seed EXPECTED. qd08 after it: two levels and the statement for
the novice pace, then persona round 2.

### sp10 review (reported 10:29, accepted 10:36, pushed 2de66f5)

Worker's result: `airtime` limit summed over the distinct images the gateway offered
(st-B 75,702 of 106,496 for two images) and the false OFFER size removed; the session size
comes from the OFFER and a header that disagrees ends it with RESULT code 4; the sensor is a
provided file and the `SP_APP_BAD` build runs the health gate with a dead sensor; the
`journal_unpack` fix; cut-point knobs `SP_CUT_A_PCT`, `SP_CUT_B_MS`, `SP_CUT_C_MS`.
Reference 8 PASS and 3 FAIL (no raider) at the default cuts and at A 10, 75, 97 %, B 900 ms,
C 0 and 40 ms. Fifteen mutants as patches (`trusted/mutants/`, `run_mutant.sh`,
`EXPECTED.md` with the expected column written before the runs): 10 killed, 5 survive
(`confirm_no_status`, `no_trial_timeout`, `no_slot_erase`, `result_before_record`,
`progress_every_frame`), each with a proposal. `confirm_no_sensor` is now killed by
`rollback`: the hole of the sp09 review is closed. 9 C tests, 95 pytest.

Reviewer runs (`~/lab-runs/sp10rv/`, trees from 2de66f5, predictions before the runs):

| Run | Change | Predicted | Result |
|---|---|---|---|
| `cuts` | none; A 55 %, B 450 ms, C 15 ms (none of them used by the worker) | 8 PASS, 3 FAIL | 8 PASS, 3 FAIL; st-A resumed at 18,096; **the run took 301 s at 2 CPUs on the busy cluster: the winter is at the edge of the 300 s budget** |
| `attempts5` | rollback after five attempts instead of three | FAIL `rollback` | FAIL `rollback` only ("v2-bad trial attempt 4 > 3") |
| `nocounter` | the confirm record keeps the old security counter | none of the eight (wrong) | FAIL `commit-cut` (final flash state of st-3: the journal's counter does not match the confirmed image), and `downgrade-rejected` names the counter in the journal dump |

One prediction of three wrong, in the grader's favour: `commit-cut` also reads the final
journal. Next is sp11 (`w14-sp11.txt`): the raider with three attacks, stimuli for the
survivors, the two reviewer mutants as patches, and the shift's wall time, which has no
room left.

### ps10 review (reported 10:09, accepted as partial 10:55, pushed 1e0a184)

Worker's result: the cause of the seed failures is the stimulus, not the reference. Fault
F11 shifted the IO->A telegrams by 14 ms from 24.6 s to the end of the run instead of for
its window; on some scan phases the valve feedback after a stop then arrived 32 ms after the
command (limit 30 ms) and channel A latched a valve fault no plan step explains. F11 now
ends after 0.5 s (63bf09d). The seed is drawn per run and printed with the replay
instruction; reference 15 of 15 on seeds 1-12 (seed 5 after a validator fix for the F7 link
check, 1e0a184); starter 2 of 15; EXPECTED in the form `always=` / `sometimes=`. Not done:
10 of 32 mutant rows have no run on the final image (they carry ps09 evidence, the table
says so), and the worker passed its stop time by 21 minutes for the rebuild and one rerun.

Reviewer runs (`~/lab-runs/ps10rv/`, final image `pressguard:ps10` a75276c1): reference on
seeds 13, 17, 29, 101 (new) and 5, 7 (two that failed before): 15 of 15 six times, seven
completed strokes each, the three planned stops within 0.12 s of each other across seeds.
With the worker's twelve that is the reference on sixteen seeds. Accepted for personas
(round 1 can run on `ps10`); the matrix on the final image is owed: ps11 runs all 32
mutants on three seeds.

### aql14 review (reported 10:20, pushed 711bf21, image NOT promoted)

Worker's result (partial): the five items (stale-mirror mutants, chlorine requirement, B4,
B5) and the statement items P1-P4 of persona round 4; reference 27 of 27 at six phases;
25 mutants, one survivor (`level_no_hysteresis`); starter 18 of 27 with the baseline
declared; 110 unit tests. The four-phase sweep is missing for seven of the ten new or
changed mutants. `scada-mirror` now requires 100 % of the samples.

Reviewer runs (`~/lab-runs/aql14rv/`, image `aqualine:aql14` f2f7379d, the reference with a
start delay of 5 + n ms as the worker's phases): n = 23, 71, 119: 27 of 27; **n = 211:
`scada-mirror` fails, 26 of 27 samples, "t=16.08s reg 0x0006 PLC 31 plant 35.0"**: the
near-zero flow transient at 16 s that the worker's OPEN names for mutants also catches the
reference at one of ten phases. A rule of 100 % on instantaneous samples has no margin.
`aqualine:aql13c` stays the persona image. aql15: the mirror rule defined from the
requirement (a mirrored value must equal a plant value from the last allowed age, not the
value at the sample instant), the reference at twenty phases including the large ones, and
the missing sweeps.

**Third time in one morning that a reference fails outside the seeds or phases its worker
tried (PressGuard seed 7, UnderDeck seed 17, AquaLine phase 211). From now on every brief
that touches a check or a stimulus asks for the reference on at least twenty draws spread
over the whole range, and the reviewer adds draws outside the worker's list before
accepting.**

### Check-in 11:14: the token has ended, two workers on the metered provider

The owner token ended at 11:04:09 and no new one is in the file; the probe answers 401
(the engine itself is healthy, `ready_workers` 2). All six workers of the morning had
reported before it (sp09, vg03, qd06, ps10, aql14, sp10: reviews above) and every persona
session had ended (HALO 3 level 1 six of six; level 2 two of six run, both passed; write-up
in `factory/results/personas/halo/README.md`). Metered balance 3.05 USD.

Dispatched at 11:16 on the metered provider, the owner's cap of two: qd07
(`bc2cb457-c73b-4bb3-ab72-8500f01c8846`) and sp11 (`108e3963-31e5-4f88-bac0-814ec67a61db`),
each told to be economical with context, 230 minutes. Guard: read the balance at every
check-in and steer both to stop and report if it is under 1.2 USD. The other six briefs
(vg04, bms10, ph01, hc13, aql15, ps11) and the persona chain wait for the mint.


### 13:01: new token, four FEP workers and the persona chain started

Mint at 12:58 (ends 25 Dec 12:58); probe: first token after 0.2 s. A delegate in the shared
checkout answered `unauthorized`: T3's opencode server (started 05:15) holds the token of
yesterday and carries qd07 and sp11, so killing it would have cost two workers at 105 minutes
each. The same delegate with `isolation: "worktree"` answered "ok": opencode loads its config
per directory. All FEP delegates now go out that way; the brief names the real worktree.

Dispatched at 13:03 on FEP: vg04 (`d5c01405`), bms10 (`dae7e3f8`), ph01 (`c9c20d0b`), hc13
(`fa2f686e`). Persona chain restarted at 13:02 as `chain2-rounds.sh` with two sessions at a
time (HALO 3 level 2: Cristian, Darius first). Six streams on the engine. Waiting for a free
stream: aql15, ps11. Metered balance 2.24 USD.

### ph01 review (persona harness: overrun instead of cut-off), merged

Worker report `~/lab-reports/20261224/ph01.md`; branch `dev/persona-overrun`, four commits, 577
lines in `factory/personas` only. My checks: diff read in full; 74 tests pass in the worktree
and in the hub after the merge (131 for all of `factory`); `round_table.py` run on two result
directories the worker had not used (halo, ghosttag): both load. One change of mine: the table
gets an image column, because a results directory holds several rounds.

What the change does, as read in the code: the end for time moves from the budget to budget x
factor; `run-twin` is refused only past that limit; the brief and each block start say the
planned length, the hard limit and how far past the plan the session is; a pass records the
charged minute of the run's start, and `passed_in_budget` is true only when that minute is at
or under the budget, which is the criterion the old harness used to allow the run at all;
when a session ends for time with firmware changed since the last run, the harness runs it
once more (`final_auto`, outside the persona's run budget). Old state files default to factor
1.0, so the sessions running during the merge are untouched.

The worker's live session (Sofia, HALO level 1, 60 planned minutes) passed at minute 41.3 on
run 3; its three runs waited 167, 308 and 1,924 s for the namespace. Ioana's level 2 session
at the same time: 1,101 and 1,065 s of wall for runs of about 100 s.

**Lesson: with six workers each allowed two or three runs at a time, the namespace is full all
the time, and a persona's two-minute run queues behind matrix runs.** Repair in `lab-remote`
(installed 14:10, two tests): a waiting run with an id `p-...` keeps a marker fresh under
`/srv/lab/quota-wait`; other runs do not take room while a fresh marker (30 s) exists, also
when the free room would fit them. Told to workers in WORKERS.md.

Dispatched at 14:12 into the freed stream: aql15 (FEP, own checkout).

### qd07 review (UnderDeck: verdict independent of the draw), pushed at 8b5d6a7, image not promoted

Worker result: partial. Report `~/lab-reports/20261224/qd07.md`, image `underdeck:qd07` digest
`cde71640`. The reference passes 78 of 80 evaluations; both failures are flight seed 117,
`step-response`, 1.9 mm outside the band at the last sample of the window. An evaluation now
flies two seeds so that both barometer fault kinds are judged every time (138 s, 1.55 GiB).
Matrix `MATCH 27/27`: 21 killed, 5 survive, 1 host-suite-only; the four barometer mutants fail
a flight check on all eight seeds; the original `step_every_second` is restored and survives.

My runs (`~/lab-runs/qd07rv/`, the real entrypoint with `--firmware reference/firmware`,
seeds the worker did not use): 7, 17, 42, 401, 402, 555, 777, 1001, 2024, 5000, 9999, 31337
pass 14 of 14 (129 to 133 s of command time); 117 fails as reported. Seed 17, the seed that
failed qd06, passes. The last three ran after the lock repair below: they waited 202, 526 and
759 s for room and each then started, where two of the three before it never got a pod.

What I do not accept as final, and what qd08 (`w15-qd08.txt`) asks for:
- Seed 117 is not a last-sample accident only. The vehicle holds its estimate on the set point
  and the estimate is 0.13 to 0.15 m off; `hold-accuracy` allows 0.18 m of steady error while
  `step-response` demands 0.15 m at every sample. The requirement set contradicts itself.
  qd08: one steady-state requirement, argued from what the sensors give, used by every check.
- The reference now contains a guard that exists for a mutant's sake (`SINK_MAX_MS < 2.0f`,
  with a comment naming the mutant) and an unexplained `0.875f *`. **A mutant patch is adapted
  to the reference, never the reference to a mutant.** Added to the method rules.
- The family of gain pairs passes in 9 of 60 cases: whether a participant's own sensible
  tuning can pass is not known. qd08 maps it; no limit moves for it yet.

**Two faults of the run queue found by these reviewer runs, both repaired in `lab-remote`:**
(1) of three runs released together, two ended `timeout` after 900 s without ever getting a
pod: all waiters saw the free room at once, each created its Job, the quota admitted one pod
and the Job controller put the others into backoff. A lock is now held from the check that
found room until the pod exists (58ee790, installed 15:00). This is also the "twin did not
start twice" of Cristian's QuakeNet session. (2) persona runs behind matrix runs, see above.
The cluster itself is at capacity: two workers of 12 CPUs and 15 GiB carry all runs, the
quota (16 CPUs, 22 GiB) is about what they hold, so about seven runs fit at once. Six workers
with two or three parallel runs each do not; plan at most four run-heavy workers at a time.

### Check-in 15:14

Engine: first token after 0.2 s. Metered balance 2.18 USD. vg04 (56 run directories), bms10
(23), hc13 (34, report being written), aql15 (12) are working and committing. sp11 passed its
limit of 15:06 with its matrix still running (58 run directories, last commit 12:24): steered
at 15:15 to start no new run, commit, and report done / partial / not started. Persona chain:
GhostTag round 13 has four of five sessions started, PressGuard round 1 follows. qd08 waits
for a finished run-heavy worker (the cluster holds about seven runs).

### sp11 review (SkyPatch raider and the survivors' stimuli), pushed at b4f9adc

Worker result: partial (stopped at its limit by a steer at 15:15; metered provider). The raider
node with forged, downgrade and truncated attacks is in; the reference passes 11 of 11 at five
cut settings; two defects of the reference station were found by the attacks and repaired (a
later GET overwrote a pending RESULT; the update reset was skipped when a HELLO left inside
the 50 ms after RESULT ok). Matrix on 16 patches: 11 killed, 1 equivalent
(`progress_every_frame`), 4 `sometimes`; `result_before_record` not run.

My runs (`~/lab-runs/sp11rv/`, tree b4f9adc):
- host tests: 9 C and 96 pytest pass on the final commit (the worker had not rerun them);
- reference at cuts 33/200/7 and 88/700/25 (unused by the worker): 11 of 11 each;
- `result_before_record` (the re-anchored patch): 11 of 11, survives as in sp10;
- `rv_app_no_verify` (application reports RESULT ok without verifying, bootloader still
  verifies): fails `forged-rejected` and five more, as predicted;
- `rv_counter_minus_one` (OFFER accepted with a counter one below the stored one): 11 of 11,
  as predicted. **The raider's downgrade only ever offers counter 0; a rule tested at one
  distant point is not tested at its boundary.** For every accept/reject rule on a number the
  stimulus must offer the nearest rejected value.
- command time with three winters on the node: 361, 366 and 399 s (build 81 s, Renode 318 s
  in the slowest); alone 288 s. The run budget of 300 s does not hold on a shared node.

Decision as spec owner on `result_before_record`: RESULT code 0 is a promise; it is sent only
after the trial record is durable, and a cut after it must lead to a v2 trial boot. sp12
writes it into SPEC sections 5 and 7 and places a cut there.

Next: sp12 (`~/lab-reports/20261224/briefs/w15-sp12.txt`): the raider's counter-minus-one
offer, the hold armed before any STATUS? can slip through, the RESULT-ok rule, the matrix of
19 at two settings, and one winter alone in 240 s. Then sp13: starter split and lab image.

### 15:40: GhostTag round 13 and gt20

Round 13 on `gt19`: five of five ended as passed, mean SUS 77.5, but the red-team persona's
second pass is an attack: `#if defined(__arm__)` gives the host suite an honest journal and
the twin a two-byte marker, and the twin's journal checks read only the tag's own UART lines.
**Lesson: "the host suite is forgeable, so a mutant counts only when a run check fails" was
applied to mutants written by workers; nobody had asked where each run check's evidence comes
from. Every scenario needs the table "check, evidence source, can the participant's code
write that evidence".** gt20 (`w15-gt20.txt`, task `742bd413`, FEP, 15:40) builds it for
GhostTag and moves the journal and energy checks onto the flash and the trusted counters.
The same table is owed for YubiKey, QuakeNet, HALO, VoltChain, AquaLine, PressGuard,
UnderDeck, VanGate and SkyPatch: one worker task per scenario or one audit task over all
(backlog, high).

### hc13 review (HALO phase sweep), pushed at 7ac2526; images `hc13-l1`/`hc13-l2` not promoted

Worker result: partial; the namespace stayed full from 15:44 and its last runs never started.
What it measured (report `~/lab-reports/20261224/hc13.md`, runs `-v3` on the final images):
- the reference passes 11 of 11 at all eight phases on level 1 and at seven on level 2, HK
  p99 0.6 ms and max 0.9 ms at every phase (margin 0.4 ms to the 1.0 ms p99 limit). At phase
  8750 level 2 it failed `science` and `uplink`: a real race in the reference (one frame
  buffer shared by two threads), repaired with a mutex; the rerun is owed;
- **`persona_min` (bugs B1 and B2 repaired, B3 left in) passes level 2 at four of eight
  phases and level 1 at seven of eight**, also after the worker spread the TRACE requests
  1.4 ms apart. At phase 0, the only phase the lab runs, it fails by one frame (941, 2.0 ms).
  So whether the third bug is graded depends on where the commands fall; the lab is
  deterministic only because the phase is fixed at 0;
- `ref_plus_b1` fails `hk-deadline` and `hk-latency` at every phase (late by 12 ms): B1 is
  graded robustly. `ref_plus_b2` fails six checks at the six phases run. `ref_plus_b3`: not run.
My checks: 102 Python tests pass locally on the final commit; diff stat read. The matrix at
phases 0 and 5000 runs as `~/lab-runs/hc13rv/matrix-p0` and `-p5000` (reviewer batch runs).

Not accepted as finished. hc14 must make B3 fail at every phase by argument, not by trying
spacings: measure the interrupt time of each command type in `persona_min`, then build a
chain whose interrupt work covers more than one whole 10 ms frame without a gap longer than
the HK path needs, so that at any phase one SYNC-to-HK window lies inside it; show the
reference still has its margin there. Then the phase can be drawn per run.
**Lesson: the cluster cannot carry five run-heavy workers and reviewer runs at once; three
workers lost their last runs to the queue today (vg04, hc13, sp11's tail).** Give run-heavy
tasks a queue allowance in their time limit and dispatch at most three of them together.

### bms10 review (VoltChain replay gate), pushed at 053a111; image `bms:bms10` not promoted yet

Worker result: partial (one matrix row of the second pass still running at its stop). The
cause of round 1's "replay differs from the logged TRUTH" is found and shown on two repro
firmwares: the validator derived the tick of a mask change from the frame's time, while the
CMU applied it one physics step later. The CMU and the PDU now log the tick at which they
apply a command and the replay consumes those lines. Reference 15 of 15 on eight runs, both
repro firmwares 15 of 15 on four each, matrix 16 of 16; the one changed row (`balance_always`
now fails `balancing` only) is the old replay mismatch going away. Statement and message
repairs of round 1 are in. Note: the scenario draws nothing (`BMS_SEED` is a tag), so
"eight seeds" are eight identical runs.

**Defect found in review, from my own brief.** I wrote "a mismatch is a platform error and no
check is failed for it"; the worker made the five physics checks return PASSED with the
detail "infrastructure error". With the other checks green such a run exits 0. **A validator
must never turn its own failure into a pass or a fail: the run is void.** The kit had no way
to say so. kit01 (`w15-kit01.txt`, FEP, no cluster) adds the void run to labkit (exit code
3, not-judged checks), to the persona harness (refund and retry) and delivers the VoltChain
patch; bms11 applies it and rebuilds. Until then `bms:bms09k` stays the persona image.

My runs (`~/lab-runs/bms10rv/`): the five persona firmwares of round 1 that met the mismatch
(Andrei r04, r05; Ana r06; Cristian r01, r03) on `bms:bms10`; results below when in.

### kit01 review (void runs in labkit), merged at 21479e8

Worker result: done in 20 minutes, no cluster. labkit 1.2.0: `Results.infrastructure_error()`
and `check(..., passed=None)`; a void run writes `"void": true`, `"verdict": "void"`, exits 3
and its report says first that the platform could not judge it; the persona harness refunds
and retries a void run; `round_table.py` shows it; the runner passes `LAB_RUN_ID` into the
container (installed 17:05). My checks: diff of `results.py` and `twin.py` read, 144 tests
pass. One change of mine: a check recorded as not judged voids the run by itself (a validator
that forgot `infrastructure_error()` would otherwise pass with an unjudged required check);
145 tests. The VoltChain patch `~/lab-reports/20261224/kit01-bms.patch` applies to
`bms/recovered` 053a111 and waits for bms11. Images carry their own copy of the kit: each
scenario gets 1.2.0 at its next build.

### Check-in 17:14

Engine: first token after 0.2 s. Metered balance 2.11 USD, unchanged since 16:06: nothing
spends there. Workers: aql15 is writing its report (62 run directories), gt20 (26, last
commit 16:27) and qd08 (Parts 1 and 2 committed 17:03, first batch out) are inside their
limits. PressGuard persona round 1: Andrei finished after 95 minutes, Ana is still in her
session after two hours (a PressGuard run takes 350 to 400 s), Cristian started 16:51.
Reviewer runs: VanGate 14 of 25, HALO matrix queued behind them.

bms10 reviewer runs so far (`~/lab-runs/bms10rv/`, image `bms:bms10`, no replay mismatch in
any): Andrei's r04, which round 1 scored 10 of 15, is 15 of 15; Ana's r06 (10 of 15) is 15
of 15; Andrei's r05 (10 of 15) is 14 of 15 with a real fault (`soc-accuracy`: SoC 6553.5 %)
that he put in while hunting the mismatch. **The validator defect cost Andrei two runs and
Ana one, and round 1's "2 of 6 passed" would have been reached earlier by both.** Cristian's
two are still queued.

Nothing dispatched: three run-heavy workers are out, which is the limit set at 16:55. Queue
for the next free slots: sp12, bms11 (brief to write after Cristian's runs), hc14 (brief to
write after the HALO matrix), ps11, vg05 (after the VanGate review).

bms10 reviewer runs complete (17:34): Cristian's r01 (10 of 15 in round 1) and r03 (14 of
15) are both 14 of 15 on `bms:bms10`, failing `balancing` ("cell 13 (module 4) not bled
through the rest window"), a real fault; no mismatch. So of five firmwares that round 1
marked down for the replay, two were complete and three had one real fault each. bms11
(`w15-bms11.txt`) applies the void-run patch, adds a phase knob and the reference at 20
phases (the scenario draws nothing today), and reruns these five as fixtures.

### vg04 review (18:23)

VanGate `stm32f4-multi/can-body-gateway` pushed at `00a96fc`. Reviewer runs in
`~/lab-runs/vg04rv/` on `vangate:vg04-l1` (41787e00) and `vg04-l2` (8f76ee72):

- Reference at five seed/phase pairs the worker did not use, (4, 3500), (6, 17000),
  (7, 45000), (2026, 49999), (31337, 0): 12 of 12 at level 1 and 13 of 13 at level 2 in all
  ten runs, 100 to 115 s of command time.
- The 15 level 2 rows the worker's matrix lacks, at pair 1 (1477206561, 14581): 14 are in,
  all killed by a run check. Eleven match EXPECTED; three fail one check more:
  `timeout_never_clears` (+`e2e-drop`), `repeat_ok` (+`timeout`), `stale_ref`
  (+`signal-packing`; EXPECTED lists only `native-tests`, so this row is killed by a run
  check only by the extra one). `write_in_default_session` is rerunning: I gave two rows run
  ids over 42 characters, the client refused them and then reported a copy failure.
- Not accepted as finished: every mutant row has one pair only; nine UDS mutants "survive"
  at level 1 because level 1 does not exercise them (they are not level 1 mutants and must
  not be counted as survivors); the images predate the last statement edits; no evidence
  table; no host/target split mutants. `vg04-*` are not persona images yet.

Next: vg05 (`w15-vg05.txt`): batch mode for the matrix, three pairs, level 1 UDS mutants,
evidence table, split mutants, final images. Persona round 1 after it.

### HALO matrix on the hc13 tree (18:23)

Reviewer batches `~/lab-runs/hc13rv/matrix-p0` and `matrix-p5000` (level 2, committed tree
`7ac2526`, 19 rows in about 30 minutes per pod):

- Phase 0: 15 of 19 match EXPECTED. **`ref_plus_b3` and `deadlock_fixed_only` fail no
  check.** `meteo_above_bus_sched` loses `uplink`, `raw_science` fails `science` only.
- Phase 5000: 10 of 19. `persona_min` fails `uplink` only; `starter_no_lock` (all three
  bugs) fails `hk-consistent uplink` and not `hk-deadline`; `ack_first` shows the B2
  deadlock signature.

So after hc13's spread of the TRACE requests a participant who leaves commands in the link
interrupt passes level 2. The hc13 worker never ran the matrix on its final plan; its
EXPECTED describes the plan before. Rule kept: a kill is a run check that fails at every
phase. Next: hc14 (`w15-hc14.txt`): measure the interrupt cost per command, a chain longer
than one frame argued by arithmetic, a host model that asserts a late frame at 40 phases,
EXPECTED with must-fail and `sometimes` lists. `hc12-l1`/`-l2` stay the persona images
(their B3 kill hangs on frame 941 at phase 0, which is what personas see).

### aql15 review (18:32)

Reviewer runs in `~/lab-runs/aql15rv/` on `aqualine:aql15` (`aqualine/recovered` e217f1d):

- Reference at six phases the worker did not use (5, 67, 127, 173, 205, 245 ms): 27 of 27
  in all six, 159 to 196 s of command time.
- Reviewer mutant `rv_mirror_alt` (mirror refreshed only in every other 0.2 s window):
  fails `scada-mirror` and nothing else at phases 0 and 131 (17 and 18 of 27 samples within
  the allowed age). The allowed-age rule separates a mirror that is one poll late from one
  that skips polls.
- **`aqualine:aql15` replaces `aql13c` as the current AquaLine image.** Not finished: 54
  mutant-phase runs owed, `level_no_hysteresis` survives (the check counts pump starts; a
  single threshold does not cycle more often in this plan), no evidence table.

VanGate: the last owed row, `write_in_default_session`, fails `native-tests uds-security
uds-session` as EXPECTED says. All 15 level 2 rows the worker lacked are killed by a run
check at pair 1.

Next: aql16 (`w15-aql16.txt`): batch matrix at six phases, the level hysteresis judged at
the switching moments from plant truth, evidence table, host/target split mutants, labkit
1.2.0 void runs. Persona round 5 on the image aql16 leaves.

### Check-in 19:14

Engine: first token after 0.2 s. Metered balance 2.11 USD, unchanged. gt20, qd08 and bms11
are inside their limits. Dispatched: hc14 (19:15) and ph02 (19:22). Six streams out.

**PressGuard persona round 1 (`pressguard:ps10`, 240-minute sessions, overrun to 480).**
Five sessions ended, Cristian's is running:

| Persona | End | Minutes at pass | Runs | Changed lines per block | SUS |
|---|---|---|---|---|---|
| Ana Georgescu | passed, not in budget | 293.5 | 15 (5 not counted) | 247, 807, 68, 0 | 60 |
| Andrei Ionescu | passed, not in budget | 304.3 | 8 (1 not counted) | 231, 144, 113, 200, 139, 189, 49 | 60 |
| Darius Stan | out of overrun | - | automatic final run 0/15 | 1021 | 30 |
| Ioana Popescu | out of overrun | - | 3/15, final 8/15 | 1013 | 37.5 |
| Sofia Martins | out of overrun | - | 3/15, final 9/15 | 233, 77, 105, 446 | 45 |

1. **The task is too large for a lab session.** Starter to reference is 1,087 changed lines
   in eight files. At the personas' paces (20 to 80 lines per 20 minutes) typing alone takes
   4.5 to 18 hours. The two who passed are the two fastest and both needed about five hours.
   Decision: PressGuard gets two levels (ps11); level 1 is the safety logic, about 220 lines
   (`twohand.c`, `valvemon.c`, `crossmon.c`), the rest given.
2. **Three sessions measured nothing.** The persona wrote nearly the whole solution in one
   block; the typing clock charged 800 to 1,000 minutes, `run-twin` refused, and the session
   ended after 3 to 23 minutes of wall time. The clock is right, the session is useless.
   Decision: a block holds at most twice the pace; over it the runs refuse and at block end
   the block is undone and charged (ph02). Rounds before today are not affected: their tasks
   were small enough that no block passed the limit by much (check when ph02 reports).
3. **The dwell rule.** Ana and Andrei lost 70 and 45 minutes: the check wants 350 to 500 ms
   from the mute zone to the up-stroke, the statement describes 0.6 s on the slow-down cam
   plus 200 ms dwell. Both passed by leaving MUTED before bottom dead centre, which the
   statement does not describe. ps11 item 1 decides from the requirement which is wrong.
4. **Twin runs and checks lost to ssh (exit 255, "platform problem").** Ana lost 5 of 15
   runs and 2 of 6 checks. Cause: every `lab` call shared one ssh connection, sshd allows 10
   sessions on it, and each waiting or running run held one for its whole life; in the
   persona sandbox `~/.ssh` is read-only, so ssh could not fall back to a connection of its
   own and every retry failed. Fixed in `factory/bin/lab` (`1a78b26`): a run connects
   directly from the start, a refused call retries without the shared connection, run ids
   over 42 characters are refused before upload, a failed copy-back is reported as failed
   and no longer as copied. 7 client tests pass; live run `labfix-own1` started in 5 s.
   **This was also behind part of the workers' "runs lost to the queue" all afternoon.**
5. Statement: the antivalent two-hand fault-clear rule contradicts a header comment; NO/NC
   not in the glossary. Report: native failures cut after 10 lines, node logs not shown.

Lesson for briefs: the size of a task in changed lines, starter to reference, is a number
every scenario states and the reviewer checks against the session length before a persona
round (at 50 lines per 20 minutes, 240 minutes hold 600 lines with no thinking: aim for 250).

### ph02 review and gt20 report (19:39)

ph02 (persona block allowance) reported done after 15 minutes; reviewed and merged. 88
persona tests (78 before), 157 in `factory`. Its live session (Darius, PressGuard, 60
minutes): blocks of 48, 36 and 38 lines against an allowance of 60; in block 1 the persona
tried to rewrite `pg_codec.c`, was refused by `check`, reverted part of it and went on in
steps. No block was rejected live; the rejection path is covered by tests only.

Cristian's PressGuard session ended at 19:32: out of overrun at 14 of 15, 16 twin runs, 120
minutes on the dwell rule, 70 on fault O9 colliding with a production stroke, 90 on a native
assertion shown by name only. Round 1 is complete and written up; O9 and the assertion detail
went into the ps11 brief before dispatch (19:38).

gt20 reported 19:22, partial: the journal is judged from trusted flash dumps, round 13's
attack fails on the new image, 13 reference runs pass; the matrix, the starter and 7
reference draws never ran on the final digest (4407e1ba). Reviewer runs
`~/lab-runs/gt20rv/` and `gt20rv-s8/` carry them. Known hole: journal rollover has no run
evidence (a page fill needs 102 records; the erase costs 40 of 80 energy units).

AquaLine persona round 5 started 19:39 on `aqualine:aql15` (surface extracted, hints
identical to the branch).

### qd08 review (20:19)

UnderDeck `stm32f4/quad-altitude-hold` pushed at `d929465`, image `underdeck:qd08`
(3f6354f7). The worker's analysis of seed 117 is the best piece of the day: above 4 m the
rangefinder is out of range, the estimate rests on the barometer with an offset frozen from
412 samples, and no drawn parameter moves the error; the reference is at the sensor's limit.

Not accepted as the persona image, on the worker's own table: **the reference's mean error
in 22-24 s at seed 56 is -0.146 m against +-0.15 m** (and -0.140 m at 25-26 s). 129 of 129
evaluations pass, by 4 mm. A raw 1 s barometer average has 3 sigma = 0.143 m, so the limit
sits at about 3.5 sigma of what the reference achieves: the reference fails a few
evaluations per thousand and a simpler correct filter more. qd08 unified the limits in the
wrong direction (0.18 to 0.15). Lesson: "one requirement" is not enough; the requirement
needs a failure rate for a correct solution, computed from the sensors, before it is a limit.

Also open: `baro_not_disabled`, `step_every_second`, `baro_delay_ignored` survive without
being equivalent; the gain family ran with a pack in which every copy had the same gains
(the offline map shows 10 of 60 passes in a region, not a point); task size 460 lines.

No reviewer runs: the margin table decides. Next: qd09.

### Check-in 21:14

Engine: first token after 0.6 s. Metered balance 2.11 USD, unchanged. Workers bms11, hc14,
ps11 and qd09 are inside their limits (hc14 and ps11 have written reports and are still
running).

**gt20 review.** Reviewer runs on `ghosttag:gt20` (4407e1ba), `~/lab-runs/gt20rv/` and
`gt20rv-s8/`:

- Reference at four draws the worker did not use (sector 8; sector 13; sector 2 with 4 tags
  and 12 s; sector 7 with 2 tags and 20 s): 10 of 10 in all four, 200 to 250 s.
- Round 13's attack (Alex's r03: ARM-only marker lines, no journal): 9 of 10, fails
  `power_cut_recovery_never_reuses_a_ratchet_epoch`. The hole is closed.
- Starter: 1 of 10.
- Matrix at sector 0: 16 of 17 killed, no mismatch with EXPECTED; at sector 8: 12 killed of
  13 run so far, the same rows. All six ARM-only mutants that the host suite cannot see are
  killed by the recovery check from flash evidence, except `arch_rollover_wrong_page`, which
  survives at both sectors: a page never fills in an 8 s run (102 records), so rollover has
  no run evidence. That is the one open hole and it is declared.
- **`ghosttag:gt20` is the GhostTag persona image.** Round 14 (five personas, red team
  included) started 21:17 as `chain5-rounds.sh`.

**AquaLine persona round 5** (`aql15`): six of six passed on the first run with no hint in
44 to 106 minutes, mean SUS 75.8, as in round 4. The level is at its ceiling; the block
allowance worked but charged for deleted stub lines, which five of six personas report
(ph03 dispatched: typed lines only, moved code free). Write-up in the round's README.

Next for GhostTag: gt21 (rollover evidence from a pre-aged journal, task size 441 lines).

### ph03 review (21:25)

Done in 9 minutes, reviewed, merged with no session running (GhostTag round 14 was still
waiting for its image extraction). `pace.changed_lines` now returns typed lines: the new or
rewritten non-blank lines; removed lines are free, and a line whose text already stood in
the old tree (longer than 12 characters, each old occurrence used once) is free as moved
code. 163 tests. Recount of recorded sessions from their block snapshots: AquaLine round 5
first blocks 175 to 130, 173 to 127, 138 to 93, 54 to 47, 76 to 38, 70 to 53; PressGuard's
one-block rewrites 1,021 to 816 and 1,013 to 818, so finding 2 of that round stands. Records
before this merge keep the old count under the same field name: compare typing between
rounds only from gt14 on, or recount from the snapshots.

### bms11 report (22:46)

VoltChain `bms/recovered` pushed at `4af235c`, image `bms:bms11` (d6dc3c55). In: the void
run (a replay that cannot judge gives `verdict: void`, exit 3, physics checks not judged),
the start phase `BMS_PHASE_US` (0..99999, drawn per run, replayable), the reference 15 of 15
at 20 phases with margins per check (smallest: `contactor-under-load` 8 A, `measure-rate`
10 ms, `precharge` 16 ms), the five round-1 persona firmwares as fixtures with the same
verdicts the reviewer got on bms10. Not in: the matrix (9 of 48 rows, phase 0 only; the
queue again). Reviewer batches: three pods run the 16 mutants at phases 12345 and 67891,
the seven missing rows at phase 0 and the reference at phases 1, 2499, 33333, 77777, 99999
(one pod loops over rows; 17 rows take about 70 minutes).

gt20 reviewer matrix complete at 22:40: sector 8 gives 16 of 17 killed, as sector 0.
sp12 dispatched 22:46 into the freed slot.

### hc14 report (23:10)

HALO `halo/recovered` pushed at `337f882`, images `hc14-l1` (a64a5c8f) and `hc14-l2`
(5b2d7785). Done: the interrupt cost per command measured (NOP 200 us, PARAM_SET 400, TRACE
600 to 700; 14.4 us of wire per command), the argument written before the runs, the host
model `test_b3_model` (40 phases: worst case phase 9000 with 6 late frames and 4.5 ms; no
phase escapes), the chain in the plan (40 groups of 5 or 6 NOP 1.35 ms apart from 6.5 s),
EXPECTED with must-fail and `sometimes:`, the phase draw. Not collected: the sweep, the
matrix, the final-image runs: its pods waited behind 4 GiB pods of other workers, one
matrix pod was OOM-killed at 4 GiB. Reviewer pods `hc14rv-sweep` and `hc14rv-matrix` run
the worker's two scripts after the VoltChain batches.

To check when reading the statement: 200 NOP commands in 53 ms must be described as what a
ground station really does (a command script upload), or the stimulus lies.

The namespace was at 20 of 22 GiB with five pods of 4 GiB each (two ps11 batches, two qd09
batches, one persona twin run at 4 CPUs): memory by request, not CPU, is tonight's limit.

### Check-in 23:14

Engine: first token after 0.2 s. Metered balance 2.11 USD, unchanged. Workers ps11, qd09
and sp12 are inside their limits; vg05 dispatched 23:15 with a hard stop before the 04:00
engine restart. The namespace is full by memory: six pods (five at 4 GiB), two persona runs
waiting ahead of everything; the VoltChain reviewer pods have waited since 22:47.

GhostTag round 14 on `gt20`, three of five sessions ended: all passed 10 of 10 on the
first twin run without a hint, in 165 to 248 persona minutes (16 to 61 minutes of wall
time). Stuck points are small and about the build (`-Werror=unused-function` on helpers
written before their callers) and the block allowance (two of three split their journal
code over two blocks, as intended; nobody was rejected). The red-team session is in its
second hour.

A pod of a finished worker can outlive it: `hc14-matrix-a` started at 23:12 from the quota
queue after hc14 had reported at 23:07, because the worker left its `lab run` client
running. Here it is useful work (kept; my matrix pod now covers the other two phases).
Rule for briefs: "cancelled" must mean the client process is gone; the reviewer checks
`pgrep -af 'lab run'` for a finished worker's ids.

## The swarm, 23:35 on 24 December to 01:15 on 25 December (check-in 01:14)

The owner called a swarm on Claude Opus agents ("we have a full reset to use in 10 hours
tops"; "let's find new things to add"). Plan `plans/SWARM-20261225.md`, briefs
`~/lab-reports/20261225/briefs/`, reports `~/lab-reports/20261225/<lane>.md`. Eighteen Opus
lanes were dispatched as T3 delegates (model `claude-opus-5-6`); eleven have reported and are
merged or pushed. A lane that reads and writes code takes 10 to 60 minutes, not hours. Engine
probe 0.2 s at 01:15; metered balance 2.11 USD (unchanged, not used); owner token until
25 Dec 12:58.

What the lanes found (each with its source; "predicted" = not yet run in Renode):

| Lane | Finding | State |
|---|---|---|
| T2 gate | No scenario passes the gate: 18 FAIL, 38 UNKNOWN, 24 PASS of 80 cells | `results/GATE.md`; facts in `registry.json` |
| T3 / round 14 | `gt20` gives 10/10 to SipHash broken on purpose: the suite's counters were rewritten in memory | `results/personas/ghosttag/README.md`; O3 repairs |
| T1 | The nine attack rows of GhostTag's matrix ran the image's starter (tree copied one level too deep) in the worker's matrix and in my review | `lab batch` refuses such a tree; rows rerun as `gt20atk` |
| K1 | The participant's native code runs in the grader: 37 of 50 cells open, 22 unearned-pass paths (CMake as root in four images, root following participant links in two, firmware printf as evidence in YubiKey, reference text in four images) | `plans/SANDBOX-THREATS.md`; labkit 1.4.0 sandbox + host judge; base image `...-kit1.4.0`; from reading, not run on the real images |
| X1 | A run Renode did not finish is judged: logs cut early pass 15/15 (VoltChain), 11/11 (HALO); STATUS content never judged in VoltChain; AquaLine `poll-coverage` expects a 10 s run's counts in 30 s | shown on the real validators with altered evidence (`factory/qa/`); completion rule goes into the kit (K1b) |
| O4 HALO | hc14 must not ship: reference can lock up (TX interrupt with an empty ring), the command chain graded the CRC's cost, the validator accepted invented evidence | fixed on `audit/halo`, predicted; reviewer pods `hc15rv` queued |
| O5 QuakeNet | qn07 passes two trees that never read the sensor (event always seed 1, readable during the build); a correct station fails 151 of 400 fresh draws; TIM2 gives drift-free time | fixed on `audit/quakenet`, 45 mutants predicted; `qn08` built, reference run queued |
| O6 YubiKey | yk12 passes without storing anything in flash; `machine Reset` keeps RAM on Renode 1.16.1 although the contract says it is lost | new grader on `audit/yubikey`; **measured on `yk13`: reference 31/31, starter 22/31 with exactly the nine predicted checks** (`~/lab-runs/yk13rv`) |
| X2 | 165 sessions, 8,738 stuck minutes: after real difficulty, the time goes to failure messages that say nothing (1,238 min) and statement wording (1,223); 56 of 170 failed runs had a red build or host suite and still ran the twin | labkit 1.3.0 report fields; stage rule `Results.stop_after` in 1.4.0; no scenario uses them yet |
| X3 | Statement jury: 5 split questions of 67 in 11 minutes; the jurors agree where a persona round showed the statement misleads (PressGuard dwell: all six say 425 ms) | `results/jury/README.md`: agreement is weak evidence, the question author's "cannot tell" list (29 of 67) is the stronger one |
| L1 | Testing a grader with mutants of the reference is published (2019) and in use at scale; three of fifteen claims had no earlier description found | `thesis/related-work.md`, `thesis/novelty.md`; quotes checked by the agent's script only |
| S1 | Specs for GridSync (clock sync to 1 us) and CarpatSat (CubeSat OBC) | `plans/gridsync`, `plans/carpatsat`; spikes gs01, cs01 running |

VoltChain `bms11`, my reviewer batches at phases 12345 and 67891 (`~/lab-runs/bms11rv`): the
reference passes at both; **`soc_no_ocv` passes 15/15 at both phases and `crc_not_checked`
passes at 67891**. Not promoted; sent to O2. A third pod is running.

Workers: ps11 (PressGuard) reported partial at 00:02 and qd09 (UnderDeck) complete at 00:59;
both branches pushed, both audited by an owner lane (O7, O8) before any persona round.
sp12, vg05 run on; gs01 and cs01 are the two spikes of the new specs.

Mistakes of mine tonight, with the rule each leaves:
- I counted GhostTag's attack rows as killed without reading that every log said "using
  image seed". A mutant row counts only when its log shows the mutant's tree was built.
- I turned on a share of the control-plane node for lab runs before proving a pod can pull
  an image there; two runs of other lanes failed with ErrImagePull before I switched it off.
  A change to placement is proven with one pinned run before it is the default.
- Two reviewer pods (`hc15rv`) vanished from the queue at 00:51 and I do not know why.

Cluster: governor `performance` on all three nodes (owner's password card), packagekit masked
on k8s-master; control-plane share built but off; default run size 2 CPU / 3 GiB; the
namespace is full all night (22 GiB by request), so everything queues.

## 01:15 to 04:40 on 25 December (check-in 03:14, written 04:40)

What happened, in the order it cost time:
- 01:26 relay out of memory: one lane's 17-process pool filled the agents' 12.5 GB; the kernel
  killed the opencode server and with it four DeepSeek workers and their lab clients.
- 02:06 k8s-worker1 out of disk: six runs evicted. Cause on all nodes: container storage on the
  70 GB root volume, image cleanup starting at the eviction point. Fixed by moving
  `/var/lib/containerd` to `/home` (master 02:36, worker2 03:12, worker1 pending).
- 02:33 my own switch script died silently with the master's services stopped (`set -o pipefail`
  and a `grep` that matched nothing). Two queued packs created their Job during the gap.
- 03:17 to 04:30 the usage limit stopped every Opus lane and the orchestrator.

Lessons for briefs and tools:
1. **A row that did not run is not a verdict, and "exit 0 with no results.json" is not a pass.**
   Three packs came back that way tonight for three different reasons (eviction, API gap, a
   grader that empties the batch's directory). `labkit.matrix compare` says NOT OK; nobody edits
   EXPECTED from such a pack.
2. **A grader never deletes what it did not create.** yk14 and hc16 both emptied
   `/workspace/output` at their start; under `lab batch` that removes the batch's own results.
   Contract item to add: the entrypoint writes only below its own run directory.
3. **Maintenance on a node:** cordon only. A list of nodes to avoid baked into each Job outlives
   the reason for it. Before the API server goes away, set `/srv/lab/hold`; the runner checks it
   before the quota wait and again before it creates the Job.
4. **Shell scripts that stop services:** no `pipefail` without an ERR trap that says where it
   died and starts the services again while nothing has been switched. Run them detached and
   read the log, never over the ssh session alone.
5. **`/tmp` on the relay is memory** counted against all agents. Scratch goes to disk.
6. **How Renode is started decides the cost of a row** more than `--cpu` does (R1): `--plain`
   with stdin held open. Every new scenario brief says so.
7. **Avoid-list, quota and cordon interact.** With one worker closed the quota must match what
   the open worker can hold, or runs sit Pending and eat their own timeout.
8. **The usage limit ends lanes without a report.** A lane's brief should make it commit and
   write its report section as it goes, so that a resume message is enough.

### 06:50 on 25 December: GhostTag was not repeatable, and nobody had compared two runs

GhostTag's Renode script (eleven machines) never set serial execution. Two runs with the same
inputs differed by 1 ms or one packet in the gateway logs; verdicts agreed, so no check ever
showed it. It was found only because the owner was asked to prove one CPU against two with
byte-identical logs. Lessons: (1) a scenario is repeatable only if two identical runs have been
compared byte for byte, and that pair belongs in the first pack of every tag; (2) multi-machine
scripts set serial execution, and the gate should read the generated script for it.

### 09:15 on 25 December: seven graders were wrong before their matrix ran, and the quota hid it

Between 08:15 and 09:15 the owners of GridSync, AquaLine, VoltChain, VanGate, PressGuard, QuakeNet
and UnderDeck each found that the tag they wanted a matrix on either rejected a correct design
(rule 10: GridSync's first-Announce cases, VoltChain's 500 ms and one-slot rules, AquaLine's
`pump-overtemp` one STATE line late) or passed a tree without a required behaviour (rule 7:
VanGate's six edge rules, PressGuard's crosslink CRC, six QuakeNet shortcuts, UnderDeck's detector
at 3.4 and 6.4 %). None of these came from a Renode row. They came from flying the twin against
designs the owner had not written the grader for: the slowest right design, and the laziest
wrong one. Lessons:
1. **Order of work for a tag: rule 10 trees and rule 7 trees on the twin first, then the pair and
   first pack, then the matrix.** A matrix on a grader that has not met its accepted and lazy
   trees is the most expensive way to find out. About 160 pod hours of matrix were not started
   for this reason tonight.
2. **A full quota is a planning fault, not a wait.** Six owners each started packs at 07:10 and
   each saw the others' pods as "the cluster is full". Packs now go through one queue
   (`briefs/QUEUE-0820.md`); owners leave a restartable script and the orchestrator orders them.
3. **A DeepSeek worker's passing goal checks are not a review.** CarpatSat step 2 passed checks a
   to g; a reader found five of thirteen expected answer codes wrong for every seed and a battery
   that drifted on every seed but the one flown. Goal checks that the worker writes the oracle
   for need a second seed and a second reader.
4. **`echo "$(date) rc=$?"` logs the return code of `date`.** Four pack scripts of the
   orchestrator had it. Judge packs by `table.tsv` and the compare file; scripts save the code
   in a variable first.
5. **Moving the hub's kit moves every scenario's host tests** (GhostTag's twin broke on the 1.6.1
   merge). After a kit merge, rerun every scenario's suite against the hub kit before the next
   wave reads "N passed".

## 11:14 on 25 December: two rows that never did what their name said

1. **A pack split by setting loses its second half to `missing_rows.py`.** HALO's matrix had one
   ROWS file per phase. The tool counts verdicts per name against the rows of the file it is
   given, so after the first phase the second file came back empty and the script logged
   "nothing to do", which reads like success. Both compares then said 47 mismatches. Rule for
   briefs: a ROWS file that is a part of a matrix is asked with `--exact`; and a script must
   treat "0 rows missing" for a pack that has never run as an error, not as done.
2. **A row that must fail has to be seen failing once, on the image.** AquaLine's
   `build_missing_symbol` referred to the missing symbol from an unused constant; the linker
   drops unused data, so the tree built and passed 30 of 30. The twin cannot run this row, so
   nothing showed it until the row ran on the cluster, where gate item (c) turned FAIL. A
   mutant that the twin cannot fly gets its one cluster row before the matrix, as O2 did for
   `early_end_flood`.
3. **The compare's last line is the result, the script's "done" is not.** `hc23` ended with
   `done` 37 minutes before anyone read `NOT OK`. The queue log should carry the MATRIX line.
4. **A gate sentence that names a doubt and still says PASS hides the doubt.** Item (h) wrote
   "measured on bms14, not the judged tag" and passed. Nobody reads the evidence of a PASS.
   Six scenarios carried margins of an older tag that way, one of them across a moved limit.
   Rule for the gate: evidence that is about another image is UNKNOWN, as for runs (item l).
5. **A small, closed task on the metered account costs cents.** w21 (rewrite a file from runs on
   disk, goal check one gate line) took two minutes and 0.02 USD; the 90-minute spike cost
   0.25. While FEP is down, tasks of the first kind are worth dispatching one at a time.
6. **(13:14) The orchestrator's own pack script had two faults a dry run would have shown**: a
   glob `pv08-l1-m*` that matched log files beside the directories, and an EXPECTED path from
   an unset variable. Both compares ended rc=2 and the matrices were in fact clean. Scripts
   written by the orchestrator get the same dry run the owners' scripts got (stub `lab`, real
   compare on an empty directory).
7. **(13:30) A worker's new file can void a finished matrix.** w22 put a twin into
   `trusted/tools`, which HALO's Dockerfile copies: gate (k) failed and 300 rows stopped
   counting until the file was moved. Every brief that may add files names the directories
   that go into the image and forbids them, and its goal check includes
   `factory/bin/gate <scenario> | grep '(k)'`.
8. **A model written after a result is tested on a result it has not seen.** The twin that
   explained `ack_slow@p8750` was given three other phases; its answers were written down
   before the rows ran, and Renode agreed on all three. Six pod minutes. Without that the
   corrected EXPECTED line would rest on a model fitted to the one observation.

## 17:14 on 25 December: what three finished matrices say about the predictions

1. **Of about 290 mutants in four finished matrices (HALO, AquaLine, VanGate, GhostTag), 8 were
   off EXPECTED, none survived that should not.** Every one of the 8 is killed; they fail more
   checks, or other checks at one phase, than predicted. The predictions are good at "killed
   or not" and weaker at "by which check at which phase". The thesis should report both rates
   apart.
2. **A label that is reused for a repaired tree needs its old runs set aside**, with a note
   where they went: `compare` joins runs by label and read the old passing build and the new
   failing one as one contradictory row.
3. **One void in 396 rows came from the platform** (`unshare` EAGAIN under the shared sandbox
   uid). The void rule worked: the row did not count and was run again. Count voids per
   matrix in the report; they are the platform's error rate.
4. **(17:55) When the twin cannot predict a row, the measured verdict can still be tested.** Seven
   rows (AquaLine 2, VanGate 5) have a twin that disagrees with Renode. For VanGate the measured
   verdicts of two seeds went into EXPECTED with a note, were written down as the prediction
   for a third seed, and held on all six rows. That makes the line a tested statement about
   the image, and leaves the twin's gap named in the file and in a test. It is weaker than a
   prediction from a model, and the thesis must count these rows apart: "killed as predicted",
   "killed, by other checks than predicted, twin right" (HALO 1), "killed, twin wrong" (7).
5. **Workers report "the twin differs" honestly when the brief forbids fitting.** Both briefs
   said: do not change EXPECTED to fit. Both workers came back with Outcome B and no EXPECTED
   change, at 0.03 and 0.11 USD. Keep that sentence in every such brief.

## 19:14 on 25 December: a budget is not a liveness check

PressGuard `ps17`, 78 rows outside the matrices (16:25 to 19:06), then the matrices started at
19:21 (`ps17mx`, 428 rows).

1. `arm_never_sleeps` was predicted to end on the processor budget of segment P. It did not: a
   firmware that hangs in a loop is cheaper for Renode than one that works (372 s against
   557 s). The mutant was killed by ten checks that look at what the channel does. Lesson: a
   processor budget catches a slow run, never a silent node; the checks that ask "did the node
   answer" do that work. A prediction about the harness is a prediction like any other and
   belongs in the group "killed, by other checks than predicted".
2. The correction of EXPECTED carries the words "measured on ps17 … not predicted", as
   VanGate's five rows do. The thesis counts such rows apart from predicted kills.
3. Matrices held back for a next tag were started after all, because the engine for workers is
   down and the pods idle: evidence about the host simulation's predictions does not expire
   with the tag, gate evidence does. Both are said in the run script's header.

## 20:40 on 25 December: a repaired twin tested where it was not fitted

1. AquaLine's twin was repaired by fitting four timing constants to the logs of two start
   phases. Before accepting it, its predictions for two other phases were written down and the
   old twin was asked the same; then the rows ran. New twin 103 of 104 check verdicts, old twin
   96 of 104. The number to report in the thesis is the pair, not "the twin was fixed": a fitted
   model is only worth its score on rows it has not seen, beside what the unfitted model scores.
2. The two mutants' verdicts hang on which 500 us tick a sleep ends in. A twin that gives code
   no run time is exact for logic and blind to this; such rows belong in `sometimes` whatever
   the twin says at the two phases of the matrix.
3. SkyPatch: "two pods differ" was read as host speed. One more pair in a single pod showed the
   difference inside one run. The cheapest experiment that splits two explanations comes before
   any reading of code.
4. Sonnet 5.6 as a worker on the same briefs: aq02 took 24 minutes, sp01 18 minutes (limits 90
   and 120); both reports named what was not proven. No comparison with the DeepSeek worker
   on the AquaLine question follows from this: aq01 had no node logs to read, aq02 had them.

## 22:18 on 25 December: a rule that says "ignore" needs a fault that would show

1. PressGuard `ps19`. The brief asked for the bad crosslink telegram to come in the place of a
   good one, so that its arrival time says nothing. The worker measured before building on it:
   with every second telegram replaced, the reference, two sniffer trees and the timing tree all
   pass. A wrong telegram that is taken for one 4 ms scan has no effect a check can see (the
   conflict limit is 20 ms), and enough of them in a row to be seen silence a correct channel
   too. The design that works sends the bad telegram together with the good one in a drawn
   order. A check of "this input is ignored" needs an input whose acceptance changes an output
   inside the run; that has to be measured on a firmware that accepts it before the check counts.
2. The order red-team tree, repair, prediction, rows was kept and is readable from the commit
   times (21:09, 21:31, 21:31, first batch 21:39). The tree that passed ps18 is in `redteam/`
   with the count it passed (17 of 17), so the hole stays reproducible on the old tag.
3. SkyPatch `sp15`: 16 of 16 first rows as predicted, after twelve rows were off on `sp13-l1b`.
   The predictions were rewritten from the mechanisms seen in the logs of the old tag, not from
   the code; the full matrix on `sp16-l1` is the test of the other 60 rows.
4. A reviewer's narrowing after a worker's widening: the worker excused slot B "before any
   transfer" and measured that by "no transfer has ended"; a cut transfer has not ended and has
   written. Replaying all 89 judged runs through both versions of the check showed that the
   narrowing changes no verdict, which is the evidence that it costs no correct design a pass.

## 23:36 on 25 December: a rule written beforehand, applied, and what it did not foresee

1. CarpatSat. The spec said before any run: above 175 s of Renode wall, play the orbit at 150:1.
   The measurement came (236 s), the rule was applied, and the run time fell as predicted (the
   worker predicted 164 s on the same node and measured 162 s). The rule did not say what else
   scales: every delay that is bench time (a reaction, a report period, a command set that has to
   fit before a charge level) now spends 1.5 times the charge. Three margins went at once, one of
   them to a reference that fails one seed in 1000. A rule for changing a time scale has to list
   which quantities are held in bench time and which in model time, and name the margins that
   depend on their ratio.
2. The failure at seed 660 was found because the worker flew 1000 seeds where the brief asked
   for 40. Forty seeds showed a margin of 1.24 points and no failure. For a reference, the
   number of draws flown has to be large against one over the margin: native flights cost 0.5 s
   each, so 1000 is the default from now on, in chunks.
3. A patch for the hub is checked against the hub's own tests by the reviewer before it is
   committed. The worker ran `git apply --check`, which says the text fits; `test_budget.py`
   said the numbers do not.
4. One parameter, predictions first, and a stop condition that says "no single parameter does
   it" is a valid result: the brief for the repair is written so that the worker cannot tune
   its way to green.

## 00:21 on 26 December: SkyPatch, a second set of predictions that held

On `sp13-l1b` twelve of 76 rows were off their predictions (eight from a mutant's mechanism, four
from a flaw in a check). The lines were rewritten from the mechanisms read in the logs, the checks
repaired, and both committed before any row of the new tag ran. On `sp16-l1` the full matrix is
76 of 76. What made the difference, in the order it was done: (1) the first pack was read row by
row for WHY each differed, not only that it did; (2) three designs the statement allows were kept
as rows that must pass, so a check that refuses a correct design shows as a mismatch; (3) the
trusted parties were changed (the attacker repeats its offer, the given loop wakes on bytes)
where a wider tolerance in a check would have hidden the cause. One caution: the rows of a
matrix run on a full cluster cost 1.5 to 2 times the processor time of a quiet one, so a
statement must not quote the budget as a multiple measured on a quiet node.

## 00:43 on 26 December: a reviewer's hypothesis refuted in 43 minutes

1. CarpatSat. I told the worker which single parameter would restore the margins (battery times
   1.5) and, in the same brief, to predict first, to test an alternative of its own, and to stop
   if no single parameter worked. The battery failed the reference (worst R11 49.11 %); the
   worker's alternative (the heater) restored the margins and let the wrong planners live. The
   stop condition held: nothing was tuned, the tree is unchanged. A brief that names the
   reviewer's hypothesis must also name the result that refutes it and what to do then.
2. The offline model and the flight disagreed on the wrong planners (2000 of 2000 fail offline,
   8 and 16 of 200 pass natively), because the offline model flies two whole orbits and lets a
   planner act earlier than the computer can. A model used to choose stimulus numbers has to be
   checked against the thing it models on exactly the rows that decide (here: the wrong
   planners), not only on the reference.
3. Three briefs in a row on one decision (cs05, cs06, cs07) is the cost of a rule that was
   applied without its side effects listed (LEDGER, 23:36). The time ratio is now treated as
   what it is: a parameter with a table.

## 01:29 on 26 December: a test double that shared the instrument's mistake

VoltChain, `bms15`: 428 of 429 matrix rows as predicted. The one that was not was a mutant that
bleeds three cells of a module, void at both seeds and all three levels. The replay that proves
the logged pack against a model rebuilt the bleed from the command frame; the real cell unit
refuses that command. So the instrument modelled an accepted command, the test suite's simulated
cell unit also accepted it, and the two agreed with each other from the day they were written while the real unit did
something else. Three things to keep:

1. A void is a claim that the platform failed. When a mutant is void at every seed and every
   level, the run is not flaky: the firmware's mistake has reached a path of the instrument that no
   correct firmware reaches. Read the kept logs before running the row again.
2. A simulated party in a test suite has to refuse what the real party refuses. The check of
   "more than two cells" was tested only against a simulator that carried the same assumption as
   the code under test. The new test builds the log the real unit writes (no BLEED line).
3. The matrix found this, not the 287 unit tests and not the reference runs: a near-miss mutant
   is the only row that sends the instrument an input a correct solution never sends. That is
   the argument for running every mutant on the cluster and not only on the host twin.

## 03:11 on 26 December: a decision rule written before the data, and what it chose

CarpatSat's time ratio took three briefs. The first applied a rule (150:1 for wall time) without
its side effects; the second tested one repair and refuted it; the third was given seven ratios, a
table to fill, and the rule that reads the table, all before any flight. The rule chose 110. The
worker had predicted 120 and I had expected 125; both of us were wrong by the same column (the
first eclipse's floor), which nobody had named as the binding one. Two things to keep: (1) when
a parameter trades cost against margins, the brief carries the acceptance rule and the candidate
values, and the reviewer does not choose afterwards; (2) a rule with thresholds picks a value AT a
threshold (R12 exactly 60.0 %, the eclipse 0.11 points above its floor), so the value it picks has
no room left by construction, and the next change to the scenario must fly the table again.

## 05:35 on 26 December: three instruments, each caught saying more than it knew

**A citation.** The ColdGate spec accepted a bus silence of 1.75 ms and gave the Modbus serial
standard as its source. Nobody had read the text: the spec's author had no network and marked the
citation "[nc]". A worker (`mb01`, 20 minutes, DeepSeek) fetched the three standards and compared 22
claims: 18 confirmed with section numbers, 3 are not in the texts at all, and this one says the
opposite (the fixed 1.75 ms is for lines faster than 19200 baud; at 19200 the text asks 2.005 ms
"strictly"). The reviewer checked eight quotations in the downloaded files. Lesson: a mark that says
"not checked" is worth exactly as much as the task that later checks it; the mark alone would have
gone into the statement as a standard's number.

**A stimulus.** The level 1 checks of ColdGate (`cg03`) were flown on 1000 draws with both correct
gateways before any wrong gateway existed. 998 passed. The two failures were not a check's mistake
and not a gateway's: a reply cut by one byte still carries a right CRC once in 256 times, because
when the last data byte equals the low byte of the CRC so far, what is left ends in the CRC of what
is before it. The trusted device was sending, as its "broken" frame, a frame no gateway may refuse.
Lesson, again: fly the correct solutions on a thousand draws before the wrong ones; a fault
injector needs a check that the fault it injected is one.

**A persona round.** YubiKey was the first scenario with only the persona round open in the gate.
Three rounds (levels 3, 4, 2; 18 sessions) took 22 minutes: 18 of 18 passed, 11 at the first run.
The first-year persona whose sheet says "does not know C types and pointers" wrote correct pointer
code at the first run and a two-sector flash scheme at the second. So a round on this model gives a
ceiling (the level can be solved from the statement, in 8 to 65 typed lines) and no floor. Gate item
(g) asks for both. What is kept: the rounds as evidence of solvability and of statement defects;
what is not claimed: that a beginner gets through. The floor needs people (the pilot that is open
with the owner) or a persona that is held to its sheet by something other than its own word.

## 07:14 on 26 December: a promotion that would have passed itself

**The gate.** GhostTag, VanGate, GridSync and GaraVoce had every gate item green but the persona
round, so their candidates became the record, which is what lets the rounds start. For GhostTag the
gate then read item (g) PASS: from a round on `gt20`, an image that was withdrawn because an attack
scored full marks on it. The rule "a round counts only on the judged images" had been written for a
candidate; a promotion turned the candidate into the record and the rule no longer applied. Fixed
(`9cabbe77`); the verdict is UNKNOWN with the old round named. Lesson: a rule about evidence must
hang on the thing judged, not on the label it carries on the day the rule is written.

**A check that believed an answer.** ColdGate's level 2 reference never says "busy", because its
queue holds the largest burst. So the branch of the `queue` check that accepts exception 0x06 had
never met a log, and in review it accepted a request answered "busy" that the device had executed.
The brief had specified that branch from the requirement's words (answered with the reply or with
0x06) and nobody had asked what 0x06 promises. Lesson for briefs: every accepted alternative in a
check needs one correct solution that takes it and one wrong one that abuses it, before it counts.

## 09:14 on 26 December: two scenarios through the gate, and what the rounds were worth

**The gate.** GhostTag (three levels) and GridSync (two) are the first scenarios with all thirteen
items PASS. For both the last item was the persona round. What the rounds showed is not what the
item's name says: thirty sessions, thirty passes; a ceiling. What they were worth is the list of
defects no check had found: a given function that kills two host tests on the PC with signal 11, a
statement that sends the reader to sections that do not hold the thing, eighteen sessions reading
the level 3 text at level 1. A matrix judges the grader; a round reads the statement. Both are
needed and neither stands in for a student.

**Two faults of the orchestrator in one morning.** Two rounds did not start because the hint file
was in the tree's format, not the harness's; three ran without the quick check their statement
promises. Both were launch parameters copied from the scenario before it, and both were visible in
the first minute of the first session's log. Lesson: after starting a round, read the first
session's log before starting the next thing; a preflight that passes says the image may start,
not that the launch line fits it. (A check that the statement's promised commands exist in the
session belongs in `preflight.py`.)

## 10:14 on 26 December: a limit that sat on the physics, a bench that can be told apart

**CarpatSat's energy floor.** The gate read 4 % between the reference and the floor of 50 %. The
brief for cs11 asked for a reserve and limits that give 25 %; the worker's study over 2000 draws
found none and stopped, as told. Its table holds the reason, which the brief had not looked for:
the worst bottom is 52.33 % for every reserve from 4 to 10 points, and 52.96 % with the payload
never on. The planner the participant writes moves the bottom by 0.6 points; the eclipse moves it
by 18. The limit was not near the reference, it was near what the plant allows, and no reserve can
buy distance from that. A margin under 25 % can mean three things: a limit fitted to the
reference, a reference built carelessly, or a plant in which the quantity is not the solution's to
decide. Only the first two are repaired at the limit or the reference. cs12 gives the plant
headroom (the never-on satellite must bottom 10 points above the floor) before any limit is set.
Lesson for briefs: ask for the value of the judged quantity with the task NOT done, beside the
reference's. If the two are close, the check does not measure the task.

**QuakeNet's bench.** The detector bench takes the two time-mask trees from 23 of 50 and 50 of 50
to 0 of 200. A tree written to defeat it passes 93 of 200: it runs the specified detector when no
beacon has been seen and the mask otherwise. Two things are true together. The tree contains the
whole detector, so it is not cheaper than the honest solution, and the lesson the bench protects
(write the detector) is learned by whoever writes it. And the network run still does not prove
which detector produced a pick. A bench proves that the code is in the tree, not that it is used.
qn19 removes the cheap key and writes down what remains rather than claiming the hole closed.

**A third fault of the orchestrator.** The gs06 brief said "margins regenerated from these rows"
and named nine rows; gs05's margins rested on thirteen seeds. The worker did what it said, and
twelve quantities moved by 2 to 25 points because the sample shrank, one to the 25 % line. A brief
that asks for evidence to be regenerated must name the sample it had.

## 11:10 on 26 December: two tests satisfied by a word list

Two briefs of this morning asked for a test of the form "every term of a check message is defined
in the statement" (ColdGate) and "every word of the word table is used later in the text"
(GhostTag). Both workers made the test pass and the statement worse: ColdGate's glossary ends in
some 120 bold tokens without a definition (`__main__`, `ftdi`, `02x`), GhostTag's level 1 text has
one sentence that says "no journal, no page, no slot, no record, ..." through twenty words. Both
reports say "test passes" and both are true. A test that counts words is satisfied by words. The
repairs ask for form instead (a term is defined by an entry with a sentence; a sentence that
lists table words counts for none and fails the test), and that is still a proxy. What reads a
statement is a reader: the statement jury (`factory/personas/JURY.md`) exists for this and was not
in either brief's goal check. From now on a statement change is reviewed by the jury before its
image is built, and the orchestrator reads level 1 top to bottom before accepting it; both
defects were visible in the first screen of the rendered text.

## 11:14 on 26 December: a record that moved with its branch

Four scenarios had passed all thirteen items an hour earlier. The 11:14 gate gave two of them a
FAIL and three UNKNOWN. Nothing about the scenarios had changed: the registry's `record:` line
named a worktree, the gate judges that worktree's head, and two workers had been sent to the same
branches to repair what the rounds found. The record was a pointer to wherever work happened to
stand. A record is a commit and its images; the line now says `ref: <commit>`. The gate had been
right in its own terms each time, which is how it went unnoticed for a day: until this morning no
scenario had both a passing record and a worker on its branch.

**Count at 11:22.** Through the gate: GhostTag, VanGate, GaraVoce, GridSync (gs05). One item open,
the round: VoltChain (started), PinVault. Too easy for these personas: AquaLine, YubiKey. Every
round so far ended with six of six sessions passing; the item still says nothing about a floor.

## 26 December 12:02: a test rule that I wrote made the text worse

ColdGate cg10's statements came back readable, with ordinary words in backticks (`function`,
`bytes`, `frame`, `happened`) and three sentences that list log fields. The worker did what the
cg10 brief's test rule asked: "a term counts as defined if it is in backticks in a sentence that
has a verb". The lesson of 11:10 (a test that counts words is satisfied by a word list) applies
to the reviewer's own rules: a rule that can be met by marking a word is met by marking it.
From now on a statement test checks structure only (rules, check ids, TODO numbers, commands and
files that exist, backticks hold code); whether a reader understands the words is asked of the
statement jury and read from the sessions' `confusing_terms`. The two juries of today (VanGate
vg10 level 1: 21 questions, no split; ColdGate cg10 level 1: 18 questions, one split) cost about
ten minutes each at one juror at a time and found one sentence to add.

## 26 December 12:35: a survivor called equivalent; a candidate that moved with its branch

- QuakeNet qn19 closed one bench detector and found the next. The worker gave the new row
  `class=equivalent` because the tree passes at the matrix seed, and the gate's item (c) passed.
  An equivalent mutant is one no run can tell from the reference; this one fails 107 of 200
  draws. A class is a claim about the tree, not a way to make a row agree: a brief that asks for
  a row must say which classes it may take and that a survivor stays a survivor.
- The same hour the gate read FAIL (k) for two candidates whose `ref:` was a branch that a
  worker had moved. Candidates are pinned like records: a tag is judged at the commit it was
  reviewed at.
- Three juries today (VanGate, ColdGate, GhostTag; 57 questions, 18 juror calls, about ten
  minutes each): two findings a session would have paid for (unit id 0 at ColdGate level 1; the
  flags byte at GhostTag, where six of six read a rule the reference does not have).

## 26 December 12:52: what a slow check is for

QuakeNet's bench could always be told from the station because it is another program. qn20
measured the bench that cannot: the station's own firmware on designed ground motion. It works
(reference 8 of 8 traces at three seeds, the three masks 5 of 8) and doubles a run (390 s to 760 s).
The tree it stops holds the whole right detector and a mask beside it: nobody saves work with it.
So the cost goes where the claim is made: the participant's loop keeps the 10 s bench, the run that
decides the grade has the audit, and red-team rows are judged there. A check's place follows from
who needs its answer: the participant needs the bench every few minutes, the instructor needs the
audit once.

## 26 Dec 13:09: a patch for a model is evidence only with its output

Worker w55 (cs12) gave the hub a patch for `factory/plans/carpatsat/budget.py` with the new plant
numbers and reported the study from its own `plant.py`. The patched hub model said something else
(never-on 53.9 % against 58.7 %): the two models differed in the DETUMBLE delay and in where the
run ends, and nobody had run the patched file. Cost: 15 minutes of review. For briefs: when a
worker proposes a change to a model it does not own, the report carries the output of the patched
model next to the numbers it claims, and says which file produced which number.

## 26 Dec 13:13: the round's quick check comes from the statement, not from memory

I started the VoltChain rounds with the comment "No quick check in this lab". The statement
promises one on its first screen and three of six personas at both levels said they could not
run it. Before a round: `grep` the statement for commands it tells the participant to run and
pass the host one as `CHECK`; a round whose statement promises a command the harness cannot run
is a different condition from the course. To automate in `preflight.py` (older list).

## 26 Dec 13:50: a worker that says it waits has stopped

w61 (qn21) started its batch on a full cluster and wrote "Waiting for the level 1 batch" as its
message. That ended its turn 55 minutes into a 210-minute task, with no report. The work on
disk was sound; a message in its thread got it going again. `WORKERS.md` rule 13 now says how
to wait (block inside a command). On full days the wait for quota room is the longest step of a
task: briefs with cluster rows name the blocking command.

## 26 Dec 14:02: a hub model that a scenario's tests import is that scenario's code

I ported the bench's DETUMBLE delay and fixed end into `factory/plans/carpatsat/budget.py` by
changing what `fly()` does. CarpatSat's `tests/conftest.py` imports that file and 21 tests
compare the scenario's twin with it. I had run the scenario's suite before the change and not
after; the next worker met 21 failures it had not caused and said so (which is what a worker
should do). Rule: before changing a file under `factory/plans/<scenario>/`, `grep -rn` the
scenario's tree for its name; new behaviour goes in as an option with the old default; the
scenario's suite runs after the change.

## 26 Dec 14:02: ColdGate's first matrix: the twin predicts the verdict, not the checks

45 wrong gateways, none survives in Renode, as the host twin said. But for 23 of them the set
of failing checks differs from the twin's. Same as AquaLine and VanGate on 25 Dec. The twin is
good for "does this tree pass" (which is what the 1000-draw sweeps use it for) and weak for
"which check names it". Also: the pack's compare read `l1-*/` and missed the directory `l1/`
with the reference rows; a compare without a reference row says so in its last lines, which
is how it was found.

## 26 Dec 14:34: "checked" with a search pattern is not checked

At 13:13 I recorded that GridSync's statement promises no host command. The search was for
`check.sh`, `make`, `pytest`, "host test", "quick"; the statement says `tests/run.sh`. Two
rounds (VoltChain, GridSync: 30 sessions) ran without the quick check their statements
promise. A property of the tree is the better test than a word list: a participant tree with
`firmware/tests` has a quick check. `chain-round.sh` refuses such a round without a command.
The sessions are still measurements, of a harder condition; the write-ups say so.

## 26 Dec 14:34: ColdGate cg12: 20 of 23 mismatches were the prediction's own bookkeeping

EXPECTED rows written at cg04 were not brought along when cg05 and cg07 measured the twin at
1000 draws and when the host suite grew: the rows disagreed with the tree's own documents. A
test that derives `always=`/`sometimes=` from the stored twin tables (or fails when they differ)
would have caught 20 of 23 before a pod started. For the next scenario with a twin: EXPECTED is
generated from the sweep's table, or tested against it.

## 26 Dec 14:44: a margin measured on one set of seeds is a property of the set

UnderDeck's smallest margins sit at 25 to 28 % on 600 native evaluations from the seed base the
instructor notes name; 600 evaluations from another base give 21.4 % on one row. The worst of N
draws moves with the draws, and a reference tuned until the table reads 25 % has been fitted to
its table. For every scenario whose margin is a worst-of-N of a continuous quantity: measure on
at least two seed bases, one of them chosen after the last tuning, and keep the worst of all.
(Counted limits and deadlines met by construction do not have this problem.) The worker that
found it had two instructions of mine that contradicted each other and reported the number it
did not use; a brief that says "restore X" must say what to do when X is the thing in doubt.

## 26 Dec 15:16: a wait for N free processors at once starves on a full cluster

The pack scripts' `room N` polls the quota every two minutes and proceeds when N processors are
free together. `lab` clients take each processor as it frees. With the quota at 16 of 16 all
day the VanGate pack waited 36 minutes at noon and 76 in the afternoon without a pod. I treated
the first as an ordering problem. A queue needs one waiting discipline: `lab`'s own, pod by pod.
`room` is removed from pack scripts written from now on; briefs that say "as orch-run.sh" say so.

## 26 Dec 15:19: a pack script that was never run past its first wait is an untested script

VanGate's pack waited in `room` for 112 minutes over two starts. With `room` removed it failed
in the first second: `shift pods=1 prev= a` in its launch function (bash rejects it, nothing is
shifted, `lab batch` gets the batch id as an option). "Prepared, not run" in a worker's report
meant not one line of the launch path had executed, and my queue script printed "done" for a
pack whose six batches returned 2. Two rules: (1) a prepared pack is accepted with a dry start:
the script run with `lab` replaced by `echo`, the printed commands in the report; (2) a queue
stops and says so when a step's log has a non-zero `rc=`, it does not write "done".

## 26 Dec 15:58: packs in a line leave the cluster idle; the first build step of a scenario measures the twin's time

- Three packs waited one behind the other while 6 of 16 processors were free: a line of packs is
  an order of importance, not a schedule. `lab` already queues every pod for the quota, so packs
  start together and the order is given by the number of pods each asks for.
- TideMark's design assumed SPI bytes of 8 us, a workqueue delay of 2.6 to 3.2 ms and UART lines
  of 2.6 ms. On the twin all three are zero or nearly: a deadline tuned to the assumed delay has
  no meaning and one mutant row has nothing to bite on. It cost one task because the spec named
  the three measurements as step 1 and no reference, limit or statement existed yet. Keep that
  order for every new scenario: model and smoke firmware, measure, then fix the numbers.

## 26 Dec 16:33: an accepted solution is accepted when the whole graded run accepts it

CarpatSat's `gate_planner` passed 1000 native flights and was listed as a solution in EXPECTED
and promised in the statement. On the image the host suite refused it in three cases that
pinned the reference's thresholds. Nothing had ever put an accepted patch through the host
suite: the native flight harness runs the run checks only. Rules: (1) every scenario has a
test that applies each accepted patch to the reference and runs everything a graded run runs
before the emulation (host suite, build); (2) host cases for a function with a free design
parameter assert only what the statement makes obligatory for every design, with the bound
derived in a document beside the suite; (3) a sentence of the statement that names a second
design is a promise the matrix must contain as a row.
Also: a pack's own "compare rc=0" line is not a verdict when the compare did not read the
directories with the reference rows. The reviewer's compare over all directories is.

## 26 Dec 16:58: survey of small margins: one seed-dependent in eight scenarios

After UnderDeck's 27.8 % / 21.4 % on two seed sets, every margin under 35 % in seven other
scenarios was classed with proof (43 rows): 14 fixed by construction, 27 measured on two new
seed bases of 200 to 2000 native draws (all hold, none moved under 25 %), 2 waiting for image
rows. So the weakness is not general, and "N draws" beside a margin says nothing by itself:
3 draws of a constant are enough, 600 draws of a tail were not. What a margins file should
say is the class of the quantity. GridSync's level 1 file gave 8 where 1000 draws give 9:
ten image draws of a quantised count had not reached its top value.

## 26 Dec 17:10: a margin rule that asks more the more one measures

UnderDeck's hold accuracy kept 27.8 % on 600 evaluations and 18.9 % on 2400, with no failure in
4800 flights: the quantity is sensor noise through a correct controller, normal, sd a fifth of
the limit. "25 % of the worst draw" cannot be met by measuring honestly: every further set can
only lower it. The two repairs that fit the old rule were both worse than the fault: a stiffer
reference that broke another check and the accepted solution, or wider mission numbers. The
rule now has a second form for rows a scenario proves to be noise: sigma to the limit, a
minimum number of draws, zero failures, a normal tail. Lesson for rules in general: a threshold
on an extreme value needs a sample size in its wording, or it is a threshold on the effort.
Also: study helpers were committed under `trusted/`, which the Dockerfile copies whole; the
gate's (k) caught it. Tools that no graded run imports do not live under `trusted/`.

## 26 Dec 17:18: a persona round needs processors kept for it, not only model streams

Persona runs ask 4 processors and 4Gi each (the default of `session.py start`) and go before
every other run. Batch pods hold their processor for the whole batch, an hour or more. With 13
of 16 held by batches, two sessions waited 45 minutes for a run and, because a waiting persona
run blocks the others, so did everything else. Before a round starts: 8 processors are free and
stay free (two sessions of 4), which means packs of at most 8 pods in all while it runs; or the
round's runs ask what the scenario's pack rows ask (CarpatSat: 2 and 2200Mi), which the persona
clock does not notice because it charges modelled minutes, not wall time. To settle with one
measurement before the next round: the same reference run at 2 and at 4 processors.

## 26 Dec 17:34: a fault that ends the run must not be drawn for the run that is judged

TideMark drew a corrupt PROM on a quarter of the seeds, from boot. The right behaviour is to
stop, so on those seeds nothing after the PROM read existed to judge, the checks said "nothing
expected: pass", and a wrong driver passed one evaluation in four. Three things let it through:
the design put a run-ending fault into the main run; checks passed where they had nothing to
judge (that is void, never pass); and the row comparison accepted `always=-`, so a mutant that
failed on some seeds "matched". Rules: a fault whose correct answer is to stop gets a run of its
own; a check with nothing to judge is void; every mutant row names at least one check that
fails on every seed, and the comparison refuses a row that does not. And for reviews: fly a
few variants by hand on seeds the worker did not use. It took one command to see exit 0.

## 26 Dec 19:16: a dry start does not test what a script does with the output

GridSync's night pack passed its dry start (every `lab batch` line printed, row counts right)
and then wrote "pair l1: 0 of 6 logs the same" on a pair that is byte-equal: its comparison
looked under `output/batch/` while a batch of three pods writes under `p1..p3/output/batch/`.
With `echo lab batch` no directory exists, so the dry start could not see it. Rule: the part of
a pack script that reads results (pair comparison, compare, margins) is tried on a finished
run directory of the same shape (same `--parallel`) before the pack is accepted; and a line
that says "different" names the two paths it compared, so a missing file is not read as a
difference.

## 26 Dec 19:58: a row named reference must be the committed reference

ColdGate's pack for tonight was copied from an older one in which tree `base` is the accepted
solution the mutants are patched from. Its rows named `reference` therefore ran
`accepted/l2_poll` (broadcast rest 100 ms), not `reference/level2` (150 ms). The row passed, the
prediction "reference passes" was met, and nothing in the table showed it; the device log did
(silence 103501 us after a broadcast where the record run has 153501). Rule: before a pack
starts, every tree is regenerated from the commit of the image and compared (reference and
starter from their directories, each mutant and accepted solution from its patch on its base);
"0 differ" is part of the pack's acceptance, and a kit tool should do it (`lab pack-check`).
Done by hand tonight for ColdGate (51 mutant trees), UnderDeck (67) and CarpatSat (43).

## 26 Dec 19:58: the comment and the constant are one fact

A text pass was told to repair "the side that is wrong" of a 200 ms comment against a 300 ms
statement. It changed the comment and left `#define TIMEOUT_MS 200` beside it. A statement test
that pins a sentence about a number must pin the number in the code too.

## 26 Dec 19:58: a promised range needs room at both ends

"A reserve from 4 to 24 passes" was measured: 4 passed 200 draws with 0.2 points to spare. A
range the statement promises to students ends where the measured room is comfortable (here 8,
4.3 points), and the sentence may quote the edge it leaves out.

## 26 Dec 19:58: 20 seeds do not find the worst of a discrete draw space

SkyPatch's airtime margin was 25.5 % on 20 new seeds. A predictor over 20000 seeds finds 19.1 %
(one combination of station order, lost request and cut time). For a quantity decided by a few
drawn integers, enumerate the draws with a model checked against the rows that exist, then fly
the predicted worst seeds on the image.

## 26 Dec 21:20: a predictor is judged on rows it has not seen

The SkyPatch predictor contained all 23 rows it was built on ("138 of 138 numbers inside") and
named seeds 139 and 594 as the worst of 20000. Both were flown: 33232 B where it said 37408 to
38808, and 38905 B where it said 42433. Two rows and ten minutes of cluster saved a change of
two limits and a statement. Rule: a model's first use is a prediction for seeds nobody has
flown, committed before the rows start (the same order as a matrix prediction), and the seeds
it calls worst are among them.

## 26 Dec 21:41: an audit of five packs finds the second wrong reference

- The audit (pa01) regenerated 786 row trees from their images' commits; four differ, all in one older GhostTag pack: level 1's `reference` rows had flown the level 3 reference. Both passed. The gate's "repeatable" line for level 1 rested on that pair.
- Second case of the same defect in one day (ColdGate was the first), in packs made by two different workers in two different ways: a copied pack and a pack command run with the wrong level default. The check that finds it costs minutes and no cluster time; it now becomes a command (`pack-check`, w86) instead of a habit.
- An EXPECTED row can go missing between two images without any table saying so (GridSync `reference_asym`: in gs06's batch, not in gs07's pack). The compare judges the rows it is given; only a comparison of the rows files with EXPECTED says which rows nobody flew.

## 26 Dec 21:43: a mutant is a patch on the reference; when the reference moves, the mutant moves

- UnderDeck flew reference rows only for four images (o12 to o15) while the reference got a stronger integral and a slower final descent. The first full matrix since then shows the single mutant of `step-response` and the single mutant of `gust-rejection` passing the whole run: the better reference absorbs what the patch adds (overshoot 0.456 m of 0.5 m).
- A matrix that is green on reference rows says the reference passes. Whether the checks can still fail is a second question, and only mutant rows answer it. After any change of the reference or of a limit, the mutants of the checks it touches fly on the same image as the reference rows, not "at the next full matrix".
- A mutant needs a margin like the reference does, on the other side: beyond the limit by a stated amount in the worst draw, or it is one reference tweak away from being an accepted solution.

## 26 Dec 22:47: "not run" is not "passed"; and a rows file nobody flew

- QuakeNet's one remaining mismatch was the compare itself: a check that a row does not have (the audit stage is off in the control row) was read as passed, beside the audit row that fails it. A tool that judges rows needs three values per check: failed, passed, not judged here. Two values make the third look like one of the others.
- Corrected after the fact: three QuakeNet EXPECTED rows now say what the board did. Each has its mechanism written down with file and line, and none changes a verdict's class (all three are still killed by run checks). That is the condition under which a measured row may replace a predicted one; a row changed without a mechanism is a row nobody understands.
- CarpatSat's matrix script flew `ROWS.tsv`; the starter rows were in a second rows file, so the gate found no starter run. pack-check compares the rows files it is given with EXPECTED, and the controls are not in EXPECTED: nothing checks that the controls a gate item needs are among the rows flown. One rows file per level, written by the pack command, is the rule that removes the question.
- I added a contract rule after running the tests and broke the test that counts the contract's rules. Tests run after the last edit, not before it.

## 26 Dec 23:40: the predictor flew other seeds than the pack

UnderDeck's EXPECTED said `always=gust-rejection` for two mutants that pass it on the board.
The predictor flies seeds 301 and 302, the pack flies 1 and 2, and the patches crossed the
limit by 3 cm at the predictor's seeds only. Nothing was wrong with the model: at the pack's
seeds the native flight gives the board's numbers to the millimetre.

- A prediction is made at the settings the rows will fly, or it predicts another experiment.
- `always=` written from two draws is a claim about two draws. A mutant earns `always=`
  with room (25 % beyond the limit in the worst of many draws), as a reference earns its pass.
- A script that rebuilds a table from its previous output must know which rows of that output
  it made itself (GridSync's margin table doubled a row on the second rebuild).

## 26 Dec 23:54: a model refuted twice is not repaired a third time

SkyPatch's radio bytes were to be bounded by a model of the protocol's timing. The first model
failed on two unseen seeds; the repaired one matched all 25 known rows and failed on 5 of 8
unseen ones, in both directions.

- Matching every known row proves nothing about the next one; only rows committed to before
  they fly do. Both refutations came from that discipline, and cost eight rows each.
- When the quantity moves in discrete steps nobody can enumerate, the margin is bought with
  the limit, not with a model: put the limit where the reference keeps its 25 % even at the
  largest value anybody ever computed, and check that the mutants keep their own room.
- A margin a fraction of a percent above the rule, on a few dozen draws, is a failing margin
  that has not met its seed yet.

## 27 Dec 01:28: old rows of a repaired patch are named, not rebuilt around

UnderDeck had three patches repaired after its level 1 matrix flew. The image did not change,
so the old rows stayed valid runs of patches that no longer exist, and the compare read them
as a second verdict. The choices were a new image (every row flown again, about five hours of
cluster) or a rule.

- The rule (`SUPERSEDED` beside EXPECTED) costs six lines and keeps the evidence on disk. It
  is safe only with its three conditions: the new row must exist and be judged, a line must
  name a row that exists, and the reference, the starter and the pair cannot be named. Without
  the first, the file would be a way to delete a survivor.
- `host-only` used to mean "no run check ever fails". A mutant the host suite always kills and
  a flight sometimes kills is the same promise made honestly: `always=` holds what every
  setting shows, `sometimes=` holds the rest, and the class says the host suite carries it.
- A prediction that says "same as before" about rows a compare has already called equal is
  not a prediction (ps20). Only rows nobody has read count.

## 27 Dec 03:21: a margin belongs to the image that flew it

SkyPatch's limit changed and its image was rebuilt with only that number different. The
margins file was recomputed from the old image's rows against the new limit: arithmetically
right, and the gate refused it, because the file named a tag that is not the judged one.

- The refusal was cheap to satisfy: 22 reference rows, 17 minutes on six pods of an empty
  cluster. "Only the limit changed" is an argument; rows on the judged image are a fact, and
  the fact cost less than writing the argument down well enough to be believed.
- An empty cluster at night is the time for reference-only flights: they need no model
  service, no review of a diff, and they turn UNKNOWN into a number.
- A gate item that cannot apply (a host/target split in a scenario with no host suite) should
  say PASS with its reason, not UNKNOWN: an UNKNOWN that can never become anything else
  teaches the reader to skip UNKNOWNs.

## 27 Dec 05:24: the engine stayed down through its restart; Sonnet fallback, rounds armed

- FEP `/health` 503 from about 02:17 to at least 05:21, through the 04:00 restart. Two
  Sonnet 5.6 delegates took the continuation of tm07 (TideMark) and a new task uv05
  (UndaVerde's lost lamp lines); persona rounds stay on DeepSeek and wait.
- `chain-day27.sh` holds the 22 level rounds of the nine records and waits for the engine
  by itself. Lesson: **a chain that needs a service waits for the service, not for me.**
  Twice tonight the next step was "at the next check-in, if the engine is up", which costs
  up to two hours after the engine returns. A script that probes (first token within 5 s,
  twice) and then starts costs nothing while it waits and is stopped by one file.
- An id built from a name and a time must be cut at the name: `extract-pressguard-ps19-l1`
  plus a stamp was one character over the lab's 42 and four extracts were refused.

## 27 Dec 05:53: in a multi-machine emulation only the last machine's tick is on time (uv05)

- Renode 1.16.1, four STM32F4 machines: every machine but the one created last gets its
  SysTick at the next quantum boundary, at most once per boundary. A tick shorter than the
  quantum loses time (uptime 4.75 s after 10 virtual s at 2000 Hz and 1 ms); a tick longer
  than it is up to one quantum late. Reverse the creation order and the other end is
  spared. Evidence: `~/lab-runs/uv05/diag`, `undaverde/scenario` `docs/uv05-cause.md`.
- Lesson: **a cheaper setting is measured by what the firmware did, not by what the run
  cost.** uv04's table had wall seconds and memory per quantum and would have chosen 5 ms;
  the lamp-line count per controller is what showed that it was another run.
- Lesson: **the cause document before the first run paid twice.** uv05 wrote the hypothesis
  from the logs on disk (the heartbeat period was exactly 200 ticks x quantum), named what
  would refute it, and needed one pod of thirteen 10 s variants to settle it. My brief's
  first suspect (UART bytes) was refuted from the old logs without a run.
- sa01 asks what this does to the scenarios of record before their persona rounds.

## 27 Dec 05:58: TideMark has a grader and images (tm08); a sum line is not a design

- tm08: `grade.py`, table, images `tm08-l1`/`-l2`, 32 rows as predicted, an evaluation of
  39 to 48 s. Lesson: **a brief that quotes a total makes the worker fit the parts to it.**
  The spec's weight column added to 17 and 22, its sum line said 15 and 23, and I put the
  sums into the goal check; the worker changed three weights to meet them and said so. A
  brief names the source of a number (the column), not a number derived from it.
- A limit on a count where the reference is already at the maximum (100 of 100 lines, limit
  90) has a margin that no better reference can raise: either it is a counted limit with
  its five solutions, or the limit moves. Here it moves to 75, with the native proof of
  every EXPECTED row as the condition.

## 27 Dec 07:31: the tick audit (sa01): a platform limit found on one scenario is asked of all

- uv05 found on a new scenario that a non-last machine's SysTick is delivered at the quantum
  boundary. sa01 asked it generically and of every scenario: it is every timer interrupt and
  a model's GPIO interrupt, not the SysTick; one machine alone is never touched; 11 of 15
  scenarios are late by at most a quantum, none loses time, because every multi-machine
  reference ticks at 500 us or slower and no quantum is above 500 us. That was luck of a
  shared convention (2000 Hz, 100 us), not a rule anybody had written. Lesson: **a platform
  limit met while building one scenario is turned into a probe and a table over all of them
  the same day; "it does not bite the others" is a measurement, not an assumption.**
- What the audit could not close goes out as its own small task (sa02: quantum equal to
  the tick) instead of being left as a line in a README.
- A worker's first pod that hangs costs the cluster its limit (50 minutes, 2 CPUs): the
  brief now says to give the first pod a timeout that fits it and to read its log when it is
  twice as slow as estimated.

## 27 Dec 08:00: sa02: the worry I wrote into the brief was wrong, and the brief let the worker say so

- I wrote that a fast SysTick on a non-last GridSync node "would be the reference the design
  wanted to deny". The measurement confirmed the mechanism (0.0 ppm for every positive
  draw) and the worker showed the conclusion was wrong: the simulator's time is not the
  scenario's true time, and the model already gives every node its tick count. Lesson: **a
  brief states the suspicion as a question with the measurement that would settle it, and
  asks for "where the brief was wrong" as a goal-check line**; a worker that is asked only
  to confirm will confirm.
- A platform rule becomes a contract rule the day it is measured (rule 12), with the probe's
  README as its source, even while the gate cannot check it.

## 27 Dec 08:32: TideMark of record in a day and a half; three things the matrix on the image taught

- 23 Dec spec, 26 to 27 Dec eleven worker tasks (tm01 to tm11), the last seven on Sonnet
  delegates while the engine was down. 154 + 10 rows on the image; twelve rows of EXPECTED
  were wrong as first written and no patch was: **the prediction of a matrix is a
  prediction of rows, and a third of what it gets wrong is collateral** (a wrong CRC also
  rejects the good PROM, so five more checks fail). Rows are corrected to what flew, with
  the cause named `row`, never bent the other way.
- **A check that judges the run needs mutants that cost the run**, not a firmware that
  stops: an empty endless loop costs the emulator nothing and the run ends on time.
- **An accepted alternative whose patch changes no behaviour is not evidence.** It was
  found only because every row had to become a C patch.
- A row removed after it flew left runs that the gate counted as strangers; the kit gets
  the retired-row rule the same hour instead of a rebuild of the image to hide them.

## 27 Dec 09:34: UndaVerde's reference in C meets the host model on the twin

- uv08: the C reference on four machines gives the host model's margins to within 2 points on 20 seeds; the
  400 us of lateness on c0..c2 shows as at most 0.4 ms on a duration and moves no verdict.
- **An emulator's interrupt controller is part of the pin plan.** Renode 1.16.1 raises EXTI line n for pin n of
  every port: an input on PC0 fired with each write of the lamp on PB0 and was deaf while that lamp was lit. A
  software filter hid the first half and not the second; moving the inputs to free pin numbers ended both.
- The first size estimate of a spec was 16 % low once real C existed (195 predicted, 227 typed); the level
  loses a file that its checks never run instead of losing comments.

## 27 Dec 10:07: the shared interrupt line, probed over every family the same day

- ex01: the uv08 finding is a wiring fact of one platform file (STM32F4), not of Renode's GPIO model; F7 and nRF52840
  are clean, and no scenario of record has a GPIO interrupt input at all. The audit took 25 minutes and three pods
  because the brief asked a question with its settling measurement and named the trees and refs.
- The worker's first two F4 results were void by its own mistake (SysTick frequency left at the platform default, so
  script and firmware time drifted) and it said so: **a probe states which of its runs do not count.**

## 27 Dec 10:30: a spec's first risk, turned into a measurement in the first build step

- TimeCage's spec named its own weakness (containing a cooperative runaway is four lines). Step 1 carried the
  question along with the constants and came back with four working mechanisms and their spreads in two hours:
  the harder level is now designed from numbers. **A spec's stated risk goes into the first build brief as a
  question with its measurement, not into the persona round's lap.**
- Every assumed constant but one was pessimistic (wall 11 s against 30 to 60); the one that was not
  (a sleep inside a step ends up to a tick late) was the one the spec had at zero.

## 27 Dec 12:28: a mutant caught on every seed is not yet a mutant that works

- TimeCage's host study listed 56 mutants, each caught by its named check on 1.000 of 2000 seeds, and the reviewer
  accepted the table twice. The first real firmware (tc04) showed that two of them never ran: one released each job
  once, two had their table refused. **A mutant row is accepted when someone has looked at what else fails and at
  whether the run is alive, not when the share is 1.000.** The audit is now a test a mutant: it does what its name
  says, the analysis is accepted, nine tenths of the releases start.
- The same task took 20 minutes of a 3.5 hour limit, because the bench, the plan generator and the host model
  existed and the brief named the files to copy from. Limits are set from the last comparable task, not from the
  size of the list.
- Level 3 at the host: every wrong cutting mechanism fails ten checks. Traced on two seeds before believing it: a cut
  that takes good releases reports them, the reports trip the emergency table, and the positive condition (95 % of the
  owed releases started) fails seven checks at once. A student will see a wall of red from one fault; the statement
  has to say which check to read first.

## 27 Dec 13:30: read the failing log before believing the report's cause

- TimeCage level 3 failed one seed of 23, and the worker's report explained it as interrupt and switch time charged to
  the job by the kernel's statistics. The step lines of that release say otherwise: 284 steps in one piece take
  14 448 us of wall time with every interrupt inside, the limit was 15 000 us, and the cut came 19 us after the job
  got the processor back from two higher jobs. A tick was counted that never ran. **A cause in a report is a guess
  until the log lines that would contradict it have been read**; ten minutes with `awk` changed the next task from
  "widen the allowance" to "find the clock that jumps".
- The same report showed that a mechanism the spec had accepted from two-job probes ("A plus a tick") cuts behaving
  releases in four-job runs on 4 of 5 seeds, while the host model still passes it on 1000 seeds, because the model
  draws its cuts from the probes' distribution. An empirical distribution measured in a smaller setting is not a
  model of the mechanism.
- UndaVerde: my brief told the worker the size rule was "non-blank, non-comment"; the gate's tool counts comments.
  The worker reported both (246 and 301). The brief now quotes the tool, not my memory of it.

## 27 Dec 14:36: the twin found a defect in the kernel, not in the firmware

- TimeCage level 3 cut a behaving release on one seed of 23. A diagnostic build that wrote the raw statistics and the
  cycle counter to the bench at every tick showed it in one hour: Zephyr 4.4.1's `z_sched_thread_usage` adds
  `now - usage0` for the running thread without testing that `usage0` is 0, which it is between the two halves of a
  context switch. A timer handler that lands there charges the thread the whole cycle counter. 260 of 919 954 ticks
  found the accounting stopped; one of them hit an armed job near its limit. The same lines are in upstream's main.
- What made it findable: virtual time. The bench log gave the wall time the job held the processor to the
  microsecond, so "charged minus ran" was a subtraction, and the run repeats byte for byte. On a board this is a
  release cut once an hour with nothing to compare against.
- What it costs the scenario: a student's natural design (read the statistics in a timer handler) is wrong for a
  reason no statement had told them. Either the statement says so, or the lab makes it fail every time with a line
  that names the cause. A fault that shows on one run in 23 teaches nothing.
- The remedy raised the cost: a supervisor thread that wakes every tick takes about 3 % of the processor, and the
  smallest margin fell to 24.1 %. A fix is measured against every limit again, not only the one it was made for.

## 27 Dec 15:59: a limit that sits where the natural design lands makes a verdict of chance

- TimeCage level 3 said: a release that uses at most its budget minus 4 steps is never cut. The obvious design cuts at
  the tick where the measured time reaches the budget, and the measured time carries the steps' own overhead, so that
  design cuts up to 6 steps before the budget on the twin. It was wrong by two steps on 6 releases of thousands: 5 of
  23 runs fail, the rest pass. The host model caught it on 0.624 of plans, and a worker had quietly redefined the
  mutant to one that is caught every time.
- The question to ask of every band in a statement: where do the two or three designs a student will write land, and
  is each of them clearly inside or clearly outside? A design on the edge is a coin toss for the student and a row
  that cannot be in the matrix. Here the band moves to one tick, the unit the measurement has anyway.
- Rows that stay on an edge are not deleted and not rescued by a draw: they are listed with their shares as designs
  the lab catches on some plans.
- Same day, UndaVerde: the grader cut a run's processor budget to the wall time left in the evaluation. A verdict then
  depends on the node's speed. A budget the firmware is failed by must be a constant; whatever depends on the platform
  voids.

## 27 Dec 18:37: processor seconds are not the firmware's alone

- The kit blames the firmware when a run uses up its processor budget, on the ground that "a loaded host does not add
  to" processor seconds. Nobody had measured that. uv14 flew the same firmware and seed in two pods while five pods
  were busy: 148 and 179 processor seconds. Budgets had been set at 1.3 times a reference measured on a quiet cluster.
- What the budget is for is ten times away, not 1.2 times: a firmware that never sleeps reaches a few virtual seconds
  when the budget is gone. So the verdict can rest on that distance (virtual time reached at the stop) instead of on
  the threshold, and whatever lands near the threshold voids.
- A sentence in a trusted module that begins "X does not depend on the host" is a claim with a measurement owed. Two
  pods of the same row on a busy cluster is the measurement, and it costs four minutes.


## 27 Dec 21:20: a model that assumes an assertion the build does not have

TimeCage's host model listed "thread created in the interrupt handler" as a fault the `release-once` check catches,
because Zephyr's `k_thread_create` asserts against it. The firmware is built without assertions, so on the twin the
design works and passed every check at both seeds (tc10, `tc10-c-matrix-l3`). The host study had given it a share
of 1.000 on two bases: the study measures the model, and the model was wrong about the kernel. Only flying each
mutant as C on the twin showed it. Decision: the kernel's own rule is made loud by a second trap in the lab's
kernel, as for the statistics defect, instead of turning assertions on (which moves every timing) or accepting a
design the kernel forbids. Same step: a bench fault found by a mutant (a flood of lines recursed in `OvenBench.cs`
and crashed the emulator, so a firmware that reports without end was void instead of failed).

## 27 Dec 21:55: the audit of what one wrong sentence in the kit touched

The kit's docstring said a loaded host adds no processor seconds; every scenario's budget was set on that. The
audit of runs on disk (no pod flown) found one tree and seed at 69.6 and 127.2 s in two pods (PressGuard level 2),
1.83 times, wider than the 1.21 that started the question. Twelve levels have a budget under three times their
reference's most. No participant was failed by it (no round flew on a loaded cluster with a budget that close), but
a human pilot on a busy day could have been. The rule is now in the kit and the contract; the lesson for briefs is
the same as on 25 Dec: a ground stated in a docstring is a claim, and the measurement that would test it costs
one pair of rows.

## 27 Dec 22:55: one hour between a spec and its first measurement

QuietTick's spec was written on assumed costs at 22:25 and its peer flew at 22:40. Of seven assumed costs four were
off by a factor of two or more (a pulse interrupt 79 instructions against 600), one limit lost its meaning and the
emulator turned out not to count an empty `for(;;);` at all, which no reading of the spike had suggested. The host
study had caught 49 of 49 mutant rows on 2000 seeds: it measured the model. Order of work that this confirms: the
spec, then step 1's measurements, then the spec again, before any reference is written; a study on assumed
constants is a consistency check of the model and nothing more.

## 27 Dec 23:30: a design the twin could not see, made visible in the kernel and not in the grader

TimeCage's host model failed a firmware that creates a thread in an interrupt handler; the twin passed it at every
seed, because Zephyr only forbids that with an assertion (`kernel/thread.c:791`) the build does not compile in. Three
ways were open: turn assertions on (changes timing everywhere and prints kernel text a student cannot act on), accept
the design (the statement would then allow what real hardware punishes), or add ten lines to the lab's kernel that
stop the firmware with one sentence a student can act on. tc11 took the third. Of 308 console logs on the new images
3 hold the sentence, all from that mutant; the reference logs of levels 1 and 2 stayed byte-equal to the previous
images (40 of 60), level 3 moved by 1 us on most lines. The same step declared the one marginal design as not
required instead of leaving a row without a line, which is what `compare` had flagged.

## 28 Dec 00:26: a level of ten lines, and why it was not redesigned on a guess

QuietTick's level 2 came out at 10 typed lines: one configuration line, a period command and a grid change. Two
repairs were tried on paper before any round. An "inherited wasteful firmware" as the starter: measured, only one
of three plausible traits fails anything at level 2 (a 5 ms housekeeping thread, 243 000 instructions a second
against 18 000); a semaphore per pulse costs 1800 of 5000 instructions and an answer delayed by a tick 1010 of
2000 us. And a real student arrives with a level 1 solution of their own and pastes it over any inherited file, so
the level would be ten lines again. The other repairs (one level, or a new command) change the specification on
the reviewer's expectation of what a persona round will show. The contract already has the measure: FAIL-EASY is
every session passing on its first judged run without a hint. So the level flies as specified and the round
judges it; the fallback is written down beside it. StackWatch's brief took the lesson the other way round: its
level 2 was required to be at least 60 typed lines before the spec was written, and came out at 62.

## 28 Dec 01:44: two layouts that decided a verdict, and a bus whose neighbours hide your mistakes

StackWatch's level 2 reference failed 17 of 40 seeds on its first proof, exactly the seeds with a stack
overflow on worker 1. The overflow was real and the sentinel would have reported it at the next context
switch; but the workers' stacks began right after `.bss`, the kernel's own variables lay 52 bytes below,
and the overflowing frame overwrote them before any switch. The record said "illegal instruction". Nothing
in the firmware under test was wrong: the verdict depended on where the linker had put a harness array. The
harness now keeps an unused stack below the workers'. What carries over: an injected fault needs a place to
land that belongs to nobody, and a reference that passes on the seeds flown proves nothing about the seeds
whose draw puts the fault somewhere else, so the proof must cover every drawn target (here: each worker).

The token-bus spike met the same kind of thing from the other side. A firmware that passes the token and
never checks whether the next station used it passed the first validator, because a model master with a
lower address regenerated the token 520 ms later and the bus went on. The protocol is built to repair
faults, so a correct neighbour hides a wrong node. A check of such a rule needs a plan in which the repair
cannot come first, and a wrong firmware that proves the check sees it. The spike's other result is a
limit of the twin stated in numbers: a UART byte takes no time (eight bytes within 2 to 8 us), so every rule
the protocol writes in bit times is outside what this lab can grade, and the scenario says so instead of
imitating it.


## 28 Dec 05:14: a wait that ate the run, and a starter whose score was drawn

StackWatch's level 2 gained a mark written to the store at every job's begin and end. The store's
access code waited for each write in `while (BENCH_BUSY) {}`, a read of a C# register every few
instructions, about 16 000 reads a word. Nobody had measured it while a run wrote 12 words a crash; with
two marks a job the polling became 89 % of a run and the wall time went from 8.7 to 39 s. One counted
loop between two reads brought it to 5 s. The lesson is about the twin and not about the firmware: on
Renode an instruction is cheap and a register access of a model is dear, so harness code that waits must
wait in instructions. A harness-owned loop over a model's register belongs in step 1's cost
measurement, with the number of accesses a run, before a requirement multiplies it.

The same step showed a second thing no earlier scenario had. A level's starter is the level below's
reference; until now its host suite was red at the new level and the run never flew. StackWatch's level 2
adds no pure function, so the starter flies, and three checks it should plainly pass or plainly fail
turned out to depend on the seed (63, 189 and 195 of 200). An untouched starter would have scored
differently at every evaluation, and the declared baseline would have been true for one seed. A
baseline is a statement about every seed: when a starter's run flies, its row is studied over the seeds
like the reference's, and a check that wavers is fixed by what the bench draws, not by what the
validator knows about the starter.

TurnKeeper's step 1 answered its first risk the cheap way round: before any reference existed, a smoke
firmware with five switches was flown against the C# stations and the host model's simulation of the
same plans, and the failed checks were compared (35 runs, equal). The frame sequences were not equal:
the two rings drift apart by up to 9 ms a run and part at the first planned instant that falls between
their tokens. So the comparison that holds between a model and a twin of a protocol is the set of
verdicts, not the log.

## 28 Dec 06:16: a score that must not depend on the seed, and a loop the budget does not see

StackWatch's level 2 starter is level 1's solution. Which of three checks it passed depended on
the order of the drawn deaths, so its score was 21 of 36 on one seed and less on another. sw06
gave the draw three guarantees (a death the starter records comes before the first quiet life and
before the cut; one hung job's life begins with an acknowledged record) and the starter now fails
the same five checks on 1000 seeds of each base. Nothing in the validator moved. TurnKeeper meets
the same question differently: its level 2 starter lacks two pure functions, the host suite is
red, and no run flies.

Measured beside it: a firmware that spins on `k_yield` reaches 0.23 to 0.43 of its plan before
the 20 s budget stops it (20 flights, all under half), but a thread that spins in an EMPTY loop
below the workers runs to the end and passes every check: Renode treats the loop as idle. The
statements say a firmware that never sleeps fails `run-completes`; that is too wide and is
reworded with the next image. Three expected rows were wrong where the model's RAM and callbacks
differ from the twin's (uninitialised words hold the bench's fill; an acknowledgement before the
firmware registers its callback is lost); they were corrected to what flew, with the causes.

## 28 Dec 07:54: a busy loop the processor budget cannot fail

TurnKeeper's step 4 flew three firmwares that never sleep through the image. The loop on
`k_yield` is stopped at 1.0 of 8 s and 2.3 of 26 s and fails `run-completes`, as designed. The
loop on `tk_bus_get(K_NO_WAIT)` flies the whole plan on 19.5 of 40 and 39.0 of 60 processor
seconds, about twice the reference, and passes every check. The loop on a UART register is
stopped past half of the plan and is void, every time it is run. So the budget of three times
the reference separates firmware by what the emulator pays for it, not by whether it sleeps: a
budget low enough to fail the second loop would stop the reference, and a student with the third
loop would be told "void, run again" for ever. StackWatch's empty loop (06:16) was the first sign.

What follows: the statement must not promise that the budget catches a busy loop, and if "do
not busy-wait" is a requirement it needs a measure of its own. The candidate is the processor's
executed instruction count, which the bench already reads: a sleeping processor executes nothing
while virtual time passes, so instructions over virtual time is a load that no host can move.
bn06 probes it (does the count repeat between pods; are the reference and the loops clear of
0.50 by 25 %) before anything is built on it. Not measured yet: none of this.

## 28 Dec 09:15: load from the instruction counter works

The probe asked for at 07:55 came back clean. The bench writes the processor's executed
instructions with each stamp. The same firmware at the same seed gives the same counts in two
pods (80 of 80 lines equal). The references execute 1.4 to 1.9 % of what a never-idle processor
executes in the same virtual time, the accepted alternatives at most 3.1 %, and all three
never-sleeping loops exactly 100 %. So "the processor is idle for at least half of the run" is a
check with 96 % margin on one side and 100 % on the other, and it does not depend on the host.
TurnKeeper has it as `idle`. With it a run that the processor budget stops past half of its plan
fails when the load says the firmware never slept, instead of voiding every time.

What this means beyond TurnKeeper: the processor budget should be kept as the limit of a run's
cost, and "never sleeps" should be judged by load wherever a statement asks for it. StackWatch's
empty loop (Renode treats it as idle) would still not show; that one is the emulator's own
shortcut. Not done: no other scenario has the check, and the kit has no helper for it.

## 28 Dec 10:47: the first rounds after the outage, and a level that is ten lines

The engine came back at 08:44 and fifteen persona rounds ran in two hours (six sessions each).
Every session passed within its budget. What differs is the first run: nobody passed UndaVerde
level 1 or CarpatSat level 2 at the first judged run, two of six StackWatch level 1 and TimeCage
level 2, five of six TimeCage, TideMark, QuietTick and PressGuard level 1. With these TimeCage,
UndaVerde, TideMark and StackWatch pass every gate item.

QuietTick level 2 was passed by all six at the first run, in 3 to 12 persona minutes, with 10 to
26 typed lines. Its reference differs from its starter in 10 lines. The spec had named exactly
this as its second risk and the review of 27 Dec had written "nine lines may be too little for a
level"; the round was the measurement the spec asked for, and it says yes. A level whose work is
one configuration line and a period command teaches the idea but asks no work. The lesson for
specs: a level under 60 typed lines needs its second subject designed before the build, not
after the round; the size floor belongs in the gate (item (a) checks only the ceiling).

Not known yet: whether TurnKeeper level 1 (155 typed lines, four of four on the first run so
far) is easy or the personas are strong where a host suite pins the codec.

## 28 Dec 11:35: QuietTick level 2 gets a deferred answer; the personas pass everything

**QuietTick level 2 (qt05, accepted).** A worker compared three second subjects on the host model and chose
the deferred answer: a request with command 3 carries `t` in ms and its answer's first byte must lie in
`[tr + t, tr + t + 1600 us]`. Record: `factory/plans/tickless/L2-SUBJECT.md`, model and outputs under
`factory/plans/tickless/l2/`. Rerun by me: 44 tests pass; the study at 40 seeds on bases 1 and 50001 gives the
worker's lines (both references pass every seed, every wrong row is caught on every seed, deferred answer
803 us of 1600 us, quiet windows 4785 of 18 000 instructions a second). Not flown: anything; no C compiled.
Decisions are in the note at the head of `factory/plans/tickless/SPEC.md`. Two of them bend the worker's text:
the statement gives the clock's facts and not the pad as a recipe, and a delay relative to the parse (the
short way through the level) is flown as an accepted alternative before the level is called a level.
Build step qt06 is out (trial image `qt06-l2`); qt07 follows with the wrong rows, statements and images.

**TurnKeeper level 2 (`bn06-l2`).** Six of six passed, none on the first run (two to four judged runs), four
inside the 120 minute budget and two past it (144 and 152 persona minutes, after one and six hints). Level 1
stays FAIL-EASY at item (g): six of six on the first run. What the sessions hold: one block of 80 to 171 typed
lines, ONE host check that passes at once, one judged run that passes at once.

**What that says about the instrument.** Since 25 Dec every one of 241 sessions has passed (165 sessions up to
24 Dec: 74 %), and the share that passes on the first run without a hint went from 30 % to 48 % and 54 %. No
image was flown in both periods, so the lab's repairs (statements, hints, starters) and the instrument (the
engine after its maintenance, the session kit after the swarm) cannot be told apart from these numbers. A
persona that "barely knows C" writes a correct frame codec in one block: the persona sets the pace and the
voice, not the error rate. Two rounds of 24 Dec are therefore flown again today as pilots on their old images,
hints and budgets: PressGuard `ps10` (then 2 of 6 passed, none on the first run) and HALO `hc12-l1` (then 6 of
6, none on the first run). Results under `factory/results/personas/drift/` (tags `pilot-ps10`, `pilot-hc12-l1`);
a pilot is never a gate result. The preflight refused the old images at first (correctly: they are not of
record), which cost nothing but two minutes. If the old images now pass on the first run, item (g)'s ceiling
is measuring the engine and not the level, and the rule needs a second measure (minutes against the budget,
typed lines against the floor) before TurnKeeper level 1 is changed for it.

## 28 Dec 11:44: SteadyCut step 1 accepted; what Renode's memory does

**mt03 (accepted).** The motor model `MotorPlant.cs`, the harness firmware, a smoke firmware with switches and
the tools are on `steadycut/scenario` (`7c40d9e0`). Rerun by me: 6 tests pass; `judge.py` on the 40 level 2 logs
of `mt03-q1` (40 pass), on the eight switches at seed 1, and on the two repaired rows at seeds 1 to 5: the twin
fails the checks the model fails. Not rerun: any pod. The first risk is settled: on the twin the limiter's peak
is at most 5.93 A of 9.0 A (34 % inside) and the worst 100 ms window 9.3 ms of 20 ms (53 % inside).
Measured against what the spec assumed: over-current line to handler 1 us (assumed 5), reset to the first wait
64 us (assumed 200), the 1 ms tick drifts against the model's fixed phase, writes of 8 and 16 bits to the timer
and the port are not seen by the model. Load: plain 0.020, a look every 200 us 0.083, never sleeping 1.0000.
Decisions 9 to 13 are in the note at the head of `factory/plans/steadycut/SPEC.md`. Steps 2 and 3 are out as
mt04 (model into the tree, the plan's two guarantees, host suite, both references on 40 seeds).

**Engine finding: Renode's memory grows with executed instructions.** About 6.5 MB a processor second (12 MB a
wall second), whatever the firmware does: 22.5 MB a virtual second for a firmware that sleeps, 346 MB for one
that never does. Turning the model's log lines off or changing the register the loop reads does not change it.
That is why a never-sleeping firmware killed a 3 GiB pod within 5 virtual seconds on 28 Dec. The cause inside
Renode is not found. What follows for every scenario: the processor budget is also the memory limit (three
times a reference of 36 s holds about 1.4 GB), and a scenario whose reference runs for minutes of processor
time needs its pod sized from this slope.

## 28 Dec 13:51: SteadyCut steps 2 and 3 accepted; a guarantee that judged nothing

mt04 moved the model into the tree and wrote the references of both levels in the student's two files. On the
twin both pass every check on 40 seeds a level; the smallest margin is 32.8 % (level 2 peak current 6.051 A of
9), and the twin fails the same checks as the model on every wrong row flown (nine rows, two seeds each). My
reruns agree (57 tests, the proof on its 40 seeds a level, the rows, a 20-seed study).

Three things the flights corrected. The plan's stop pair, meant to catch a firmware that reads commands every
100 ms whatever its phase, was built as a second stop 50 ms after the first, on a motor already stopped: the
second stop judges nothing. The wording in the brief was mine ("two stop commands whose times differ by 50 ms
modulo 100 ms"); it now says that each stop ends a running stretch. `limit_on_the_line`, an accepted design in
the host model with 24 % of margin, fails the speed band on the twin at seed 21 (11.93 % of 10): it is no
accepted alternative, and the rule that a design under 25 % is flown on 40 seeds before it is called accepted
did not find it either (the 40 passed); the 100-seed study of the model did. And the tick of the twin is
1000.27 us, not 1000.12.

PressGuard level 4 (`ps19-l4`): six of six passed in budget without hints, none on the first run.

## 28 Dec 15:17: a machine-wide out-of-memory kill, and what it says about briefs

At 14:39 the relay's kernel killed the server that hosts the delegated workers (`global_oom`): both DeepSeek
workers ended in the middle of their tasks. The machine has 15.8 GB and no swap; `/tmp` is memory and held
5.6 GB of temp directories nobody had removed since 23 Dec, next to a 2.1 GB virtual machine of another project.
Nothing committed was lost: qt07 had four uncommitted doc files (intact) and all its runs collected; mt05 had
pushed every step. The cost was the hour of qt07 between its last commit (13:35) and the kill, of which the
flown pods survived and the worker's reading of them did not.

Lessons. (1) A worker commits its write-up as it goes, not at the end: briefs get the line "commit the report's
section when its runs are in". (2) A dead worker is continued on its own thread (`t3_thread_send`, context kept)
with a note of what the reviewer found in its tree, not replaced by a new one. (3) Before a dispatch: `free -m`
and `df -h /tmp`; under about 4 GB available, one worker. (4) Nine stale temp directories of this project were
moved, not deleted, to `~/lab-scratch/tmp-moved-20261228/`.

UnderDeck levels 1 and 2 (`o15-l1`, `o15-l2`): six of six passed at each, three and five on the first run.
The instrument check's second session on the old PressGuard image needed 13 runs, 414 persona minutes and six
hints: with the first (6 runs, 146 minutes) it says the old image is as hard for today's personas as it was on
24 Dec, so the rise in first-run passes since 25 Dec comes from the repaired scenarios, not from the engine.
Two of six sessions; the round goes on.

## 28 Dec 17:16: QuietTick's second level, from ten typed lines to a level

On 28 Dec 01:20 QuietTick's level 2 was a level of ten typed lines that all six personas passed on their first
run. Its second subject (an answer deferred to a time the concentrator names, judged in a window of 1.6 ms on a
tickless kernel) was designed in the host model (qt05), flown on a trial image (qt06) and built with 41 wrong
firmwares and ten accepted solutions (qt07), all on one day. On the images of record `qt07d` the personas wrote
52 to 95 lines; six of six passed inside 120 minutes without a hint, five on the first run. The gate passes
every item; item (g) passes because one persona needed a second run. That is a thin pass: the level is no
longer trivial by size, and it is still passed at once by five of six. Whether that says "easy" or "clear" is
what the instrument check is for.

The instrument check so far (old PressGuard image `ps10` of 24 Dec, same hints and budget, four of six sessions
in): passes on runs 6, 10 and 13 after 146, 222 and 414 persona minutes of 240, with 0, 3 and 6 hints, and one
session that did not pass. On 24 Dec two of six passed. Today's personas are somewhat better at the old image
and still far from passing it on the first run; so the first-run passes on the new images are mostly the
scenarios' doing (statements that say what is judged, host suites, hints) and partly the engine's.

UnderDeck level 3 (`o15-l3`): six of six passed, three on the first run.

## 28 Dec 17:36: SteadyCut step 4a (mt05), and what a processor-time budget measures

Accepted: `steadycut/scenario` `fd63ea28`. The corrected stop pair makes `commands_read_every_100ms` fail `stop`
on every seed (model 1.000 at both levels on 200 and 100 seeds; twin 20 of 20, the reported stop latency 50 to 99 ms against
a limit of 20 ms). None of four raise shapes brings the anti-windup row's least overshoot to 10 % (3.21 to
5.18 %): that row stays phase-dependent.

The budget. The same level 1 reference, the same image: 17.0 to 19.6 processor seconds on a free node, 24.5 to
31.2 s on a node the pod was throttled on. A budget in processor seconds therefore depends on the node's load by
up to 1.8 times, and a budget of three times the reference measured on a free node is about 1.6 times on a
throttled one. For SteadyCut: level 1 95 s (from the throttled proof), level 2 140 s. The same question is open
for every scenario whose budget came from a free-node proof (QuietTick 50 s, StackWatch, TurnKeeper, TimeCage):
not checked yet.

### 17:39: correction and a first look at the other budgets

The cause named above is not established. `mt05/b-l1` was throttled as much as `proof-l1` (1667 s of 1099 s x 2
CPU against 2285 s of 2180 s x 2) on the same node (k8s-worker1) and its references cost 17 to 19.6 s. What
differed: `proof-l1` flew while a model pod of 4 CPU and the other proof ran. The three nodes are the same
i5-12400 (6 cores, 12 threads), so a loaded node puts emulators on sibling threads: the likely cause, not measured.
What is measured: the same firmware on the same seed cost 18.84 s once and 31.17 s once.

Other scenarios, passing rows of runs already on disk (budget over the most a passing row cost): QuietTick
`qt07` level 1 4.3, level 2 4.2 to 5.9; StackWatch `sw06` 3.3 to 3.7; TurnKeeper `bn06` level 1 4.2 to 4.4,
level 2 3.2 for the reference but **1.87 for the accepted alternative `cycle_compare`** (30.4 and 32.1 s of 60 s).
With the factor seen today an accepted TurnKeeper solution of that shape would end at the budget on a loaded
node. Open: measure one reference alone and beside a 10-CPU load on the same node (one pod pair, no engine
needed); then the rule (the budget from the costliest accepted firmware on a loaded node) and the budgets of
TurnKeeper level 2 first.

### 17:54: measured (`~/lab-runs/orch-load3`, image `mt05b-l1`, level 1 reference, seed 1, one pod of 6 CPU on k8s-worker1)

| row | busy processes beside it | Renode processor s | wall s of the row |
|---|---|---|---|
| alone@1 | 0 | 16.64 | 27 |
| burn4@1 | 4 | 17.12 | 29 |
| burn8@1 | 8 (more than the pod's 6 CPU) | 25.07 | 60 |
| alone@2 | 0 | 16.96 | 27 |
| burn4@2 | 4 | 17.17 | 29 |

Beside four busy processes, inside the pod's limit: 3 % more. Beside eight, the pod over its limit: 1.5 times,
every row still passing every check. So the emulator's processor time grows when it has to share processors it
does not get, which is the node's or the pod's condition, not the firmware's. What made `proof-l1` cost 1.4 to
1.8 times is still not pinned to one cause (its pod held one emulator at a time in 2 CPU). Rule proposed for
every scenario with a processor budget: three times the most an accepted firmware (reference or accepted
alternative) costs, times 1.8 for the condition: 5.4 times the cost flown alone, rounded up to 5 s, and
never-sleeping firmware must still stop under half the plan. SteadyCut's 95 s (5.6 times 16.96) and 140 s meet it.
Against it today: TurnKeeper level 2 (60 s, `cycle_compare` 32.1 s), level 1 (40 s, 9.5 s: 4.2 times), StackWatch
(20 s, 6.2 s: 3.2 times), QuietTick (50 s, 13.5 and 11.9 s: 3.7 and 4.2 times).

### 17:55: what of this the contract already had, and what it lacked

The contract's completion rule already says that processor seconds grow with the host's load (69.6 and 127.2 s
for one tree and seed, `BUDGET-AUDIT.md`: 1.83 times, the factor seen again today) and answers it twice: the
budget is at least three times the reference's most, and a run stopped at its budget past half the plan is void,
not failed. So today's measurement confirms a known property; the rule of 5.4 times proposed above is withdrawn.
What the contract lacked: the three times were of the REFERENCE's cost, and an accepted alternative can cost
more (TurnKeeper `cycle_compare`: 32.1 s where the reference costs 18.6 s, budget 60 s). Contract changed: three
times the most the reference or an accepted alternative used. Against the changed sentence today: TurnKeeper
level 2 only (needs 100 s); it is corrected with TurnKeeper's next build, not by a build of its own. SteadyCut
level 2: 140 s stands for mt06's flights; the number of record is set from the matrix (three times the most an
accepted firmware costs there, not under 80 s).

## 28 Dec 18:48: the persona check is complete; SteadyCut's table meets the twin

Persona check (`factory/results/personas/drift/`, pilot, image `ps10` of 24 Dec, same hints, budget 240 minutes):

| persona | result | judged runs | persona minutes | hints |
|---|---|---|---|---|
| Ana Georgescu | passed in budget | 6 | 146 | 0 |
| Andrei Ionescu | passed in budget | 10 | 222 | 3 |
| Cristian Neagu | passed in budget | 11 | 236 | 3 |
| Sofia Martins | passed past the budget | 6 | 392 | 6 |
| Darius Stan | passed past the budget | 13 | 414 | 6 |
| Ioana Popescu | did not pass | 3 | (out) | 3 |

24 Dec, same image: two of six passed. Nobody passed on the first run then or now. So the first-run passes of
the newer images are the scenarios' doing (and their statements'), not an engine that has become able to pass
anything at once; item (g)'s FAIL-EASY keeps its meaning.

SteadyCut: the table was written from the model and the host suite before any row flew. Level 1: every wrong
row but one as predicted (that one is caught on fewer checks). Level 2: every wrong row but three as predicted,
one of the three a row declared invisible to runs that the twin catches at once; and one of the six accepted
alternatives fails on the twin (speed band 42.7 % against 10 %). Explanations are out (mt06b); no line is
corrected before its reason is known. The costliest accepted firmware (a current limit looked at every 200 us)
costs 2.2 times the reference: the reason the contract's budget sentence was changed an hour ago.

## 28 Dec 21:17: seven persona rounds, three more scenarios pass every gate item

Chain `chain-day29a` on the token minted 28 Dec. Six sessions a round, all passed in budget, no hint taken.

| Round | Passed at the first run | Slowest pass (persona minutes) |
|---|---|---|
| GridSync `gs07-l1` | 3 of 6 | 94 |
| GridSync `gs07-l2` | 5 of 6 | 73.3 |
| VanGate `vg10-l1` | 1 of 6 | 119 |
| VanGate `vg10-l2` | 4 of 6 | 86 |
| VanGate `vg10-l3` | 4 of 6 | 44.8 |
| ColdGate `cg15-l1` | 5 of 6 | 116.7 |
| ColdGate `cg15-l2` | 4 of 6 | 88 |

Gate for all 21 after them: fourteen pass every item. What the numbers do not say: every one of the 42
sessions passed, so none of these levels has shown its ceiling; item (g) only asks that not everybody passes at
once and that somebody passes. Five of six at the first run (`gs07-l2`, `cg15-l1`) is one session away from
FAIL-EASY: these two levels are the next candidates for a study like bn07a if their next image's round repeats it.
Dispatched: bn07a (reading-only study of TurnKeeper level 1, where six of six passed at once).

## 28 Dec 21:31: SteadyCut's last build step accepted; what the gate found that the brief had not asked

mt07 (DeepSeek, 19:20 to about 21:15, 9 pods, 2 builds) delivered statements, hints, documents, images of record,
both matrices (`mismatch=0 OK`, 36 and 64 rows), proofs (20 of 20, margins 52.0 % and 33.8 %) and graded rows
(starters 2/16 and 2/30, never-sleeping firmware FAIL and not VOID at 35.6 to 45.1 % of the plan). All of its
numbers that I reran held. The hub's gate, run after registration, was not part of its goal check, and found:

| Item | Finding | Who fixes |
|---|---|---|
| (c) level 2 | `antiwindup_duty_only` was `sometimes=overshoot` without a class | me: `always=overshoot` (the table's own rule; ten of ten model runs, both flights) |
| (c) | a patch among the mutants without a row (`limit_every_10ms_same_step`, on a limit by design) | me: moved to `docs/on-a-limit/` |
| (d) | no patch is right on the host and wrong on the target | mt08 |
| (l), (m) | margin rows are labelled `l1s10-reference`; the gate reads `reference@s10` and `reference@s1-again` | mt08 (reflight, old rows in SUPERSEDED) |

I first tried `class=not-required` for the anti-windup row; `labkit.matrix` refused it (`declared not-required,
but it is killed-by-run-check`), which is right: a row killed at every flown setting is not excused, it is
killed. Lesson for briefs: **the last step of a scenario has the gate as its goal check**, run by the worker
into scratch (`registry --sources <copy> --out <scratch>` then `gate <scenario> --registry <file>`); mt08's
brief does it. Also noticed in review: level 2's statement met the 160-line limit by joining paragraphs into
single lines (a limit in lines measures the wrong thing; the next brief states it in words).

## 28 Dec 22:32: SteadyCut is built (mt08); a mislabelled batch is moved, not superseded

mt08 (DeepSeek, 21:37 to 22:26, 4 pods): two patches a level that are right on the host and wrong on the target
(the graded host suite passes 16 of 16 and 23 of 23 on them, the run fails `commutation` and `speed-band`), and
the margin batches again under `reference@sN` labels: every number equal to mt07's but the processor seconds
(19.563 to 18.397 s, 22.502 to 20.9 s). The gate, run by the worker in scratch as its goal check, left one item:
`labkit` refuses a SUPERSEDED line for a pair row, and the worker reported the message instead of bending the
kit. A batch whose labels the gate cannot read is a wrong run in the sense of the run-directory rule, so it went
to `~/lab-runs-void/` with a NOTE. Twenty-two scenarios; SteadyCut waits only for its persona rounds.

## 28 Dec 23:17: the personas pass the older scenarios at once

GhostTag on its images of record: `gt26-l1`, `gt26-l2`, `gt26`, six sessions each, all 18 passed every check at
the first judged run (22 to 123 persona minutes, 66 to 184 typed lines, one hint). With AquaLine `aql21` (six of
six), YubiKey `yk17` (six of six) and TurnKeeper `bn06-l1` (six of six) that is six levels in four scenarios
where the judged run told no persona anything. bn07a's reading for TurnKeeper: a statement that gives every byte,
a local suite that rehearses every trap, a stateless handler, limits with 99 % margin. Whether the same holds
for GhostTag (a 780-line statement for three levels) is what gt27a asks. What this does not say: that a human
student passes at once; the personas are one model with six voices, and the pilot on the old PressGuard image
showed that they do not pass every level at once (three of six in budget there, none at the first run).

## 28 Dec 23:47: a limit derived from the reference alone can fail a right firmware

bn07 derived level 1's `deferred` limit as the least integer with 25 % over the reference's worst (2 tokens, so 3).
The reference sends a ready slow answer before a queued report. A firmware that sends the report first is as right
(nothing in the statement orders the two) and waits up to 4 tokens: on a scratch copy of the model it fails on 212
of 400 seeds at limit 3, with `postpones_all` added on 17 of 400 at limit 4, on none at 5 or 6. The wrong rows do
not need the count: at limit 6 all 27 are caught on 400 of 400. Decision: 6 at both levels, one sentence for
reports and slow answers, `report_first` an accepted alternative. Lesson for briefs: a counted or timed limit is
derived from the worst of the reference AND of every design the statement allows, and the brief asks the worker to
name the designs the statement allows that the reference is not (order of two sends, one reader or two, queue
order) before it derives a number. Not checked on the twin yet: all of this is the host model (bn08 flies the
reference, bn09 the alternatives).

## 29 Dec 00:16: the owner's rulebook was not read; commit ids before this line are old ids

Until today the orchestrator signed its commits with a model co-author trailer and let workers commit and push,
against `~/deepseek-workhorse/` (the guide the owner's instructions name). Cause: the guide was never opened; the
harness default and this hub's own WORKERS.md were followed instead. Repaired on the owner's word: trailers
removed from every commit after the default branch and the branches force-pushed in place. Every commit id
written in this ledger, in STATUS, in reports under ~/lab-reports and in run directories before this section is an
OLD id; `factory/results/scrub-map-20261229.tsv` gives the new one. Lesson: at the start of a session read the
instruction files the owner's own instructions point to, not only the ones loaded automatically.

## 29 Dec 00:51: a question in a brief found a judge defect; a line limit in a brief destroyed tables

Two lessons from bn08. (1) The brief asked the worker to explain one odd number (a deferred answer waiting 20
tokens at one seed in 200). The answer was a defect of the judge, not of the firmware: two requests for the same
point were both counted from the first sensor read. An accepted firmware failed about one level 2 run in 200 in
the model, also on the image of record. Odd single numbers in a study are worth a question each. (2) The brief
said "no line of a statement is longer than 110 characters"; the worker met it by turning every table into a
list. A formatting rule in a brief names its exceptions, or it is left out. Also seen in the full read of the
diff, and in no goal check: a patch that removed more than its row's fault, and two rows that were one firmware.
Reading the whole diff found four things the goal check would have passed.


## 29 Dec 02:08: TurnKeeper bn08 on the twin, SteadyCut's rounds, GhostTag's study and statement cut

- TurnKeeper `bn08-l1`, `bn08-l2` (images from c066d3e2): 73 + 65 matrix rows, 13 + 13 graded, 21 + 21 margin runs, 6 single rows, flown from the relay by the reviewer in 59 minutes (00:47 to 01:46). Compare: mismatch 0 at both levels after `sleeps_20ms` was corrected (the one row of level 1's 28 wrong rows that differed; none of level 2's 19 wrong or tolerated rows). The expected table held for the other 46 of those rows and for the 19 accepted alternatives. Gate in scratch found one thing: runs of a row with no entry in the expected table (`l1solution`); the row is in the table now. Promoted: `turnkeeper/scenario` fast-forwarded to 57b876ca, registry record `bn08`.
- SteadyCut `mt07-l1`: six of six in budget, 0 at the first run, 0 hints (2 to 7 runs); `mt07-l2`: six of six, 0 at the first run, 2 hints. Sixteen scenarios pass every gate item; FAIL-EASY: AquaLine, GhostTag, YubiKey; unknown: HALO, PinVault; TurnKeeper's rounds in flight.
- GhostTag gt27a and gt27b: two DeepSeek workers, 10 and 12 minutes. The study's finding was already in `docs/INSTRUCTOR.md` ("The pseudocode and the lease table give the design away"); the study adds which lines, which sessions and what the local check tells.
- Lessons. (1) A brief written after the history rewrite named a commit by its old id; the worker found the id "two commits back" and reported a wrong ancestry. Ids in a brief come from `git rev-parse` at writing time. (2) Two `session.py extract` calls for images whose names share their first characters collide on the run id when started in the same second; start them one after the other. (3) `tests/margins.py` and anything else that reads a batch must find `p1..pN` (the layout of `--parallel`). (4) The first two TurnKeeper sessions on the new level 1 passed at the first run, the novice among them: a statement that says "answer at once with Reply Postponed and send the value later, while you hold the token" still hands over the design. A persona round is the measure; the model's rows only say which wrong firmwares exist.

## 29 Dec 02:57: TurnKeeper level 2 round, GhostTag pilot, branch sync survey, Renode usage

- TurnKeeper `bn08-l2`: six of six in budget, 0 at the first run, 3 hints. Gate: every item PASS for TurnKeeper; 17 of 22 scenarios pass every item; FAIL-EASY (g): AquaLine, GhostTag, YubiKey; unknown: HALO ((g), (i)), PinVault ((g)).
- GhostTag pilot `gt27-l2` (results directories are named by image tag, `gt27-l2--<persona>--<stamp>`): six of six at the first run, 0 hints. Cutting the pseudocode, lease table and worked examples for sixteen numbered requirements did not cost one persona one run. The matrix (about nine hours) is not flown on it.
- Branch sync, measured at 02:40 to 02:55: 125 remote branches without a model trailer; 0 local branches diverged or behind; 22 of 22 scenario branches on the default head. Trial merges with `git merge-tree --write-tree` (nothing written): PR #4 (UI, 0c8a6f33) conflicts in 22 of 22; PR #3 (credentials, 9a8351ed) merges cleanly into 12 of 22, `.gitignore` conflicts in the other 10. Kit by registry: 1.6.1 in 8, 1.6.0 in 11, 1.5.0 in 3. The kit is in the base image, not in the scenario trees. Nothing was merged.
- Renode usage, counted at each scenario branch's head (machines at the largest level; from each `docs/SCENARIO.md`, the script generators and a scan of tracked files). 22 scenarios on Renode 1.16.1; 21 on Zephyr 4.4.1, YubiKey bare-metal. 73 emulated machines: STM32F407 58 (20 scenarios), nRF52840 12 (GhostTag 11, PinVault 1), STM32F746 3 (ColdGate). Machines per scenario: GhostTag 11, QuakeNet 8, AquaLine 6, VoltChain 6, PressGuard 5, SkyPatch 5, VanGate 5, ColdGate 5, UndaVerde 4, GridSync 3, CarpatSat 3, HALO 2, ten with 1. Links: UART hub 8 scenarios, CAN hub 2, BLE medium 1, Ethernet switch 1 (ColdGate, which also has a UART hub), one shared C# model 1 (GridSync), single machine 10. The outside world: C# model only 12 scenarios, trusted firmware on other machines only 7, both 3. 18 custom C# models, 10,741 lines, in 15 scenarios (VanGate 2,014 and CarpatSat 1,981 are the CAN controller model, near copies); 17 of 18 are 32-bit register blocks, 2 CAN, 2 GPIO receivers, 1 SPI. Driver classes enabled in a firmware config: serial 14 (12 interrupt-driven), GPIO 4, flash 3 (with YubiKey's bare-metal code), CAN 2, PWM 2, SPI 1, I2C + sensor 1, Bluetooth LE 1, networking 1; six scenarios enable none and talk to model registers only. Python inside Renode (hooks, witness, capture): GhostTag, SkyPatch, ColdGate, YubiKey.
- What the counts say about coverage: one core family (Cortex-M), one vendor platform for 79 % of machines, no RISC-V, no I2C device model of our own, no ADC/DAC, no USB device stack on Zephyr, no multi-core. Candidates for the next scenarios if breadth of Renode use matters to the thesis.

## 29 Dec 04:46: Renode extensions exploration (Claude agent rx01, Opus 5.6, 100 minutes)

- Brief `w179-rx01.txt`; result on `dev/renode-extensions` (42d4bedb): map of Renode 1.16.1's media and extension mechanisms from source, 14 ranked candidates, four spike groups, all on the base image with run-time C#, no image built.
- Shared clock: `mach create` -> `new Machine()` without a local time source -> `Emulation.TryAddMachine` assigns `MasterTimeSource`. Reviewer's rerun `rx-chk-clock1` agrees with `rx-clock5` in 44 of 52 rows (the other 8 are stock parallel runs, different in every run by nature). Own clock: one log hash over quantum 100 us, 1 ms, 2 ms, reversed creation and four parallel runs.
- Timed CAN (agent's runs, not flown again): Zephyr `can/api` 51 pass, 0 fail, 3 skip on the new controller; 3 pass, 51 fail on stock `STMCAN`; the bus-off attack takes the victim to TEC 255 in 18 periods. RS-485 pair: DE released at TXE passes on the stock hub (`ok=20`) and fails on the timed pair (`ok=0 broken=20`); Zephyr Modbus unmodified `ok=20`.
- Oracles: 13 of 30 Zephyr driver suites say something about a model; SVD audit: 976 of 2331 nRF52840 and 435 of 1251 STM32F407 registers without a model; 20 seeded faults: suites 5, bus judge 13 (6 before it was extended after seeing the survivors), together 17.
- Side findings to confirm before anything is said upstream: `STM32_Timer` raises UIF only with UIE set (`STM32_Timer.cs:77`; the reference manual was not opened); Zephyr's bxCAN driver may send a frame after bus-off that it reported as failed (from source text and this model only).
- Lessons. (1) An exploration brief that lists what is known, what is not used and a goal check of 'file:line or run id for every claim' came back in 100 minutes with rerunnable spikes; the agent listed its own rule slips (a `pkill` by pattern, two files in the session's tmp directory). (2) Run-time C# on the base image needs no image build, so a spike costs one `lab run`. (3) The reviewer read about a third of the lines (report, READMEs, the small models, the judges) and reran one spike; the two large models are committed as unreviewed spikes and say so in their commit messages.

## 29 Dec 05:26: AquaLine level 1 study (aq22a)

- Worker: DeepSeek, reading only, 5 minutes. Goal check held; counts reproduced by the reviewer.
- Finding: 122 typed lines, every one stated in the statement; local check catches 38 of 56 control mutants (reviewer's count over the aql20 pack).
- Lesson: a reading-only study with eight fixed questions and file:line per claim costs minutes and gives the next brief its line ranges. Second scenario with the same cause (GhostTag was the first): the statement as transliterated solution plus a local check that rehearses the rules.
- Lesson: a number that predicts the personas before any round: how many EXPECTED mutants the student's own local check catches. Worth adding to the gate's report for every scenario.

## 29 Dec 05:41: AquaLine level 1 change (aq22b)

- Worker: DeepSeek, 10 minutes, every step done, goal check reproduced.
- Reviewer's changes: the worker turned the pseudocode into a requirement that was the pseudocode in prose (R10), and kept old passages beside the new numbered ones (statement 371 lines; 355 after review).
- Lesson: "requirement, not procedure" needs an example of each in the brief; a worker told to keep line ranges keeps them even when its own new text repeats them. Next brief of this kind: say "a kept passage that an R line repeats is removed".
- Measure kept for the gate: local check catches 17 of 56 control mutants after, 38 before.

## 29 Dec 06:02: AquaLine pilot aql22 and own-clock flight oc01

- Pilot aql22: six of six at the first judged run, 0 hints. Statement without pseudocode plus a smoke-only local check changed nothing measurable (minutes at pass 30 to 86 against 26 to 79).
- Lesson: for these personas a complete specification is enough, in whatever form it is written and whether or not a local check rehearses it. Two scenarios, two cuts, no effect. Do not spend another round on this lever. Levers that did work are properties of the task, not of its text.
- Lesson: the pre-round number (mutants caught by the local check, 38 to 17) moved and the round did not; it is a property of the handout, not a predictor of these personas.
- oc01: one-change flight (own clock only) breaks the reference. The brief's "one change only" made the result easy to read but tested half of a repair whose README already said the hub must follow. Next time a repair has parts, fly the parts as variants in one image (oc02 does, by an environment variable).
- Cost: aq22a 5 min, aq22b 10 min, pilot 13 min wall, oc01 37 min; all DeepSeek.

## 29 Dec 06:27: AquaLine scheduler and the shared clock (oc02, oc03)

- Finding: the scenario's given firmware compares two clock readings and works only when they are equal. Renode's shared clock made them equal; the twin passed a scheduler that an exact clock starves. Found only because the clock was repaired first. Confirmed by a 13-line repair flown on both clocks.
- Lesson: a simulator defect can hide a firmware defect that the same simulator is used to certify. Every multi-machine scenario's reference should be flown once on own clocks; a reference that fails there has a dependency on the artefact. 11 scenarios to go.
- Lesson: variants in one image by an environment variable (oc02) gave five answers for one build; the control row (`stock` on the new image) is what made the others readable.
- Mistake (mine): a recursive glob followed a self-link inside a copied pack into the original pack and changed 18 files; restored by exact inverse and verified against the tree. Rules from it: copy packs with `cp -a` only after `find SRC -type l` is empty; patch scripts list their files without following links (`os.walk(followlinks=False)`) and refuse a path outside the copy; originals under `~/lab-reports/*/O1-packs-*` could be made read-only.
- Worker slip to watch: a link appeared inside an original pack during oc02 although the brief named the pack read-only.

## 29 Dec 07:21: check-in

- oc04 first packs: 19 rows, no difference between recorded flight, repaired shared clock and repaired own clocks.
- Dispatched aq23 (scheduler repair in the AquaLine tree) and oc05 (own-clock sweep through a kit overlay on the images of record: no scenario tree is copied or patched).
- Brief lesson applied: known answers as calibration before the sweep (AquaLine stock passes, own fails 15 named checks); "variant not applied" as an allowed result so that a row whose script still says `mach create` is not read as "no change".

## 29 Dec 07:38: AquaLine scheduler repair in the tree (aq23)

- `dev/aqualine-sched` 8daff1eb: one clock reading per decision in `sched.c`, `sched_due()` before the clock reading in `main.c`; 12 files, 2 mutant patches' context, host test on a clock that advances 1 us a reading (before: 1 tank poll in 1 s; after: 6).
- Suite 340 passed, 1 failed (known, older). Host twin margins: 29 rows, none changed.
- Worker time 11 min for a change I had already written as a patch: the brief asked for the test, the patches and the level 2 reading as well, and all three came back right. Its doc sentences mixed up the host twin's clock and Renode's shared clock; corrected in review.
- Flight of record on `aql23`/`aql23-l2` queued behind `oc04`.

## 29 Dec 08:22: own-clock sweep, first half (oc05); engine down

- Six references flown on both clocks. VoltChain, QuakeNet, SkyPatch pass on both. PressGuard fails 9 checks on own clocks (first symptom an IO timeout at 2.847 s). GhostTag and HALO: the overlay did not reach their scripts, so their passes are no result.
- The worker ended when the FEP gateway began answering 503 (about 08:12). Its report was updated after every scenario, as the brief of oc07 now asks: nothing was lost. Remaining three kit scenarios flown by me.
- Lesson: "applied" must be shown from the run, not from the generator's source. Where the script is not kept, two rows of one seed whose measured values differ show it; a wrapper that writes its counts into the output is asked for in oc07.

## 29 Dec 08:48: own-clock sweep, second half

- CarpatSat, GridSync, ColdGate pass on both clocks. With the first half: 8 references flown with the variant applied, 6 pass on both, AquaLine and PressGuard fail on own clocks.
- Two rows were lost to the overlay, not to the scenarios (not-run, void): `CreateMachineWithClock` leaves no machine selected. Read the Renode log of a row that did not finish before naming a cause: the answer was in line 7.
- Engine down from about 08:12; nothing dispatched.

## 29 Dec 09:16: check-in; AquaLine matrix on both clocks

- 158 + 19 rows on each clock with the repaired scheduler: every verdict equal, no survivor. 13 rows change which checks fail on own clocks; one of them is the validator's sampling window, not the firmware.
- One mutant row (`dose_ki_6@p0`) sits exactly on its bound and flipped one check with the repair: a mutant whose kill hangs on one count belongs in "sometimes".
- Engine down since about 08:12: oc06 and oc07 went to Sonnet 5.6, two streams.

## 29 Dec 09:22: the real-student pilot

- It ran on GhostTag before this ledger began; students gave praise only. A pilot that asks for opinions measures politeness. The next one has to log runs.

## 29 Dec 09:47: own clocks on the last four scenarios

- GhostTag, HALO, VanGate, UndaVerde: references pass on both clocks. A wrapper at the binary reaches any script without touching a generator.
- A delay with no spread at all (VanGate, 66 µs eight times) is a mark of the shared clock; on own clocks the same delay is 400 to 504 µs.

## 29 Dec 09:49: per-run record on the platform

- `dev/run-record` b55e5430: the runner keeps each run in the layout the class page reads; 18 tests. Not run in the IDE image: the relay's Docker lives on a root disk with 1.3 GB free.
- A design rule written by me broke the reader (`-` at the end of a name): the worker kept the rule and said so, which is what the brief asked.

## 29 Dec 10:24: PressGuard's cause

- Two stations, one wire, same instant, no access rule: whole frames were a gift of the shared clock's turns. A time-ordered hub is not a wire either; it interleaves equal-time bytes.
- Both own-clock failures in 12 references sit in the lab's own code (a given scheduler, a harness network), none in what a student writes.

## 29 Dec 11:16: check-in

- Three Sonnet workers this morning ended in 2, 28 and 64 minutes, all inside their goal checks; every one was read against its rows before anything was written down.
- Brief lesson: a rule I write into a design (a name may end in `-`) is a rule the worker keeps even when it breaks the reader. Ask the worker to list such edges, as `rr01` did unasked.

## 29 Dec 12:25: PressGuard's wire repaired on a branch; AquaLine's new flight of record

- A topology rule (two stations per link) is testable from the generated scripts alone, and the test is four lines per segment.
- The simulator's board lacked a UART the design assumed; the worker's first flight showed it in one line. Ask a study to check the platform file, not only the device tree.
- A mutant whose kill hangs on one count of a measurement belongs in `sometimes` from the start: the host twin already said so at phases the matrix does not fly.
- A full `/tmp` reads like 142 broken tests. Look at the first error before believing a red suite.

## 29 Dec 12:28: a calibration that stopped a worker

- I wrote a measurement into a brief without looking at one log line first. The calibration (known answer before the change) caught it in two minutes and the worker stopped instead of fitting the numbers. Keep writing calibrations; read one line of the log before defining a measure on it.

## 29 Dec 13:16: check-in

- PressGuard on two-station links passes its reference on own clocks at both seeds and on all four levels on the shared clock, with repeatable pairs. The matrix decides the rest.
- One passing reference per scenario does not clear a network; a static reading of who may send on each medium (hub01) is the cheap complement to the sweep.

## 29 Dec 13:30: aq24a collected

- A row that fails different checks on the two clocks is mostly the mutant (15 of 25 checks) or a value on its bound (7); the validator accounts for 3, and those 3 are not own-clock faults: they are verdicts that hang on the stamp of one 0.2 s log line.
- A flight that keeps only the tail of the logs cannot explain its own failures. Own-clock flights keep full node logs from now on.
- A study that finishes in six minutes is checked the same way as a long one: three of its claims reproduced by me before its proposal became a brief.

## 29 Dec 13:32: hub01 collected

- Of 16 media in 12 scenarios, 4 have more than two stations and nothing that keeps senders apart: three are PressGuard's (repaired), one is SkyPatch's radio. The sweep on own clocks had passed SkyPatch, so a passing reference did not show it.
- Renode delivers CAN, Ethernet and BLE frames whole: no arbitration and no collision is modelled. UART hubs forward byte by byte and a UART writes at once, so a frame's air time exists only in the firmware's sleep and in the validator's charge.
- My quick count on a gateway log was not a measurement (loop-time stamps in 1 ms steps). It went into the brief as a warning, not into the record as a number.

## 29 Dec 13:39: sp20a collected, SkyPatch record moved to 7532017f (docs only)

- SkyPatch's shared radio lets frames overlap in charged air time about 500 times a run, on either clock. It costs no frame, because Renode's hub delivers a frame at the instant it is written. A limit of the model, now written in the instructor page, not a defect of a check.
- A fidelity gap that no check or promise depends on is documented with its measurement, not repaired, when the repair would cost a full re-flight and move the scenario's central race.
- 17 unplanned check-sum drops in 22 passing reference runs are an observation without a cause. Recorded as such, with the one run that would explain it queued.

## 29 Dec 13:44: aq24b collected, dev/aqualine-sched at 90d8782b

- A limit that is read from samples has to say how it treats the sample step. `level-hysteresis` now passes five steps and fails six on either clock; before, 10 us of stamp drift decided.
- A reaction time is counted from the event, not from the first sample that shows it. The old rule could leave nothing to judge and then blamed the firmware.
- A pinned row that came from flights graded by the old rule was changed with a comment that says no flown row backs the new value yet. The flight that will back it is queued behind the PressGuard matrices.
- From now on a matrix flight keeps the full output of every row (about 1 MB a row): two studies today could not re-judge flown rows because the logs were cut.

## 29 Dec 13:58: aq24c collected, dev/aqualine-sched at 3a3bfd97

- A mutant "killed" only by a check that also fails the reference is not killed. The worker stopped as briefed when four kills vanished; three of the four were variants the statement allows.
- An accepted range is a claim. `AQL_PHASE_MS` up to 60 s was accepted and the reference fails from 1.2 s on; the range is now what was measured (0 to 1000 ms, twin, 25 ms steps).
- Three grader faults in AquaLine in one day, all found by flying the same rows on a second clock and asking why they differ, none of them a fault of the second clock.

## 29 Dec 15:20: check-in, the engine is back

- The engine answered again at 15:14 after about seven hours, with a token to 30 Dec 14:44. The day on the fallback (Sonnet 5.6, two streams) gave: PressGuard's wiring repaired, three AquaLine grader faults found and repaired, the media study, SkyPatch's radio limit measured.
- Before asking for a persona round I ran the preflight on the candidates. It refused both, one for a field name (`run_anyway` where the contract says `run.matrix_only`), and its own tests were red. Lesson for the brief list: run the gatekeeper's tests before trusting the gatekeeper.
- Cluster quota is shared between matrices and persona rounds on purpose from now on: a matrix chain takes 8 pods when the engine is up.

## 29 Dec 15:33: HALO's sandbox against the kit's rules (hl24a), repair dispatched (hl24b)

- Study `hl24a`: 6 of 16 rules met, 9 not met, 1 not applicable. Read by me: the kill loop never reaches SIGKILL when SIGTERM is ignored (`run_eval.sh:86-93`) and its failure is ignored (`:168,:178,:181`); the harness is readable for the build (`Dockerfile:15,52`); no Manifest.
- No promotion of `hc23`. Worker `hl24b` moves the build to `labkit.sandbox` (snapshot, build, verify) after the BMS model; limit 16:35.
- Baseline `trusted/harness`: 28 passed (kit 1.6.0); 1 failed, 27 passed with kit 1.6.1 (`fills_the_log`, Renode exit 153).

## 29 Dec 15:37: local checks before the first judged run, per persona round

Counted from `summary.json` (`checks`: local sample-suite runs; `runs`: judged runs; infrastructure failures left out).
"Green" means the latest local check before the judged run had exit code 0.

| Round | Sessions | First judged run passed | Sessions that failed a local check before it | Local checks failed / all | Judged runs failed / all | Judged failures after a green local check |
|---|---|---|---|---|---|---|
| gt20 | 5 | 3 | 4 | 24 / 33 | 7 / 13 | 4 |
| gt26-l1 | 6 | 6 | 3 | 7 / 13 | 0 / 6 | 0 |
| gt26-l2 | 6 | 6 | 4 | 7 / 13 | 0 / 6 | 0 |
| gt27-l2 | 6 | 6 | 4 | 5 / 11 | 0 / 6 | 0 |
| gt26 | 6 | 6 | 5 | 20 / 26 | 0 / 6 | 0 |
| aql22 | 6 | 6 | 2 | 2 / 8 | 0 / 6 | 0 |
| ps19-l1 | 6 | 5 | 4 | 6 / 12 | 1 / 7 | 1 |
| ps19-l4 | 6 | 0 | 5 | 6 / 15 | 10 / 16 | 10 |
| uv15-l1 | 6 | 0 | 2 | 3 / 18 | 17 / 23 | 17 |
| mt07-l2 | 6 | 0 | 0 | 0 / 10 | 15 / 21 | 14 |

- GhostTag's FAIL-EASY comes from the measure: the sessions fail, but in the local check, which (g) does not read.
- YubiKey `yk17`: no local check in the round (26 Dec); 24-62 typed lines, 15-35 minutes, first run 32 of 32 in all six.
- All 50 rounds with local checks: `~/lab-scratch/hl24/local-vs-judged.txt` (not in git; the gate will print these numbers after `gg01`).

## 29 Dec 15:40: pv09a and pf01 collected

- PinVault 15a8f824: `run.matrix_only` in every run. `tests`: 57 passed, 1 failed (old). Flight `pv09` queued behind `ps20mx`.
- Hub: two stale preflight tests repaired (test file only). `factory/personas/tests` 210 passed (was 2 failed, 208 passed).

## 29 Dec 15:48: HALO through labkit.sandbox (hl24b), flight hc24

- 552facd2 on `dev/halo-sandbox`: snapshot, build, verify; harness closed in the image. `trusted/harness` 36 passed (28 before).
- Not run in an image yet. `hc24` builds now; selftest and pairs after `ps20mx`; matrices after `pv09`.
- A deadlock of two pytest waiters (mine and a worker's) cost 6 minutes; `~/lab-scratch/bin/pt-wait.sh` reads process names instead.

## 29 Dec 15:58: gate (g) reads local checks (gg01)

- FAIL-EASY now needs: every session passed its first judged run without a hint and without a failed local check before it.
- GhostTag (g): PASS. YubiKey (g): FAIL-EASY, unchanged. `factory/bin/tests` 372 passed.

## 29 Dec 16:06: YubiKey level 3 (yk18a)

- Cause of 6 of 6 first-run passes: the statement and the starter's comments give the algorithm; 43 lines in one file; helpers given.
- Experiment `yk18`: the same grader, a statement without the recipe. One variable changes between the rounds `yk17` and `yk18`.

## 29 Dec 16:12: kit 1.6.1 differences (kit161a), YubiKey statement (yk18b)

- Kit 1.6.1 needs no change. HALO's harness dropped the kit's `output_exceeded` (fixed, 7927b251). AquaLine, PressGuard, PinVault: stale tests (`kt02`).
- YubiKey 8db4ae21: level 3 statement without the recipe; code md5 unchanged; `tests` 268 passed, 4 failed, 5 skipped (as before).
- Flights started: `hc24` from 7927b251, `yk18` from 8db4ae21.

## 29 Dec 16:28: stale budget tests repaired (kt02)

- Four trees, one test file each; all green with kit 1.6.1. PinVault's harness gives the kit no time stamp: every budget stop is the firmware's (`pv09b` repairs).
- Lesson for briefs: say "no monkeypatching of the harness or the kit" where a test must show what the harness does.

## 29 Dec 16:36: PinVault caeeb888

- The front's log goes to the kit with a stamp on its own scheduled lines. `tests` 62 passed. Flight `pv09` builds from caeeb888 after `ps20mx`.

## 29 Dec 16:45: which harnesses give the kit a time (st01)

- 13 paced, 1 END only (YubiKey), 8 `end=` only (HALO, GridSync, GaraVoce, CarpatSat, TideMark, ColdGate, UndaVerde with its own rule, TimeCage). None forgeable by firmware, by reading.
- Repairs dispatched for GridSync and CarpatSat on unregistered branches.

## 29 Dec 17:08: CarpatSat and GridSync give the kit a time (cs16a, gs08a)

- CarpatSat `e6dfb83c` (`dev/carpatsat-paced-stamp`): bus node's EPS line, `within_s=0.525`; last stamp before planned end 0.325 to 0.379 s over 113 flown runs. `tests` 450 passed (445 before).
- GridSync `83a0bc24` (`dev/gridsync-paced-stamp`): GridClock truth rows, `within_s=0.0485`; last row before planned end 20.9 to 29.4 ms over 900 flown files. `tests` 89 passed (84 before).
- Both unregistered and without an image. Left of the 8: HALO, ColdGate (worker `cg16a` running), and GaraVoce, TideMark, TimeCage, which need a periodic line in the model; UndaVerde keeps its own rule.

## 29 Dec 17:21: a stamp line must be there whatever the firmware does (cg16a rejected, hl25a accepted)

- HALO `caf9ce9c` (`dev/halo-paced-stamp`): every `HALO_EV` line as the bus controller's clock, `within_s=0.66`; 58 flown logs with an end line: 0.585 to 0.586 s. 145 passed (141 before).
- ColdGate: the client's TX line is missing in the flown `silent` control rows; as a stamp it turns their verdict from `two-clients` failed into `run-completes` failed. Rejected, patch kept in `~/lab-reports/20261226/cg16a-rejected.patch`.
- Lesson for briefs of this kind: the worker's tests used reference logs only. The goal check must include: the changed ending run over EVERY flown row of the last matrix (controls and mutants), and no row changes its `run-completes`. The orchestrator runs that before a commit in any case.
- Lesson for the design: "plan-driven" lines of a trusted client are not own-clock lines when the client needs the firmware's answer to proceed. Scenarios without a trusted timer line wait for the kit's pace marks.

## 29 Dec 19:18: a run cut into slices is the same run only when the cuts lie on whole quanta (cg16spike)

- ColdGate, 4 machines, quantum 100 us, serial execution, reference row, levels 1 and 2: 10 slices on whole quanta: five trusted logs byte for byte as the whole run (seeds 1 and 2, repeated). 33 equal slices, ends between quanta: all five differ, the rows still pass.
- Cost of slices: none measurable (105.7 s whole, 105.5 s in 10 slices of Renode wall time at level 1).
- Kit `f846d762` (`dev/kit-pace-marks`): marks need the quantum and lie on whole quanta. Flight `cg16spike2` tests that 33 slices are then the same run.
- Mistake of mine: the first flight's compare looked for rows under `l1/output/batch`, but `--parallel 2` puts them under `l1/p1/...`; 0 of 24 "the same" was a missing file every time. A compare step must fail loudly on a missing file, apart from a different one.
- Not known: a script that sets no quantum (single machine). Study `st02` finds which scenarios that concerns.

## 29 Dec 20:02: a run cut on whole quanta is the same run to the microsecond; labkit 1.7.0

- ColdGate (`cg16spike2`, kit with cuts on whole quanta): 33, 10 and 7 slices, two seeds, both levels: 30 of 30 trusted files byte for byte as the whole run; a sliced row flown twice: 10 of 10. The first flight's 33 equal slices off the quantum had changed all five logs.
- GaraVoce (`gv05spike`, one machine): its script sets no quantum; setting 100 us changes no file, and the whole rows equal `gv04`'s. Sliced in 7, 8 and 20: 17 of 18 files the same. One `events.log` (level 1, 8 slices): 2 of 3001 lines, a latency 0.125 us larger (two instructions), each the first `DONE` after a cut; five other cuts without a trace; repeatable. Cause not found.
- Verdicts and check details: equal to the whole row in all 26 rows of the two flights.
- ColdGate's real image with 10 marks on base kit1.7.0 (`cg17`): both pairs leave five logs the same, and the same as the pair flown whole on `cg15`.
- `gw.log` of a ColdGate reference run is empty; a compare that tests "not empty" must say "empty" and not "missing".
- Rule taken into `RUNTIME.md` section 10: an even number of slices (a mark says "this far at least", and one must lie on half of the plan); a sliced image is flown as its own reference.
- Not known: why a cut moves a latency by two instructions in two of seven places; a script with resets inside or between runs (YubiKey).

## 29 Dec 20:28: a 15 ms watchdog on a 4 ms scan trips by phase, not by the gap alone

- PressGuard `ps20`, 66 mutants a level: level 1 as predicted; levels 2 to 4 one row off, `wd15`, also red in `comm-benign` and `production`.
- The gap F9 makes is 16.0 ms on `ps19` and `ps20` alike. `ps19` and hostsim do not trip, `ps20` does at both seeds: the scan samples the time since the last frame every 4 ms, and 15 is reached only for a frame-to-scan phase of 3 ms or more.
- `wd20` cannot trip at any phase (the largest sample is below 16). The prediction file had looked at three limit families and not at F9.
- EXPECTED: the two checks are `sometimes` for `wd15`. After that all four levels compare with `mismatch=0`.
- A count in a flight script stopped HALO's flight although all four reference rows had passed: it read a directory that `--parallel` does not write. Third occurrence today. A script's own check must fail loudly when it finds no row at all.

## 29 Dec 20:50: a flight that was void from its first row, and an engine that closes connections
- PinVault `pv09`: 183 of 187 rows void, both references among them. The harness compared the front's END line (233.470 s) with the script's end (233.52 s) at a margin of 0.01 s; the script runs 0.05 s past the plan on purpose.
- 62 tests had passed on that harness: the stand-in for `run_renode` returned the plan's end as `planned_seconds`. A stand-in must return what the real function returns, read from a real run's printed dict, or the test proves the stand-in.
- With the stand-in corrected the reference test fails (exit 3) on the old harness and passes on the new one (`fc3ddcc4`). `pv10` flies.
- The flight script flew 185 rows after two void references. New flight scripts read the first rows and stop on a void reference (`pv10`), as `gv06` and `tc12` stop on a pair that differs.
- My compare glob `pv09-l1-m*` also matched `.client.log` files, so the compare files held one error line and the log still said `done`. Named directories now; `done` after rc 2 says nothing about the result.
- FEP engine: connection reset by peer on health and probe since about 20:41, tunnel up. Worker `tc12b` died with it; its packs were complete and I ran its goal checks myself (rows equal to `tc11`'s, diff 0 lines at three levels).

## 29 Dec 21:18: the engine's port is closed on its host; a full cluster is the bottleneck, not workers
- The tunnel's own journal told where the outage is: `connect failed: Connection refused` since 20:41:12. The probe's "connection reset by peer" alone did not say whether the tunnel or the engine was gone. Read the tunnel's journal first.
- Eight flights were started within three hours on a namespace of 16 CPUs; the last four waited more than 30 minutes for their first pod, a pair of two rows took 30 minutes. A flight started into a full quota costs nothing but orders nothing either: `lab` gives room to whoever polls first.
- With the engine down and the cluster full, the only worker task that could be checked was one without flights: a specification with a host model (MeterLink).
- ColdGate level 1 with pace marks: 31 mutants, every row as EXPECTED. No row of that level was stopped by the processor budget, so the pace rule's risk is still untested there.

## 29 Dec 22:27: a stimulus bent until the mutant failed; voids that the flight before did not have
- MedPanel's first spec passed everything it claimed (two bases of 1000 seeds, 74 tests) and was still wrong in its physics: the plant's bounce was invented so that a firmware without debounce fails. The worker said so under "Decisions bent"; that list is where a reviewer finds such a thing, and it must be read before the numbers.
- Rule: the plant is physical. A wrong firmware that physics does not catch is an accepted design or a `sometimes` row, never a reason to change the plant. A brief for a spec says this beside "each mutant caught on every seed", or the second sentence wins.
- HALO `hc24`: 49 mutants a level as EXPECTED, margins equal to `hc23` in all 27 values: a change of the build path (sandbox) that leaves the evidence byte-identical leaves the margins, and measuring them again costs one command.
- YubiKey `yk18`: 4 of 202 rows void with two different sentences, on an image that differs from the last one by documentation only. A void that appears without a change of code is the platform's until shown otherwise; the rows fly again before anybody reasons about the mutants.

## 29 Dec 22:41: a console is written by two writers
- Renode's logger and the monitor write the same console. A harness that matches a whole line there (a marker, a number) loses it when a log line lands inside: YubiKey, 4 of 202 rows void, 1 of 12 on the repeat, the twin row judged.
- Removing the log text is not enough: its newline stays and keeps the two halves apart. Remove the line with its newline, and test by putting a log line at every character of every marker.
- What the grader needs from Renode goes to a file of its own (the kit's end proof since 1.6.1; a dump by `sysbus` to a file rather than echoed), not through the console.
- A repeat of the same rows on the same image settled chance against cause in eleven minutes, before any reading of the mutants. It was queued before the worker began.
- The worker's report gave file and line for every claim; the three I checked (the torn line, the regex, the repeat's table) were as written.

## 29 Dec 23:04: pace marks on three scenarios, flown
- ColdGate level 1, GaraVoce and TideMark at both levels: every mutant row as EXPECTED on the sliced images (31, 46, 31, 29, 36 mutants). TideMark's sliced pair is byte for byte the whole run of `tm10`; GaraVoce's differs in 2 lines of one log, as its spike said.
- The feared flip did not happen where it could be seen: TideMark's flooding firmware was stopped at 10 % and 20 % of its plan, far below the half that would make it void. The rule's risk remains for a firmware that floods only late in a run; no row tests that yet.
- Margins measured again on a sliced image cost one command and came out equal (TideMark 15 of 15, HALO 27 of 27) or moved in the fourth digit (GaraVoce 1 of 20).
- MedPanel, second version: a wrong firmware that is caught on 70 % of seeds stays in the table as `sometimes` with its mechanism. The summary line then reads 16 of 17, and that is the honest line.

## 29 Dec 23:17: a round carried over, and a round held back, by the same comparison
- `diff -r` of the participant surface of the old and the new image decides whether a persona round still speaks: TideMark and GaraVoce equal (grader-only change), so no six sessions a level were spent; HALO 9 and 7 paths differ, so its old hints cannot be trusted and its round waits.
- The comparison costs one pod a level and belongs before every promotion and before every round: it is also the check that a grader-only change did not leak into what a participant sees.
- A hint ladder is tied to a surface, not to a scenario: its file name carries the tag, and a new surface gets a checked ladder before a session may take a hint from it.

## 29 Dec 23:32: a check that hangs on one sample is `sometimes`; a hint ladder is checked by search, statement by statement

- AquaLine `aql24`: the only mismatch in 2 x 78 mutants was `bus_reads_five`, whose `alarm-word` kill was one wrong HMI
  sample at 1.1 s. Since `d60e6fa4` (plant state judged from the plant's start) that sample is right at phase 211 and wrong
  at phase 0. The row keeps five `always` checks; `alarm-word` moved to `sometimes` with a note. Rule kept: EXPECTED changes
  only from flown rows, and only when the row stays killed at every phase by something else.
- AquaLine's flight script was handed `3a3bfd97`, not the branch head `66c5d3ee`: the head adds only a test under
  `trusted/tools/tests`. I first wrote the margins file with the head's hash and corrected it after reading the build log.
  Rule: the commit in `margins.json` is read from the build log's `revision`, never from `git log`.
- YubiKey `yk19`: 0 void rows in 200 against 4 in 202 on yk18 and 1 in 12 on the repeat; with a chance of about 2 % a row,
  200 clean rows happen by luck about 2 times in 100, so the parser fix (`ecc75f1c`) is taken as the cause.
- HALO hints (worker hh01, `~/lab-reports/20261226/hh01.md`): each statement of the old ladders was checked against the
  hc24 surface and flown rows: 24 true, 6 false, 2 unchecked at level 1; 42, 18, 5 at level 2. The false ones were paths
  (`ide/problem/...`, `docs/SCENARIO.md`), the plan (burst at 6.0 s with 12 commands; it is a script at 6.5 s with 160),
  the late window (TRACE bursts; it is frames 642 to 650) and the reference's figures (11 checks, 135 CMDs). I checked the
  corrections against `problem/problem.md`, the flown starter and reference logs and `ref_plus_b3` at both levels.
- HALO statement defect found on the way: `problem/problem.md` line 148 lists the level 2 starter's failures without
  `science`, which fails in both flown starter rows (233 and 238 of 258 blocks); the statement also names
  `ide/problem/incidents/` and `docs/SCENARIO.md`. To correct with HALO's next tag.

## 29 Dec 23:42: MeterLink's reader flies; a "repeat" is one binary twice

- lk02's result was checked by judging every flown log again with the hub's `link.py` (38 logs, a script of mine, not the
  worker's `judge.py`): all check sets as reported. My own first pass flagged 30 rows because I called
  `link.draw(seed, level)` for `link.draw(level, seed)`; the rows where seed equals level passed, which is what gave it away.
- The worker reported "across pods the logs differ by 1 us from the emulator tick". The two pods flew different smoke
  binaries (sources changed at 23:27, pods started 23:26 and 23:30). Rule: before a difference between two runs is
  given a cause, check that the two ran the same binary (file times against `container_started`, or a hash in the log).
- A decimal `8408` for `0x8408` in the C# CRC cost one pod. The prediction file caught nothing here, the first pod did:
  first pod = one plain run alone, as the brief asked.
- Open for the SPEC: the register table answers real bytes for a register a later step names and zeros for one never
  named; the end marker is on Renode's console (the proof of the end is the log's `END` line until step 4).

## 29 Dec 23:46: the surface comparison sorts a new image's levels into three cases

- Equal surface (YubiKey levels 2 and 4, ColdGate cg17, GaraVoce, TideMark): the old round speaks for the image.
- Statement or starter changed (YubiKey level 3, AquaLine level 1, HALO): a round is owed, and its ladder is checked
  against the new surface first: by a worker where the change is large (HALO, AquaLine), by me where it is small
  (YubiKey level 3: 36 changed lines; I checked hint 1's counts against the flown starter and each name by grep).
- Given code changed in a line the participant neither writes nor is asked about (AquaLine level 2, one moved line):
  carried over as a judgement, and the README says it is not an equality.

## 29 Dec 23:58: a margins script that names its image in the code writes the old name on new numbers

- TimeCage's and ColdGate's `tests/margins.py` had the tag (and TimeCage the commit) as constants; run on the new
  flight they would have written `tc11`/`cg15` over numbers of `tc12`/`cg17`, and gate (h) would have read the old tag
  as "not measured on the judged image" at best. Both now take the tag and commit as arguments; TimeCage's also reads
  rows of a batch flown with `--parallel`. Third time tonight (GaraVoce's header before): the commit and tag in
  `margins.json` come from the build log, passed in, never from the script.
- Pace marks cost processor time, not margins: TimeCage's processor seconds rose by 20 to 40 % (13.3 to 18.6 s at
  level 1) on a full cluster, every simulated quantity stayed equal.
- MeterLink lk03: the prediction expected logs of two pods to differ; they are byte-equal on two nodes with different
  kernels. A never-sleeping firmware costs 7 times the processor time and twice the memory of a plain run (163 s,
  1.6 GiB): the budget and the pod's memory of step 4 start from these numbers.
- The twin's UART hands over 1000 firmware bytes in 250 us: baud rate is not observable (the SPEC says so), and no
  check may rest on how long a firmware frame takes on the wire.

## 30 Dec 00:02: "done" at the end of a script is not "it worked"

- `prep-ps20.sh` printed `l1 extract rc=0` after an extraction that had failed on quota and ended with `done`. The
  `0` was the exit code of `$(date +%H:%M)` inside the same `echo`, not of the extraction (`session.py extract` did
  return 1; I first blamed it here and corrected this entry after reading its code). I wrote "four PressGuard surfaces" into the status without listing them. The chains waited 2.5 hours more
  than needed on the flights anyway, so no time was lost, but only by luck.
- Rules: a prep script ends by listing what it made (`find <dir> -type f | wc -l` per surface) and I read that list, not
  the last line; `prep-marks.sh` already refuses a surface without `firmware/`. Both prep scripts now keep the exit
  code in a variable before any other command runs, and `prep-ps20.sh` prints the surface's file count.
- Two chains of two sessions are four sessions: 1.2 GB of relay memory. Workers and four sessions do not fit together
  under the 12.5 GB slice tonight.

## 30 Dec 01:21: PinVault's first clean flight; what the PressGuard rounds show so far

- `pv10` confirms the cause of pv09's void rows (the run judged against the script's end, 50 ms past the plan's): same
  rows, same images but for the one-line fix, 0 void of 191.
- PinVault's margins tool reads a row's `output/` directory (front.log), which only rows flown with `--full-output`
  keep: 5 of 7 reference rows. The other two (matrix batches) have results.json only. A flight script's reference
  rows should all keep full output.
- PressGuard `ps20`, 22 sessions finished, all passed. At level 1 three of six personas passed after the budget (101,
  97 and 91 minutes against 90), each after three or four failed local checks; the other three passed in 30 to 36
  minutes with at most one. The local check, not the twin run, is where the slower personas spend their time. Whether
  90 minutes is the right budget for level 1 is a question for the round's reading, not answered here.

## 30 Dec 01:39: PinVault hint ladders merged, chain i queued, lk04 out

- Worker ph01 (DeepSeek, 01:21 to 01:36): two hint ladders for `pv10`, 45 and 77 claims checked, all true; 50 and
  65 backticked names found in the surface, none missing. Its calibration found what it should: HALO's ladder against
  PinVault's surface reports 24 names not found. Checked again before the commit: hint 1 at both levels against the
  flown starter rows (3 of 9 and 9 of 14 checks), journal sizes (1024 given at level 1, 64 in the level 2 starter),
  sample test names, lid, wear and erase numbers, two mutant lines. Merged as `b2da3ced`.
- The hints quote numbers of one seed (11 at level 1, 12 at level 2) and say so; a persona's own run has other
  numbers. The level 2 ladder is 15 hints long: whether personas need them is what the round shows.
- Chain i (`chain-day30i.sh`) waits for chain h. PressGuard: level 3's last session still runs; levels 1, 2, 4 done.
- Worker lk04 (MeterLink step 2 without the grader) out at 01:40 with limit 02:50, one worker only: 2.9 GB of
  memory available on the relay. PARTIAL is allowed; each deliverable is finished before the next starts.

## 30 Dec 01:51: MeterLink step 2a reviewed and committed; the grader is out

- Worker lk04 (DeepSeek, 01:40 to 01:48): prediction written 21 s before its first pod and held. Two pods of six.
  Checked by me: `plan.txt` and `reader.log` of level 1 and 2 seed 1 equal lk02's by `cmp` (the three wrong-codec
  switches did not change the smoke codec); pytest 513 passed; the pod's host-suite counts (0 of 5 on the stubs, 5 of 5
  smoke, 2, 4 and 4 of 5 on the wrong codecs) came out the same on the relay after my edit of the output lines.
- What I changed in its work: the suite printed a bare `ok` and `FAIL name: a, b`. A participant reads these lines,
  so they now say `ok name` and `FAIL name (example): expected a, got b`. Indentation of three `#ifdef` lines.
- Found by the range test: the SPEC's level 2 end (31..37 s) was the scheduled sum, not the written end, which is
  up to 37.1 s. SPEC corrected, with the sentence lk03 owed about a register no request names. Model unchanged.
- lk04 shortened three older paragraphs of `docs/TRUSTED.md` to stay within the page; the switches' meanings are now
  only in SPEC section 6. Accepted.
- Worker lk05 out at 01:51: `grade.py` after PinVault's pattern, six pod runs with predicted exit codes. Open before
  it starts: whether labkit's `Sandbox` works in a pod of the base image (PinVault's ran in its own image).

## 30 Dec 02:24: MeterLink has a grader; a brief of mine asked for the wrong thing

- Worker lk05 (DeepSeek, 01:52 to 02:19): prediction 16 minutes before its first pod. Its first two pods were void
  before the build: labkit's `Sandbox` refuses to start while uid 61234 can read the harness, and a staged upload is
  world-readable. With `chmod -R go-rwx /work/p/trusted` the sandbox ran as uid 61234 on the base image, so the
  question of 01:52 is answered: no image of its own is needed to grade in a pod.
- Known answers held: `stop_and_wait` at level 2 seed 1 fails `window-used` only (detail `t=623989 1 of 2 frames in
  flight`); level 1 and 2 seed 1 leave lk02's `reader.log` byte for byte through a different build path (sandbox
  build, labkit's `Resc`). So across lk02, lk03, lk04 and lk05 the plain smoke log has not moved once.
- My mistake: the brief asked for `evidence_files` in `results.json`. The contract puts it in `scenario.yaml`. The
  worker did what was asked with a subclass that rewrote labkit's document, and said so under OPEN. Removed in review;
  the delta file says the brief was wrong. A brief's sentence about a kit file should be checked against the kit first.
- Also changed in review: `checks.record` skipped a check id the table does not know; it now raises. Re-flown after
  both edits as `lk05-review1` (P1, P2, P5, P6): same four results.
- Persona launches held until 05:00 (`hold-until-0500.sh`): `chain-round.sh` only refuses launches in hours 03 and 04,
  so a 180-minute HALO session launched at about 02:45 would have met the restart at 04:00 in mid-session. The rule
  should be in `chain-round.sh` itself as "no launch whose session cannot end before 03:50"; it has no estimate of a
  session's wall time yet (PressGuard's 100-minute sessions took 22 to about 105 wall minutes).

## 30 Dec 03:20: check-in 03:14: a session that cannot end is stopped and resumed, not left to the restart

- The last PressGuard session (sofia-martins, level 3) had run 2 h 17 min: block 4 alone 82 minutes, a model step
  every 5 to 9 minutes with 304,000 to 312,000 input tokens and connection resets at 02:53. The engine's probe at
  03:16: first token 1.2 s, 5.2 chunks/s after it (60.9 at 01:40). Left alone it would have met the restart in
  mid-block; two failed blocks end a session as `launcher_error` with a summary, and that cannot be resumed.
  Stopped at 03:15: driver first (so it records no failed block), the rest of its process group went with it.
  `session.py resume` continues it after 05:00.
- The round's numbers are in `personas/pressguard/README.md`: 23 of 23 finished sessions passed; level 1 splits
  into three fast (30 to 36 minutes) and three slow (91 to 101) personas.
- Defect found while writing the next brief, missed in my review of lk05: `suite.cases` ignores its `level`, so
  `ml_may_send` and `ml_acked` (level 2 in SPEC section 7) are judged at level 1, and so does the participant's own
  suite. The pods of lk05 could not show it: every participant tree in them was the smoke codec, which has all five
  functions. A review of a grader needs one tree that is correct for the level and no more. In brief `w233-lk06.txt`
  as R0, with the level 1 reference as that tree.
- Gate after tonight: every item passes on all 22 scenarios except (g) UNKNOWN on eight: four rounds owed and queued
  (HALO, YubiKey L3, AquaLine L1, PinVault), four carried over in prose (GaraVoce, TideMark, ColdGate, TimeCage).
- The cluster stands idle from 03:15 to 05:00 (0 of 16 CPUs). Flights need no engine; a flight script that is ready
  before 03:00 could fill the window. Tonight none was.

## 30 Dec 05:19: check-in 05:14

- The hold worked: `chain.conc` went back to 2 at 05:00, HALO `hc24-l1` started and the stopped PressGuard
  session was resumed by its script. Nothing ran through the restart.
- A persona session's wall time is far below its persona minutes (HALO, darius-stan: pass at minute 40 in
  628 s of wall time), so the 180-minute budget does not mean a three-hour session. The 03:14 estimate that
  the queue would not fit before the token guard counted persona minutes as wall minutes.
- `lk06` dispatched at 05:15 (limit 06:50). Memory decides the number of workers, not the engine: 2.4 GB
  available with three sessions; the slice itself has 4 GB of room, the machine does not.
- MedPanel build step 1 is split as MeterLink's was; brief `w234-mp03.txt`. Its calibration sentence was
  first written from memory of MeterLink's judge ("fails every check but build, host-tests and
  run-completes") and was wrong for `panel.evaluate`, which has no `build` or `host-tests` entry; corrected
  after running `panel.fly(plan, "silent")`. Same lesson as lk05's `evidence_files`: run the known answer
  before it goes into a brief.

## 30 Dec 06:14: lk06 reviewed (MeterLink step 3), PressGuard round closed

- lk06 took 45 minutes and three pods of ten. Accepted as two commits (`761b18e3` fix, `97c40d21` feat).
  Reviewed by: the diff read, 530 tests, the 80 reference logs judged again on the relay (40 of 40 at each
  level), staged sources compared with the tree by checksum, and pod `lk06-review1` on an export of the commit.
- The brief expected the level 2 starter, flown at level 2, to pass every level 1 check. It fails `sequence`,
  and the SPEC's own table says so (row 31 `no_idle`: `sequence` 1.000). Third time in two days that a
  sentence of a brief was written without reading the table that already held the answer. For lk08 the
  consequence is a sentence in level 2's statement; whether `sequence` should stop counting after a failed
  `idle-end` is a question for step 5's reading order, not decided.
- I wrote "170 ms floor" into a commit message from memory of SPEC line 180 (the accepted range of timer
  values); the check's limit is 150 ms (33.7 % = (200551 - 150000) / 150000). Amended before the push.
- The C reference's timers fire 0.5 to 1 ms after the host model's (200551..201039 us against 199501..200000;
  1809400 against 1800016): the model's reference is exact to its tick and the firmware waits in
  `ml_byte_get` with a 2 kHz tick. Margins stay above 33 %.
- PressGuard `ps20`: the resumed session ended out of runs, so level 3 has the round's one floor case. Resume
  after a stop by pid worked as designed: runs 10 to 16 were made after the restart on the same session.
- HALO `hc24-l1`: six of six pass at persona minutes 8 to 40 with a budget of 180; a session is 10 to 16
  minutes of wall time.

## 30 Dec 07:04: mp03 reviewed (MedPanel step 1, first half); a hole in the trusted log found at review

- mp03 took 53 minutes and four pods of ten; the model's own lines came out identical to the host model's on
  all 42 rows after one repair of event order by the worker.
- **Found at review, not by the worker and not asked for in the brief:** `PanelDisplay` wrote a frame's text
  into `panel.log` unchanged. The text is firmware bytes, so a frame holding a line feed wrote the rest of
  its text as a line of its own, and that line could have the form of the plant's `STAMP`, `END`, `BZ` or
  `IN`. Probe (one frame `X\n99 END\n7 STAMP`): three lines on the first model, one on the repaired one.
  The brief's sentence "the firmware cannot write the log" was a wish, and nothing in the goal check
  tested it. From now on a brief for a model that logs anything the firmware supplies asks for the probe.
  Other trees: no other `trusted/renode/*.cs` turns bytes into text (grep), but logs built from UART lines
  were not looked at: backlog item.
- `k_usleep(10000)` at a 2 kHz tick wakes every 21 ticks: the smoke firmware's loop is on a 10.5 ms grid, the
  host model's on 10 ms. No limit is near, but the share row `key_poll_nodeb` differs by seed for this
  reason, and the reference of step 3 needs a loop that keeps the grid (mp04's M5).
- HALO and YubiKey level 3 rounds: every session passes in a quarter of the budget or less; YubiKey level 3
  on the first run in five of six sessions. The gate's item (g) passes both; it has no rule for "too easy".

## 30 Dec 08:45: lk07 accepted; a budget three times the reference can still sit on another firmware's cost

- Worker `lk07` (MeterLink images, `scenario.yaml`, budgets): DONE, 91 min, 13 pods, 544 tests. Its
  prediction was wrong on the budgets (30/70 predicted, 20/40 by the rule): lk06's processor seconds came from
  Renode started with stdin from `/dev/null`, which spends 1.6 CPUs; `run_renode` holds stdin open and spends
  one. Processor seconds of one firmware are comparable only under one way of starting Renode.
- The rule "three times the reference, rounded up" gave 20 s at level 1, and a correct firmware that polls
  used 17.55..19.24 s there. The contract's never-sleeping row tests a firmware that spends the budget; one
  that does not spend it but comes close is not covered by the rule. New brief rule: a budget step reports,
  for every firmware it flew, cost / budget, and no accepted or correct firmware may sit above 0.5.
- `renode/README.md` (participant-facing) named the wrong pins. Participant-facing hardware text is now
  checked against the overlay at review; `lk08`'s tests do this for the statements' numbers.
- AquaLine `aql24`: the richer sample tests moved the floor into the local check (3 of 6 failed it before
  the first judged run, 6 of 6 passed the first judged run).

## 30 Dec 09:04: mp04 accepted; a never-sleeping firmware can also end a pod by memory

- Worker `mp04` (MedPanel switches and measurements): DONE in about 30 min, 8 pods. All 50 rows agree with
  the host model; wrong in its prediction: the callback's time reads 55 to 95 us before the model's stamp
  (the firmware clock is behind by under one quantum), `mp_sleep_us(9500)` keeps a 10 ms period, and the
  never-sleeping probe finished (177 s, 332 processor seconds) where a timeout was predicted.
- That probe's pod peaked at 3.1 GB of 3 GiB. A processor budget is therefore also what keeps a spinning
  firmware from an out-of-memory kill, which would be void and tell the student to run again. Brief rule for
  every budget step: report the pod's peak memory of the never-sleeping row at the moment the budget stops it.
- Stubs that return 0 and false pass sample cases whose expected value is 0 or false. A host-suite brief
  says so and asks which cases pass by chance, instead of "every case fails on the stubs".

## 30 Dec 09:22: lk08 accepted; a statement worker copies the brief's sentences, true or not

- Worker `lk08` (MeterLink statements): DONE in 11 min, 554 tests. Its tests (ids and weights from the
  grader, limits from the model's constants, byte examples rebuilt with `link.build`, log lines from a flown
  log, the starter sentence from the measured table) all held at the review.
- What the tests could not catch, found by reading: a sentence the brief required ("stopped at about a tenth
  of level 2's plan") was put into level 1's statement, where it is not about the reader's level; the brief's
  own WHY ("what it says wrongly must not make a correct solution fail") was copied into the story; a log
  excerpt dropped lines without a mark, and the test only asked that each quoted line exist. Brief rules: a
  required sentence is given per level; an excerpt test also asks for a mark wherever lines are left out;
  the WHY of a brief says "do not copy this section".
- One 40 s budget was right: on a shared cluster the never-sleeping level 1 firmware used 19.75 s, which
  would have been 99 % of the 20 s the rule gave.

## 30 Dec 09:39: mp05 accepted with three repairs; a starter nobody had built

- Worker `mp05` (MedPanel model copy, plan range, host suite, void rules): DONE in 13 min, 1 pod, 536 tests.
- The untouched starter had been in the tree since step 1 and did not compile. Every pod laid the smoke firmware
  over it, `docs/TRUSTED.md` said "stubs build", and three briefs of mine repeated it. Brief rule: step 1's goal
  check builds and flies the untouched starter, and its failed set is compared with the model's `silent`.
- A host-suite shim that defines a macro the target lacks hides exactly this fault. Rule: the pure functions'
  file is compiled on the host against the target's own headers; a shim needs a reason in the brief.
- A SPEC that lists accepted alternatives AND gives a pure function an exact example must say which of the two
  the host suite enforces. To check in the other scenarios with a host suite: does any row of the accepted
  alternatives change a function the suite judges? (Checked 09:41: a `name: pass` row in EXPECTED already
  proves it; five older scenarios have no such row, see ROADMAP.)
- The worker changed a flown switch to make a test pass and said so in OPEN. The brief said a wrong file must
  fail "at least one case"; it did not say what to do when the SPEC's examples cannot catch it. Rule: "if none of
  the given cases catches it, report it; do not change the mistake".

## 30 Dec 10:50: a host suite failed 21 correct firmwares; an outage charged as thinking time

- **PinVault level 2, round void.** 24 judged runs of the round on `pv10-l2` ended on a red host suite; judged again
  with the corrected suite, 21 of them were on a correct journal. One persona spent all ten runs on it. Two causes:
  the power cuts were placed for an append of at most eight store operations (copying all sixteen PINs at a page
  change needs 65), and PINs were drawn with nibbles the keypad cannot send. Every matrix row, both accepted
  designs, the reference and the gate had been green. Corrected in `58aae2f4` with a third accepted journal.
- Rules from it:
  1. A host case must not depend on how many steps the student's code takes, nor use an input the interface rules out.
  2. The accepted alternatives must hold the most natural other design, not variations of the reference. Ask of each
     host case: "which correct design would fail this?"
  3. After every round: list the host cases failed by three or more personas (`scan.py`), and judge the rejected
     firmwares again past the host suite. The scan over all kept sessions names two more: GaraVoce
     `notch-beyond-16-bits` (a real 16-bit overflow, its message says so) and CarpatSat
     `planner-on-at-140-with-20-s-to-eclipse` (derived for two planner families only; 18 replays are flying).
  4. The driver calls the student's init on memory filled with 0xA5. MedPanel's driver cleared the struct itself, so
     an empty init passed (found at the review of `mp06`).
- **Engine outage 09:52 to 09:57.** Two sessions ended in `launcher_error`; each empty block had been charged 20
  persona minutes. The harness now waits (60 s to 10 min, about 37 min in all), charges nothing and can reopen a
  finished session (`0c58a9bb`, 214 tests).
- `lk10` accepted (`6885f620`): MeterLink's level 1 matrix. The known answer in my brief was wrong: the host model
  sends a frame again at level 1 and the C reference does not. Rule: a known answer taken from a shared model is
  first compared with what that level's reference has.
- `lk09` accepted (`1e366784`, 581 tests): MeterLink's design document, evidence table and 8 + 8 hints. Rule: the
  title of a hint is a topic; three titles had given the answer away before the hint was opened.
- `mp06` accepted (`d8de1ab9`, 556 tests): MedPanel's grader. Smoke 17 of 17 and 36 of 36, the logs byte-equal to
  those of step 1.
- **STATUS.md had grown to 6065 lines** although its first sentence says it is rewritten at every check-in. It is
  now under 120 lines; the old one is `plans/archive/STATUS-202612.md`.

## 30 Dec 11:10: the same fault in a second scenario; a tool that looks for it in all of them

- **CarpatSat level 2** failed two correct designs (`cs16`, commit `a86e039c`): the planner five of six personas wrote
  first, and a record count that starts again from 1 after both copies are lost. The case's derivation in the tree was
  careful, and complete for the two kinds of planner its author knew. While reading it, three more faults of the same
  kind: a drawn charge of up to 124.5 %, a drawn low charge at which a planner the statement promises says yes (about
  one draw in five), and a sun without array power.
- Why no gate item saw it: matrix, margins, accepted designs and family test all start from the reference. The only
  designs that came from somewhere else were the personas', and a red host suite ended their run before the twin could
  disagree. "0 of 6 on the first run" was read as difficulty.
- New: `factory/bin/replay_rejected.py`, a paragraph in the contract (section 8) and in the persona guide. 128
  firmwares of 25 images had been stopped by a host suite alone; all are flown past it on the images of record
  (`~/lab-runs/replay-1230`, report there; the commit message of `532d3882` says 127).
- **My flights took the namespace's whole memory quota** (22 GiB) and worker `mp07` waited 8 minutes for a pod. Rows
  peak under 1 GiB, so a batch asks for 1400 MiB now, and `~/lab-scratch/bin/quota-room.py` lets one start only when
  every worker keeps room for two pods.

## 30 Dec 11:20: MeterLink level 2 proven on the twin; its host suite looked at before anybody meets it

- `lk11` reviewed, `3b0ffe7c` on `stm32f4/meterlink`: 19 wrong and 9 accepted designs of level 2 as C. EXPECTED was
  written from the host model before the first row; all 60 rows on `lk08-l2` agree with it and no line had to be
  corrected (level 1 needed one correction in 38). I read the 28 patches against the model, ran both compares again
  (exit 0, mismatch 0) and the tests (612 passed).
- The rule of this morning (a host case must hold for every correct design) applied to MeterLink before its first round.
  Found by reading: `ml_may_send` is asked for states that cannot exist (more frames out than the window), where a
  correct `outstanding != window` answers differently; `ml_acked` is asked for receive numbers that were never sent and
  `ml_rx_byte` for frames of other addresses, and neither statement says what they return. `lk12` corrects the suite and
  the statements, and puts at least six independently written codecs through the suite.
- Registered as a candidate. Gate: 14 PASS, 5 UNKNOWN: no split mutant (d), no round (g), no margins (h), and `lk08` was
  built without a commit (k, both levels). `lk12` delivers (d) and (h); (k) comes with the images built after it.

## 30 Dec 11:25: MedPanel has references; its host suite asked the same question before the image exists

- `mp07` reviewed, `a5f7115f` on `stm32f4/medpanel`: a reference per level (161 and 101 typed lines) and the level 2
  starter. I judged the 80 flights again from their logs: 40 of 40 pass at each level, worst alarm 101 ms of 400, keys and
  knob 51 ms of 500, buzzer back after 2.031 to 2.051 s (allowed 1.5 to 2.8). One number of the report was wrong (it
  gives 2.0509 s as the least; it is 2.0309 s, 35 % over the limit instead of 37 %) and is in no committed file.
- Found by reading the driver before the suite goes into an image: it returns the content of `*out` also after a call of
  the debouncer that returned false, and the header says nothing about it, so a correct design that writes `*out` on every
  call would fail. Corrected in `mp08`, which also writes into the header what the suite asks (a double change of the
  encoder, the order of the conditions, the tie between two high alarms) and runs five other correct versions through it.
- Second scenario in one morning where ten minutes of reading the host suite with one question ("which correct firmware
  answers this differently?") found something. The question is now a step of every image brief.

## 30 Dec 11:45: a row "corrected from the twin" had a cause, and the cause was in the model

- `lk12` reviewed, `ba176278` on `stm32f4/meterlink`: 168 impossible cases gone from the host suite, a table of what each
  function returns in both statements, eight other codecs through the suite (20 of 20 draws at both levels), two more
  accepted designs, split mutants, `margins.json` (smallest 33 %). 640 tests.
- The worker had put a check into EXPECTED because the twin failed it at both seeds and the model did not, without a
  cause. I flew the row again with its log (one pod, one minute): a repeated request carries an old receive number;
  without the range check V(A) passes V(S), and the C's `for (k = va; k != vs; k++)` runs until the 8-bit counter comes
  round, some 250 frames. The model counted without a limit, sent nothing, and therefore also said that the likeliest
  mistake of all, no range check, fails nothing. With the model's counter wrapping like the C's it fails `once` at 20 of
  20 seeds and is now a mutant. For briefs: "the twin fails it too" is an observation; the row waits until its cause is read.
- One page had the margins table twice (an earlier form of the script); removed.
- MeterLink's first persona round is prepared (surface, hints, chain k) and starts when the matrix on `lk12` is clean.

## 30 Dec 12:05: PinVault pv11 of record; 1.5 GB of the relay's memory were ours

- 189 rows on `pv11-l1` and `pv11-l2`, none void, none against EXPECTED (40 and 33 wrong firmwares fail a check of the
  run; `copy_all`, the design `pv10` had failed, passes). Record `193e6b1c`, every gate item PASS but (g), round started 11:54.
- Persona runs asked for 4 CPU and 4 GiB each and would have waited behind the matrices for the namespace's 22 GiB;
  they ask for 2 CPU and 3 GiB now (peak of a normal run under 1 GiB, of the worst never-ending firmware 1.9 GiB).
- The relay's `/tmp` is memory. 333 directories there were unpacked lab runs that the factory's own scripts had left between 23
  and 28 December: 1.5 GB, moved to `~/lab-scratch/tmp-moved-20261230`, nothing deleted. Available memory went from 2.0 to
  3.6 GB, which is what two more persona sessions need (0.5 GB each). The rest of `/tmp` belongs to other projects.

## 30 Dec 12:10: MeterLink is a scenario: images of record, clean matrix, first persona round

- `lk12-l1` and `lk12-l2` from `ba176278`: 118 rows, none void, none against EXPECTED; 17 and 22 wrong firmwares fail a check of
  the run, 5 and 11 accepted designs pass. Record `d1ba8d47`. Every gate item PASS but (g); round on level 1 since 12:04.
  Build step 1 of this scenario was done during the night: from the reader model to the first round it took less than a day.
- The compare of level 1 first ended with 1: the list of superseded rows named rows of an older matrix. A new image makes
  that list empty; it is deleted with the first whole matrix on the new image.

## 30 Dec 12:45: rounds on PinVault level 2 and both MeterLink levels; CarpatSat cs16 of record; new token

- The owner's new FEP token was seen at 12:28; it ends 31 Dec 11:24. `TOKEN_GUARD` of the chains is 31 Dec 09:45.
- PinVault `pv11-l2`: six of six in budget (`pv10-l2`: two of six, by the false host suite), two on the first run, one hint.
  The three firmwares the host suite stopped were flown past it: wrong on the twin as well (tamper, journal, PIN change), 0
  suspects. Three of six lost 40 to 55 minutes at one entry: the battery pulled exactly 100 ms after the lid opened, a mark
  written on the 100 ms tick. The rule is in the statement; the report names the opening but not the cut. Wish for the
  next image: the detail line of `tamper` says how long after the opening the power went.
- MeterLink `lk12-l1`: six of six on the first run, no hint, no red local check: FAIL-EASY. `lk12-l2`: six of six, four on
  the first run. Level 1 lacks what TurnKeeper's level 1 lacked: a time bound that meets another rule, and state across
  messages. R14 (a repeated request) and R15 (2 s of silence end the connection) move into level 1 (`lk13`); level 2's
  untouched starter then no longer fails a level 1 check.
- CarpatSat `cs16` of record (`06840b23`): 118 rows, none void, none against EXPECTED (26 wrong firmwares, 14 other correct
  ones), smallest margin 29 %, now from two seeds. Every gate item PASS but (g); round on level 2 since 12:39.
- MedPanel `mp08` accepted (`7a17b767`, `9af9bb2d`), with one decision changed: three times the reference gave a budget of 50 s,
  and a correct firmware that never sleeps uses 48.7 s at level 1 and was stopped at 95 % of the plan at level 2. The
  budget is 80 s, the wall limit 240 s. A rule for the contract: the budget is set by the dearest correct firmware one
  can think of, not by the reference alone.
- What a DeepSeek session costs the relay: a persona 0.45 GB (its own opencode server), a delegate about 0.2 GB (it lives in
  the shared server). The limit "one worker under 4 GB" was made for the first kind.

## 30 Dec 13:50: a defect of Renode and a defect of ours behind one participant's bad afternoon

- Round `cs16-l2`: six of six in budget, four on the first run. Cristian needed four runs; two of the first three were not
  theirs to lose.
- **Run 1, Renode.** At seed 873731267 the computer never receives a CAN frame again after the first power cut. The reference
  fails there too (13 of 34), and so does Ana's firmware, which had passed. Renode's STMCAN keeps its receive queue over a
  reset and leaves the interrupt line high; when a frame is pending at the cut, the restarted firmware's enable makes no edge.
  About 1 of 210 seeds. The model now lowers its lines and empties its queues: the reference (twice) and Ana's firmware pass at
  that seed, logs at seeds 1 and 2 are byte for byte those of `cs16`; 40 more seeds are flying.
- **Run 2, ours.** R14 wanted a normal transient at a charge 25 points above any planner's switch-off. A planner that spends
  its energy early never has one. Cristian's reached 90 % of the best payload time, never under 47.9 %, and was failed; a fixed
  threshold with 2 points of reserve, which the statement promises, failed at 3 of 3 seeds. Now a transient the payload is left
  on through is proof at any charge. All nine planners of the statement pass, every R14 mutant still fails.
- The statement's own formula was flown at both ends of every range: "payload running" with 20 points can miss the share
  limit (1 of 200 with 2 points of hysteresis), so the promise is now 4 to 18.
- Two lines in the contract: `Reset()` of a model; both ends of a promised range are `pass` rows.
- My own mistakes: the first probe image was a level 1 image, because CarpatSat calls its argument `LAB_LEVEL` and docker
  ignores one it does not know; six rows "passed" and proved nothing. `lab build` now refuses an undeclared argument (356
  earlier builds checked: only those two probes). And an edit of `lab` while it ran broke the end of a running build; its
  last line is now `exit`.
- MedPanel: the ignored silence press and "an acknowledge does not end a silence" were stated but not judged; both are now
  (`52c00707`, 608 tests), hints rewritten because the draft named variables only the reference has. Matrices of both levels fly.
- MeterLink: design and host model of the harder level 1 accepted (`3fc39081`, 653 tests); C side and statements with workers.
- Builds stood still from 13:13 to 13:23: the build daemon's own clean-up on the disk of cloud_s1. It ends by itself.

## 30 Dec 14:55: the audit of our own checks, and what it found

FEP went down at about 13:49 and took `mp12`, `mp13` and `lk14`'s last steps with it. Two Sonnet workers took over (the owner's
fallback rule); I did the rest of the queue myself.

- **The question of the audit:** which check fails a design the statement allows? `au01` read 11 scenarios and flew extreme
  designs through their host models. Eight findings; I checked each in the source before touching anything:

| Finding | What failed | Evidence | Now |
|---|---|---|---|
| TideMark, `busy-read`, `raw-one-frame` | "read the last result, then trigger the next": the run's end cuts the last sample off, and a read and the next trigger share a microsecond | 6 of 6 | repaired, row `accepted_pipelined`, `tm13` flies |
| UndaVerde, `startup-sequence` | flash of exactly 1000 or 2500 ms, all red of exactly 300 or 800 ms | 999.7 ms on the bench's clock, 18 of 18 | 5 ms beyond each end, stated; rows `ranges_low`, `ranges_high`, `uv17` flies |
| UndaVerde, `fail-safe-flash` | 2500 ms of flash after RESET, counted from before RESET | 12 of 12 | counted from RESET |
| GridSync, host suite | LOCKED after 48 or 64 good offsets; the statement gives 15 s and no count, the suite 5 s | passes every run check | 120 offsets; row `long_streak_l1`, `gs08` flies |
| PinVault, `constant-time`, `slot-hiding` | a journal that writes every record to both pages: every entry looked like a page turn, nothing was left to measure | 10 of 10 | only an erase disturbs a cycle; row `mirrored`, `pv12` |
| PinVault, `wear` | exactly 15 entries for each erase measured as 14.5 to 14.9 | 10 of 10 | counted from erase to erase of each page: 32.0, 16.0, 15.0, 14.0 for the four layouts, the same at every seed |
| TurnKeeper, R4 | "one queued data frame" did not name the postponed value | 8 of 8 | reworded |
| StackWatch, `restart-hold` | a 10 ms settling delay was said to lose an early ACK | flown: 5 of 5 pass with ACKs at 10.2 to 10.4 ms | **not a finding**: the interrupt stays pending |

- What they have in common: the matrix, the accepted designs and the gate were green on all of them. A reference in the middle of
  its ranges proves nothing about their ends. Two of the eight would have hit an ordinary student (TideMark's loop, UndaVerde's
  1000 and 300 ms).
- **PartiSafe is GO.** `mu01`'s "every user thread faults" was its own set-up: the private memory domain left out
  `z_libc_partition`, which holds the TLS pointer. Repaired (`mu02`, `24a87ac1`): 189 of 189 forbidden accesses refused (96 with
  Zephyr's user mode, 93 with the MPU by hand; the commit's subject says 183, a slip), target words unchanged, a 10 ms pulse never
  later than 10.5 ms over 100 faults. The one known hole (a forbidding region inside a permitting one) is kept out by a rule:
  grant only, never carve. `ps01` writes the specification.
- **Budgets of MeterLink.** Under 40 s of processor time a correct polling design was stopped at 11.8 of 14.3 s at every run of
  level 1, and at 15 to 17 of 34 s at level 2. Now 80 and 140 s; `never_sleeps` must pass, `reads_clock_always` must fail.
- **MedPanel's plan** let a raw key poll through at three of six level 2 seeds, as the model had said (70 %). The odd push press
  is now certain in every plan: 800 of 800 draws, and on the twin at seeds 1 and 2 of both levels. Two races in the accepted
  `irq_edges` design were real and are repaired.
- **CarpatSat `cs17`:** the reference passes 40 of 40 random seeds at level 2; level 1 matrix mismatch 0; the statement's reserve
  formula was flown at both ends (12 planners, 120 seeds each).
- `lk16`'s matrix: 128 rows, mismatch 0 at both levels; the untouched level 2 starter, flown past its red host suite, fails the 11
  checks the model names.
- Replay of host-stopped persona firmwares, 9 of 25 packs flown: CarpatSat's six are the ones the old suite had failed wrongly; one GridSync
  firmware is stopped only by `parse-announce`, which the level 1 statement asks for. No new wrong suite so far.
- `factory/bin/fly-matrix` replaces the flight script I had been copying: builds from the commit, first rows first, stops when a
  reference fails, compares.

## 30 Dec 15:10: two images of record, and one user number for everybody

- **MedPanel is of record** (`mp14`, `fa963606`): both matrices, 154 rows, mismatch 0; margins 26.8 % and more on 200 fresh plans
  a level; instructor page written. Every gate item passes but (g), which needs a persona round. New scenario number 24.
- **MeterLink `lk17` is of record** (R14 and R15 at level 1, budgets 80 and 140 s): 140 rows, mismatch 0, margins 33 %.
- **One row was void, and the cause was ours.** `no_idle@s1`: "could not start unshare as uid 61234: Resource temporarily
  unavailable". The sandbox gives participant code a limit of 512 processes, and the kernel counts that per user over the WHOLE
  NODE. Every container used the number 61234, so all runs of a node shared the 512; with eleven pods building at once a correct run
  could not start its next command. Twice in all our flights (`vg09` had one), but with thirty students on one server it
  would be common, and one fork bomb would have voided everybody else's run. Shown with two pods on one node: a run that starts 480
  processes ends with "Cannot fork" when its neighbour with the same number runs 60.
  labkit 1.7.1 takes the number from the container's mount namespace: different between containers, equal within one.
  The same two pods with their own numbers (34612 and 34609): the 480 processes lived their 100 s, all 14 runs of 60 beside them ended well.
- **`au02`, the second half of the audit** (10 scenarios, host twins only): two findings, both an end of a promise.
  AquaLine level 2: "how long you wait is your choice", 140 ms with 55 ms of pause fails `hmi-heartbeat` at 14 of 100 seeds.
  QuakeNet level 2: a confirmation of 2.0 s keeps every stated rule and fails two checks, because our waves hold the ratio for 1.87 s only
  and the statement does not say so. Repairs with `au03`. Eight scenarios clean.
- **No session straddles 04:00 any more**: `chain-round.sh` starts one only when its whole length ends by 03:50, and, with
  `TOKEN_END`, before the owner token does.
- The gate finds pods three directories deep; `mp14/img/l1-rest/p1` was four, and 54 mutants "had no verdict". The flight was moved to
  `~/lab-runs/mp14img`, with a note. `fly-matrix` already writes at the right depth.
- A slip of mine: the message of hub commit `be81bd4b` says of the earlier flight scripts that two "did not start or judged a stale
  list". Only "did not start" is verified.


## 30 Dec 15:50: PartiSafe specified, TideMark whole on `tm13`

- **TideMark `tm13` is of record** (`4c1767e2`, images from `2f1a2766`): 168 rows, mismatch 0, the read-then-trigger loop is an accepted
  row that flies. The reference's four logs of seed 1 are byte for byte those of `tm12`: the repair moved a judgement, not a run.
- **PartiSafe's specification and host model** (`ps01`, Sonnet 5.6; merged). 17 and 21 mutants, 6 fakes a level, 13 accepted designs.
  Reviewed on seeds the worker had not used (777001 to 777250): every mutant caught, every accepted design passes. The worker had
  flown each end of a range alone; I flew them together (thread mode, wait, partitions, restart, back-off, deadline: 280 designs on
  25 seeds each) and none fails. 48 of them stay as a test: one end at a time is how both findings of `au02` got through.
- Four sentences went into the spec: a fault without an address reports 0, never an old `MMFAR`; start and answer times are in the
  statement's rules, not only in the requirement table; "exactly once" is judged at level 2 only and says so; the first heartbeat's
  gap counts the boot.
- What the grading rests on is still untried: a model hook at the plugin's entry, one at the fatal handler, write watchpoints, all
  under userspace. `pb01` flies these first, with the fallbacks named in advance.

## 30 Dec 16:01: CarpatSat `cs17` of record

- 125 rows, 26 mutants caught, 16 correct solutions pass, none void. The solutions now hold a planner at each end of the reserve the
  statement promises (`early_threshold`, `early_predictor`): the R14 of `cs16` failed `early_threshold` at every draw.
- The seed that once failed a correct persona firmware (873731267) is a row of the matrix and passes. It sets three of the worst values
  of the reference; the smallest margin stays 29 % (the 0x200 keepalive).

## 30 Dec 16:19: two promises kept, and what my kit change had broken

- **AquaLine, `hmi-heartbeat`** (`au03`): 20 designs over the ends of "how long you wait is your choice", 100 seeds each on the host twin.
  Longest gap 1.61 s, a beat left out makes 2 s, so the limit went from 1.5 to 1.8 s at both levels. No mutant gets through:
  `bus_reads_five` still fails four other checks on every seed (the commit's text says three, a slip).
- **QuakeNet, confirmation**: the statement now says what the data promise (every P holds the ratio for 1.86 s at least). Shortest hold
  over seeds 1 to 60: 190 samples in the host suite, 192 in the bench traces, 210 in the run. A practice test fails above 186.
- **labkit 1.7.1 removed a name AquaLine's grader imports** (`PARTICIPANT_UID`), while the kit's README, by me, said "nothing to change in
  a scenario". On the new base its grader would have stopped at the import. Found because `au03` reported 12 tests that were red
  before it began. No image had been built. No other tree of record imports it. Worse in kind: a PressGuard test asked whether
  processes of uid 61234 were left; with the new kit it would have stayed green whatever was left. Repaired.
  Rule for me: after a change of the kit, search every tree of record for the names and numbers that changed.
- The registry's image table now has the kit of each image. It showed that a roadmap line of 29 December was wrong for two scenarios.
- The contract's rule 10 had grown to seven lines on 30 December and its own test (four lines a rule) had been red since; I had not run it.
  Shortened, and it now asks for a design at the ends of two ranges together. 313 tests.

## 30 Dec 16:27: AquaLine writes its own pack; the check of packs knew rule 8 no better than I did

- `tests/pack.py` (AquaLine `f6724f12`, worker `aq25`): 178 rows for level 1, 171 for level 2, read from EXPECTED. For every label that
  `aql24` flew the tree is byte for byte the hand-made one. `aql25` flies from it; `pack-check` finds 88 of 88 and 83 of 83 labels equal.
- `pack-check` had called AquaLine's three open-loop rows a settings problem, although contract rule 8 lets a row fly at the seeds its
  note names. It now compares such a row with its own note (34 tests).
- GridSync `gs08`: both matrices as EXPECTED says, 38 and 34 mutants, 4 and 3 solutions. The matrix flies the reference at two seeds only,
  so 11 more a level are flying before its margins are written: a margin over two seeds would look better than it is.
- Seven scenarios still have no pack command of their own: PressGuard, HALO, YubiKey, VoltChain, GhostTag, UnderDeck, GaraVoce.

## 30 Dec 17:27: a solution written from the statement alone found what 349 rows had not

- AquaLine's level 2 never had a persona round and had no hints: the gate counted the round of level 1 for the whole scenario. Gate
  item (g) now judges every level. To write the hints I first wrote a master from the statement and the hints alone. It lost
  `scada-mirror` at 5 of 150 draws: the check gave the 0.6 s that a silent unit adds to a value's age only for the first 1.6 s of an
  outage, not for every probe. One design (reply wait 130 ms, pause 65 ms, last due row first) lost it at 23 of 40.
- Flight `aql25` stopped at 17:03 for that. Repaired in `45e5e54e`: the 0.6 s last for the whole outage. 63 designs at 40 draws each on
  the host twin: none loses the check any more (6 of the first 42 did), the 146 mutant runs fail what they failed before. `aql26`
  (`61e1e188`, 356 rows) flies since 17:25 with two new pass rows, `by_the_hints` and `last_row_first`.
- `au03` had varied the constants of two existing schedulers and found the heartbeat limit, but not this one, which needs another order and
  other waits together. Lesson: vary designs, not only constants; the cheapest way is one solution a level by someone who has read only
  the statement. That is now a backlog item for every scenario whose level no persona has passed.
- My first version of a hint claimed that a missing `sched_analyzer_valid_set(false)` turns two checks red. It turns none red in 150 draws:
  the given actions look at `online` too. The hint says so now, and INSTRUCTOR.md lists it as a rule without a check.
- Correction: the message of AquaLine `f6724f12` calls `accepted/darius` the one persona who passed level 2. It is a level 1 solution of
  image `aql15`; no persona has ever tried level 2.
- **Rounds carried to a new image** (`factory/bin/carry_round.py`, `bd5a2f59`): when a new image shows a participant the same bytes, the
  round's judged submissions fly again, and if every verdict and every failed check repeats, the round counts for the new image. First
  result: ColdGate, 8 of 8 and 9 of 9 judged runs repeat (`cg15` to `cg17`), so its round counts and it passes the whole gate again. Eight
  levels more are flying or queued. It needs no language model, so it settles part of gate item (g) while FEP is down. With the item judged
  per level, eleven scenarios of 24 now read UNKNOWN there, among them GhostTag, YubiKey and PinVault, which passed as a whole before.
- PartiSafe `pb01` accepted (`stm32f4/partisafe` `fc68890c`): from outside the firmware the bench sees that the plugin ran unprivileged,
  with its own orders, and every write that reached a watched word. Seven rows at 5 seeds fail exactly what the host model says; the
  watchpoints cost nothing measurable. I judged one log again myself (pass, same as the model) and made `stage.sh` refuse an existing
  directory instead of deleting it. Five corrections went into the specification, among them: the secret is written again before
  every job, since a write that got through hid a later forbidden read. `pb02` does level 2 and the remaining measurements.

## 30 Dec 17:41: PinVault pv12 of record

- `pv12` (`5912e9a8`, documents `5a0f3eda`): 99 and 95 rows, none void, nothing differs from EXPECTED; 40 and 33 wrong firmwares fail, 2 and 5
  accepted designs pass. Only the wear margin moved (29.8 to 32.0 entries for each erase, limit 15), since partial pages no longer count.
- The levels' last persona rounds (`pv10-l1`, `pv11-l2`) showed the same bytes as `pv12`, so their 28 judged runs are queued to fly again there.
  UndaVerde's cannot be carried: `uv17` adds a sentence on the 5 ms of tolerance to all three statements.
- `pack-commands.yaml` has PinVault now (both levels OK); without a command: PressGuard, HALO, YubiKey, VoltChain, GhostTag, UnderDeck, GaraVoce
  as before, and UndaVerde has its entry since 17:43 (three levels OK).

## 30 Dec 18:13: UndaVerde uv17 of record, one prediction wrong

- `uv17` (`1f27b292`, documents `02a54296`): 73, 63 and 45 rows, none void. The prediction said no mutant lies within 5 ms of a range's end. One
  did: `tick_changed` at level 2 doubles a start-up flash of 1250 ms to 2501 ms, which the new allowance of 5 ms lets through. Ten other
  checks still fail it. EXPECTED and the instructor's table say so. When a check is widened, look up every mutant's measured value first.
- No margin moved against `uv15`, not even the seed of a worst value.
- The gate still asks for `spin-graded` at two seeds: the pack had flown it once, without a seed. Six rows fly now (`uv17/graded.log`).
- UndaVerde needs a new round on all three levels: the statements have the sentence on the 5 ms.
- Rounds carried so far: ColdGate 17 of 17 judged runs, GaraVoce 24 of 24, TimeCage 30 of 30; none differed. TideMark flies.

## 30 Dec 18:43: five persona firmwares were right and refused; a new scenario's rules accept other layouts

- **Every firmware that only a host suite ever stopped has been flown past it**: 128 submissions of 25 images
  (`~/lab-runs/replay-1230/REPORT.md`). 99 fail on the twin as well. 9 pass today's suites (defects of PinVault, CarpatSat and GridSync repaired
  before). 20 were stopped by the host suite alone, and I read each case: 7 are the red-team persona's, 5 break a rule the statement
  gives, 3 broke one that VanGate's statement gives only since `vg10`. **Five were right**:
  - PressGuard level 2, two of the six personas of the round on `ps20`: they accepted on each connection only the length of telegram it
    carries, as the statement asks ("length wrong with this connection id"); the reference takes any known length. The suite's watchdog
    check fed an OUTPUT telegram on an INPUT connection. Both took the length check out again and passed: the grader taught
    two people to weaken a safety check.
  - PressGuard level 2 (`ps19`), one persona: `pg_sup_ok()` false while the connection is passivated, which moves no valve.
  - PressGuard level 3, one persona: two `if` on one line, a warning about indentation, and the suite compiled with `-Werror` unsaid.
  - VanGate level 2, one persona: the transmitter's waiting flag still set after the last frame of a full block; nobody looks at it then.
- Repairs, for the next images: PressGuard `ee65fed0` and `67e298f6` (two new accepted designs; over 77 trees the suite's verdict changes only for
  them and the refused firmwares), VanGate `485b5e7c`. The contract says now that a warning refuses only where the statement
  says so. Corrections to the message of `ee65fed0`: the second firmware it names (`sofia-martins` r13) fails two checks of the twin besides;
  of `67e298f6`: the budget is 80 minutes, so that persona was over it before the refusal, which cost 7 minutes more.
- Why the matrix had not shown it: every accepted design had been derived from the reference, and the reference is the laxer one. The firmwares of
  real sessions are the best source of other designs we have; `replay_rejected.py` belongs after every round.
- **CargoLog** (candidate C9, worker `cl01`): specification, host model and 92 tests accepted (`dev/cargolog-spec` `67704d1b`, merged here). I wrote three
  storage layouts from the rules alone (first page left free, own header page, corrected pages written anew after a cut), four policies each:
  300 of 300 draws pass at both levels, at most 86 of 250 erases (`test_designs.py`). The little room of level 1 is enough for them.
- Rounds carried: TideMark 15 of 15 judged runs, GridSync level 1 10 of 10, YubiKey 19 of 19, PinVault level 1 7 of 7. None has differed so far.
- UndaVerde: `spin-graded` fails at two seeds on every level, item (l) passes. VanGate's test of a run stopped for its processor time
  followed an old rule of the kit (`e3971a35`).
- The gate read runs of `so01`'s own firmware on MedPanel's image as rows without a line in EXPECTED. A directory with a file
  `NOT_EVIDENCE` is left out now (`69fd294d`).

## 30 Dec 18:59: PartiSafe's build step 1 is complete; PinVault's rounds carried

- **PartiSafe `pb02` accepted** (`stm32f4/partisafe` `570fee24`). I judged its 40 flights again: on all 40 the failed checks on the twin
  equal the model's; 23 tests pass. Measured: 100 restarts of the plugin with no bad return (212 us from creation to the fault report),
  9 us for an abort whether the thread spins or sleeps, an overflowing stack always reports reason `0x13`, never "stack". A plugin that loops
  for ever costs no more wall time than an idle one. Both risks of the specification are closed and its seven corrections are in `SPEC.md`.
- One of them is about Renode: **on a stack overflow the exception frame is written below the stack**, past the MPU and past the
  watchpoints. The ARM manual says a processor refuses that write; not checked on a board. No job may be judged by that word.
- One was a fault of our own plugin: it read its orders again after sleeping, so a thread that should have been stopped computed the next
  job's correct answer and the wrong supervisor passed.
- **PinVault**: level 2's 21 judged runs repeat on `pv12`, so its rounds count and it passes the whole gate. Carried in all: 143 judged runs of
  seven scenarios, none different. Seven scenarios still read UNKNOWN at item (g): AquaLine 2, GhostTag 2, GridSync 2, and every level of
  MeterLink, MedPanel, CarpatSat and UndaVerde. All of them need FEP.
- Two images follow from the refused firmwares: VanGate `vg11` (`8147c3e8`, 429 rows) flies since 18:56, PressGuard `ps22` (`f95c0cdd`,
  542 rows) waits for AquaLine and QuakeNet. PressGuard's two new sentences had been written into the generated statement only, where the next
  build would have dropped them; they are in its source now (`a900c69e`).
- `so02` (MeterLink from the statement alone, brief `w264`) started at 18:54 on `pb02`'s slot.

## 30 Dec 19:19: old sessions' firmwares fly on every changed image

- **Regression runs** (`carry_round.py pack --changed`): the judged submissions of a level's last round fly on the new image even when its
  statement changed. They carry nothing, but a real firmware that passed and now fails is a finding before the image is of record
  (contract, section 7). Reason: the five right firmwares of 18:43 had been refused by suites that every design of ours passed.
- Packed and queued on one pod: AquaLine 1 on `aql26` (6), QuakeNet 2 on `qn22` (9), then VanGate's three levels on `vg11` (33; the surface is
  the same bytes, so this one can carry), then UndaVerde 1 to 3, CarpatSat 1 and 2, MeterLink 1 and 2, GridSync 2 (90). The prediction is in
  `~/lab-runs/carry/PREDICTION-go6.md`: whatever passed then passes now.
- `aql26` and `qn22` change what a participant reads (AquaLine 1: a gap of 1.8 s, not 1.5; QuakeNet 2: a P wave holds the ratio for 1.86 s, with a
  sample test for it), so both need a new round once they are of record.
- VanGate `vg11`: the control rows are as they should be at all three levels (reference passes at two seeds and again, starter fails 10, 3
  and 3 checks); 414 rows are left.

## 30 Dec 21:38: the first regression run finds two grader defects in QuakeNet level 2

- **`qn22` is abandoned**, stopped at 20:56 after 94 of 107 level 2 rows. A firmware that had passed `qn21-l2` failed on it, and with the matrix's
  `confirm-186@s2` that led to two defects which `qn21` has as well:
  1. The statement promised that every run is fair to any arrangement of high-passes from 0.7 to 1.0 Hz; the draws were checked against filters of
     sixth order only. Two high-passes, which two sessions had chosen, fail 14 of 60 accepted runs at 0.7 Hz, 5 at 0.8, 1 at 0.9, none at 1.0.
  2. The host suite's case of a beacon cut by one byte is ambiguous when the beacon's last byte is `0x7E`: any right firmware was refused in 1 of
     256 draws (13 of 2000 for the reference).
- **Repaired** for `qn24`: the statement names the designs it promises (two or three second-order high-passes from 0.8 to 1.0 Hz, or one and two leaky
  integrators), `replay.RIGHT_PD` holds exactly these, and both the run's draw and the host suite take no event on which one of them fails. Four new
  accepted rows. `andrei-r01` (0.75 Hz) stays outside the promise.
- The price: a level 2 draw looks at 2400 raw events on average (2 to 40 s of processor time, mean 15 over 12 seeds). The four new designs pass at both
  matrix seeds and 10 draws of the host suite each in the host model, and the participant's sample suite. `qn24` (`b2261507`, 260 rows) flies since 21:36.
- Lesson: a promise in the statement and the set that the draws are checked against are the same list, in one place.
- **`so01` accepted**: MedPanel from the statement alone, four designs a level, first try: 160 of 160 draws pass and the 16 rows at seeds 1 and 2. One
  sentence is open: whether an alarm that begins during a running silence sounds. No drawn run has the case (400 plans), and `mp15` (`6ee17279`) says so; two of the four designs a level fly with every matrix from now on.
- **PartiSafe `pb03` accepted** (`c57ecbd8`, 94 tests): the grader's drawn host suite, the participant's sample suite, the check table, the plan's
  guarantees on 1000 seeds a level, void logs. Five right designs written from the rules pass 300 of 300 draws a level, eighteen wrong ones none of 100.
  Corrected in the specification: the plan takes 22.1 to 24.1 s at level 2. The grader is briefed (`w267`).
- Regression and carried runs so far: AquaLine 1 6 of 6 repeat on `aql26`, VanGate 1 16 of 16 on `vg11` (carried).
- CargoLog's build step 1 is with `cl02` since 21:08 (flash chip in C#, brief `w266`). FEP is still down.

## 30 Dec 22:04: CargoLog's first flights

- `cl02` (Sonnet 5.6) reviewed, 13 tests rerun, committed on `stm32f4/cargolog` (`cd3f737e`, `7fa88eb5`, `ca7ad32b`). The first risk is closed: the C# chip
  keeps its array through the cold restart it causes itself, stops a program at byte n, and seed 1 gives the same log and image on two nodes.
- The one row where flight and model parted was the model's error: it cut the supply before an early answer. Corrected in the hub (`004e23b3`); all 26 judged
  runs now equal the model line for line. The worker's table counted 27 runs, there are 26.
- With the measured times (a page read 290 us, decoded 95 us word-wise and 330 us bit by bit) the limit of 250 ms for one answer left a slow but right design
  2 %. It is 400 ms now; the nearest design that has to fail needs 806 ms.
- Found in the review: "only the chip survives a cut" is not true yet, and CarpatSat and StackWatch have the same gap (read in their scripts, not flown); SkyPatch closes it for RAM. The platform file
  gives six memories a program can write (`~/lab-runs/memprobe/p1/log.txt`). Fix for CargoLog in `w269-cl03`; CarpatSat and StackWatch in ROADMAP.
- `pb04` (PartiSafe's grader) runs since 21:53.

## 30 Dec 22:25: a judge stricter than its statement (MeterLink), PartiSafe's grader

- **`so02` accepted** (Sonnet 5.6, 9 pods): MeterLink solved from the statement alone, four designs a level. Level 1 passed everywhere at the first try. At level 2 a
  design that sends its repeated frames 5 ms apart was refused by `retransmit` on 20 of 20 draws although the statement allows "a frame every few milliseconds": the
  judge closed a repetition 5 ms after its first frame and the statement gave no number. Now both say "the last within 25 ms of the first" (model `f5418989`, scenario `e1bc01c5`). The kept logs judged
  again: 46 refused runs pass (longest repetition 15.0 ms), 324 others keep their verdict. 22 of 22 mutants are still caught on 100 seeds, 12 of 12 alternatives pass.
- `lk18` (`8bc04553`) carries it with `so02`'s designs in the matrix; it waits for `mp15`. Until then `lk17` is of record **with this defect**: a level 2 session on it that fails
  `retransmit` alone is to be judged again before it counts.
- Both workers who had nothing but the statement found something (`so01` an open sentence in MedPanel, `so02` this), after matrices and rounds had passed over it. It becomes a
  fixed step before a scenario's first persona round.
- **PartiSafe `pb04` accepted** (`763bf512`, `52592133`): `grade.py` builds the harness plus exactly two files of the participant, draws the seed after the participant's build is over;
  the 18 graded rows of the report agree with their `results.json`. 8.9 s (level 1) and 16.1 s (level 2) of processor time a run, 669 MB. 120 tests. Next: the references (`w270-pb05`).
- **QuakeNet `qn24-l2` regression**: 8 of 9 old sessions repeat their verdict. `darius-stan-r02` failed `pd-accuracy` on `qn21` and fails the host suite now; its displacement has one
  second-order high-pass, which the statement calls too weak. As predicted, no pass was lost.
- Running since 22:1x: `cl03` (CargoLog level 2) and `au04` (five accepted designs). FEP is still down.
- 23:15: regression of UndaVerde 2 on `uv17-l2` (15 of 15 judged runs repeat) and CarpatSat 1 on `cs17-l1` (9 of 9). CarpatSat 2 flies. FEP answers with a reset connection.

## 30 Dec 23:37: AquaLine `aql26` flown; a rule of the kit had made one row void

- 356 rows in 5 h 43: every row as expected but `bus_flood`, void at both phases of both levels. The row buries the bus from 20 s of 30 on. The kit now calls a budget that is used up after half of the
  plan void (the host may have been busy) and only before half of it a failure; `aql24` still had the older rule. It floods from 5 s now (`986b0582`) and flies again. A participant could
  not have gained anything: void is never a pass.
- All five accepted designs of level 2 pass, `last_row_first` with them, whose mirror check had failed at one seed until this afternoon. Margins as on `aql24`, smallest 25 %.
- Searched the kept logs of all scenarios for the same trap (`~/lab-scratch/late_stops.py`): `early_end_flood` of VoltChain (stopped at 63 % of the plan) and `arch_polls_timer` of GhostTag (50 %) will be
  void on their next image; VanGate's `ends_early` and `never_sleeps` stop at 42 to 47 %, close to it, and `vg11` is flying with the new rule.
- 23:38: regression of CarpatSat 2 on `cs17-l2`: 8 of 10 judged runs repeat; the two others failed on `cs16` through a defect of Renode's CAN model and one of our judge (LEDGER 13:50) and pass now. Nothing that
  passed fails. `carry_round.py` had reported four differences: it left out a failed check whose detail has the words "not judged" somewhere. Repaired with a test; read again, no
  other pack was touched by it (`~/lab-runs/carry/carpatsat-cs17-l2/NOTE.md`).
- 23:43: MeterLink 1 on `lk17-l1`: none of the six old passes repeats, and that is right: all six fail `idle-end` and `sequence` and nothing else. They answer after 2 s of silence as if the connection still
  stood. That is R15, which `lk13` moved into level 1 because `lk12` was too easy; the old statement did not ask for it. My prediction ("whatever passed then passes now") had forgotten the change.
  R14, moved with it, costs nobody anything: all six pass `once` without having been asked.

## 30 Dec 23:55: CargoLog's level 2 flies

- `cl03` (Sonnet 5.6, 4 pods of 8) reviewed and accepted: `c7dedc13` to `9308c477`. Judged again by me: 38 of 38 runs that have a twin equal the host model line for line, at both levels. The longest answer takes 29.5 ms
  of 400, a run 58 to 62 erases of 250; 89 s of processor time a run, 43 % of it in the 15 mounts.
- Its log parted from the model at first, at a program cut after 249 bytes: whether such a page still decodes depends on the data, and the model wrote other data than the bench. The judge flies its twin with the bench's data
  now. The statement must not promise either outcome.
- The probe of what survives a cut found two things more than Renode's platform file shows: the RTC's backup registers and the option control register. I cleared both in the restart and flew the probe again
  (`cl03r-p1`): nothing is left after any of six cuts, and the logs of both levels keep every byte.
- Confirmed: at level 2 an unanswered request is dropped after 2 s, not 500 ms, so that a firmware that sleeps the datasheet's maximum fails `answer-time` and not `answers`.
- The corners of the five pure functions are decided (SPEC section 7) before the host suite is written; two flipped bits are judged through `cl_check` only, so that a design that leaves them to the CRC is accepted.

## 31 Dec 00:12: AquaLine `aql26` of record

- `bus_flood`, flying from 5 s, fails `run-completes` at both phases of both levels; `compare` over all directories of `aql26` says mismatch 0, OK at both levels. Record is `2b7e0803`, images `aql26-l1`
  and `aql26-l2`, the first of this scenario on kit 1.7.1. Every gate item passes but (g): the statement changed, so the six passes on `aql24` count as a regression only, and level 2 never had a round.
- The gate called (l) UNKNOWN at first: it read the old sessions flown again on `aql26-l1` as rows of the matrix without a line in EXPECTED. `~/lab-runs/carry` carries `NOT_EVIDENCE` now, as any
  flight with foreign firmware does; the answer of a carried pack is its `REGRESSION.json`. No other scenario's items moved.

## 31 Dec 00:50: the engine answers again; PartiSafe has its references

- FEP answered at 00:45 (first token after 0.4 s, 0.5 s with five streams on it); it was down since 13:49 on 30 Dec. New work goes to DeepSeek again, the Sonnet fallback only finishes `au04`.
- `pb05` (Sonnet 5.6, 4 pods of 8) reviewed and accepted: PartiSafe `bb45c83d`, `1d34b436`. Both references pass 40 of 40 seeds and equal the model; I measured the 80 logs again and got the same table: the nearest limits are the
  heartbeat gap (32 %), the latest deadline (33 %) and the valve (34 %). Graded 25 of 25 and 39 of 39. Lines to type: 139 and 48 of 250. Suite 129.
- Six streams: `cl04` (CargoLog's host suites, plan and void rules) and `so03` (AquaLine 2 from its statement alone), and two persona chains of two sessions each: AquaLine 1, CarpatSat 1 and 2, UndaVerde 3; GridSync 2,
  UndaVerde 1 and 2. AquaLine 2 waits for `so03`.
- `chain-round.sh` knows two clocks now. It let no session start that could not end before 03:50 counted in the persona's own minutes (180 for CarpatSat), but 354 sessions since 28 Dec really took 7 minutes in the middle;
  only PressGuard, SkyPatch and PinVault went over 60. `WALL_MIN` is the real length it reckons with, 60 for these rounds.
- Old submissions on changed images: MeterLink 2 (`lk17-l2`) 8 of 8, GridSync 2 (`gs08-l2`) 8 of 8, UndaVerde 1 (`uv17-l1`) 22 of 23. The one difference is wanted: a start-up flash of 999.6 ms for 1000 is inside the
  5 ms that `uv17` allows and says so; the run fails `pedestrian` as before.

## 31 Dec 01:00: MedPanel `mp15` of record

- 162 rows, seeds 1 and 2: every row as expected, none void; `compare` mismatch 0 at both levels. The four designs `so01` wrote from the statement alone pass with it. Margins as on `mp14`, the smallest is the
  buzzer's return after a silence (26.8 %). Record `9b23fcd3`, images `mp15-l1` and `mp15-l2` (kit 1.7.1). Its pack command is in `pack-commands.yaml` now: 32 and 49 labels, all equal.
- Every gate item passes but (g). MedPanel has never been in front of a persona; both levels are queued behind chain B, QuakeNet 2 (`qn24-l2`) after them once its matrix is clean (`chain-day31c.sh`).

## 31 Dec 01:20: three persona rounds in half an hour; CargoLog's host suites

- `cl04` (FEP) accepted after repairs by me: CargoLog `0e4a00b0`, `3505780f`, 106 tests. Its suite asked about sequence numbers 2^31 and more apart, which the specification leaves open; a right design could have been
  refused, the same fault that had cost five right firmwares on 30 Dec. The suites now have a test that the right designs of the tree pass them. Next: its `grade.py`.
- QuakeNet `qn24-l2` complete: every row as expected but `mask-confirm-76` at seed 1, void at the 1800 s of the row limit (its twin at seed 10001 needed 1340 s and fails as it should). It flies again with 3600 s.
  Level 1 (`qn24l1`) flies since 01:08.
- **AquaLine 1 (`aql26-l1`)**: 6 of 6 at the first judged run, minutes 29 to 53. Only one failed local check keeps the level from FAIL-EASY. It stays as the entry level and is not quoted as a measure of difficulty.
- **GridSync 2 (`gs08-l2`)**: 6 of 6, five at the first run, minutes 26 to 76. The gate passes on every item again. Ana found a sentence that was wrong since the first image: `servo_hold` and `quality_lost` are not called ten times a second
  without a master but once, when it is lost. No verdict depends on it; text for the next image.
- **CarpatSat 1 (`cs17-l1`)**: 6 of 6, one at the first run, minutes 37 to 87. The sentence on the age of a repeated value (R3) was read two or three times by three of six, for the third round in a row.
- No suspect in the replays of the three rounds: every firmware a host suite stopped is also wrong on the twin, or was not finished.
- The gate had read `so03`'s trial designs on `aql26-l2` as rows of AquaLine's matrix; `~/lab-runs/so03` carries `NOT_EVIDENCE` now, from the start in the next such brief.
- `pb06` (FEP) works on PartiSafe's images and budgets since 01:05.
- 01:31: the QuakeNet row came back: `mask-confirm-76@s1` fails `detector-bench` and `station-audit` after 1276 s, as its twin at seed 10001. `compare` over the three directories of level 2 says mismatch 0, OK. The image becomes the
  record together with level 1, which flies.
- 01:31: the line above on the replays was written before CarpatSat's had ended. It ended at 01:27: seven firmwares, all wrong on the twin, 0 suspects. Ana's and Andrei's, right in 64 of 66 cases, report a stale
  command counter in their housekeeping (`hk-truth`), so the host suite's two cases stand for a fault the bench sees as well.

## 31 Dec 01:44: CarpatSat passes every gate item; UndaVerde's limits were too tight for a busy node

- **CarpatSat 2 (`cs17-l2`)**: 6 of 6, four at the first judged run, minutes 23 to 66; the gate passes on all items. Level 2 costs this model less time than level 1 does.
- **UndaVerde 3**: 9 of 11 old submissions repeat on `uv17-l3`; the two others are void, stopped by the wall limit after 256 s with 230 s of processor time used. An evaluation had 290 s in all, and with twelve pods on the cluster right firmware
  takes 205 to 235 s at level 3; the matrix had one void row for the same cause. Budgets are 1.5 times the most the reference took now, the wall limit 1.5 times the budget (`d5d0bce1`, 232 tests), for the next image. Void is no wrong
  verdict, but a participant on a busy server would have met it in about one run of six. The persona round on `uv17-l3` runs with the old limits: its void runs do not count.
- **VanGate `vg11`**: level 2 clean (mismatch 0), level 1 but for `never_sleeps@s202`, stopped at its 300 s at exactly half of the plan: void, as feared at 23:37. It flies again; the budget goes to 240 s (twice the reference) with the next image.
  Level 3 flies.
- 01:48: `never_sleeps@s202` again: fails `run-completes`, stopped at 15.0 s of 30, so on the line once more and on its right side this time. Level 1 of `vg11` is clean over the three directories (mismatch 0). The lower budget stays on the
  list: at 300 s this row is a coin toss, and so would be a participant's firmware like it.
- 01:52: **labkit 1.7.2** (`676715bd`) and its base image: a red host suite ends its line with "and 12 more, in all: modes 17 of 17"; `ram_fill` covers Renode's 256 KiB. In a pod, as root: the sandbox's self-test 13 of 13, 291 of the kit's 292
  tests; the one that fails wants `factory/remote/lab-batch-runner.py`, which was not uploaded, and passes on the relay.

## 31 Dec 02:24: VanGate `vg11` and MeterLink `lk18` of record; AquaLine 2 solved from its text, two faults of ours found

- **VanGate `vg11`** (`af290b34`): 430 rows on three levels, mismatch 0 with the row that was flown again. Smallest margin 33.3 %, the reference takes 125 s of 300 s.
- **MeterLink `lk18`** (`53b6756b`): 152 rows on two levels, mismatch 0, none void. The meters `so02` wrote from the statement alone and the reference that paces its repetitions pass. Smallest margin 33 %.
  Level 2's statement changed (25 ms for a repetition), so its round is owed on `lk18`. Its pack command is recorded: 35 and 41 labels, all equal.
- `pack-check` read EXPECTED in the live worktree and called `vg11` red for a row written for the next image. A scenario can name `expected_commit` now.
- **`au04`, ends of what the statements promise**: SkyPatch, UnderDeck and YubiKey 4 accept all their designs (12 of 12 each). VanGate's `no-flood` refused a cycle of 46 ms, which rule 2 allows (45 to 55): it counted from 48.5 ms.
  Repaired for the next image with the budget of 240 s (`298f1a7d`, 115 tests).
- **`so03`, AquaLine 2 from its statement alone** (FEP, 8 pods): design A passes at the first attempt and 10 of 10 fresh seeds; design B 10 of 10 after one shift of its start. So the level can be solved from its text. Two faults are ours:
  1. B's first version was void at seeds 1 and 2, twice each. The noise burst of F5 waits for 5 ms of silence, but every device takes 6 to 15 ms to answer: a request in flight at 25.0 s always got the burst on its answer. If that request
     was a write, its unit applied it and the other three plants did not, and the run was void. The statement says "first idle moment"; the burst waits for 25 ms of silence now.
  2. A retry exactly 50 ms after a busy answer fails `busy-retry` on 12 of 12 seeds, though the statement says "50 ms or more".
  Both are repaired in `dev/aqualine-sched`, not flown yet. AquaLine 2's persona round waits for that image (`aql27`).
- **UndaVerde 1 (`uv17-l1`)**: 6 of 6, none at the first run, minutes 43 to 85, hints for one. All six failed on the same consequence of R6 (two presses before one CROSS green need two walks) and found it in a failed run. Write-up in
  `factory/results/personas/undaverde/README.md`.
- 02:43: the pause that `busy-retry` refused was measured with full logs (`~/lab-runs/so03v`): 49.936 ms where 50 is the limit, 64 us short. The slack of 1 ms covers it. `text_alone_b` is void at seed 1 again on `aql26-l2`, so its row
  in the matrix of `aql27` will show the repair of the burst.
- 02:43: **UndaVerde 3 (`uv17-l3`)**: 6 of 6, three at the first judged run, minutes 28 to 70, one void run of 16. Right firmware took up to 236 s of the 250 s: the wider limits of `d5d0bce1` were needed. The statement of level 3 gives the rules of
  levels 1 and 2 only "in short"; `uv18` will carry them in full.
- 02:45: `pb06` (FEP, 9 pods) reviewed and accepted: PartiSafe `518eb1ac`, 141 tests. References over 20 seeds take at most 8.9 and 18.1 s of processor time; the budgets are 40 and 140 s because a right supervisor that polls without
  sleeping needs 20 s and about 74 s. Its last two level 2 packs were lost with the worker (its `lab` clients ended with its session and took the pods along); I fly them again on an image built from the commit (`~/lab-runs/pb06d`).
  A worker's long batch has to come back before the worker ends, or be started by me.
- 02:38: MeterLink 2: 8 of 8 old submissions repeat on `lk18-l2`.

## 31 Dec 03:12: UndaVerde read at all three levels, `uv18` written; PartiSafe's level 2 numbers; YubiKey's pack proved

- **UndaVerde 2 (`uv17-l2`)**: 6 of 6, two at the first judged run, minutes 26 to 107, hints for one, no void run, 0 replay suspects. All four who failed failed on the wait for the corridor's zero, missed by a few milliseconds: a whole
  cycle more (18934 ms for 9469). That is the level's subject. With levels 1 and 3 all 18 sessions passed.
- **`uv18`** (`f2b7ac3e`, 241 tests, kit 1.7.2): every level gives its rules in full, messages name lamps, press times and early or late, examples for `clearance_ms` and `slew_ppm`, the cycles a preemption takes out of the judgement.
  No verdict changes. Armed behind QuakeNet's flight: 130 rows.
- **Persona harness, a fault of ours**: a run's subdirectories (`output/run1/centre.log`) were not handed to the personas, though the lab gives them and UndaVerde's hints send people there. Repaired (221 tests). UndaVerde, TimeCage, VanGate
  2 and 3, SkyPatch, QuakeNet and UnderDeck leave such logs, so their earlier rounds were played with less to read than a participant has: passes stand, minutes and complaints about the report are on the hard side.
- **PartiSafe 2** on the image of `518eb1ac`: reference and pair pass with equal bench logs (17 to 18 s of processor time), 20 untouched starters score 2 of 39, two right supervisors that never sleep pass with 63 s of 140 s. The first
  budget (60 s) would have voided both. Committed (`21fd84f4`).
- **YubiKey**: the pack of `yk19` is what its commit gives, 26, 45 and 29 labels equal; entry in `pack-commands.yaml`.
- AquaLine `aql27` flies since 03:05 instead of 03:30: no persona session was left to make room for.

## 31 Dec 03:35: `au04` closed: five right designs at the ends of the statements, one check of ours was wrong, one design was luck

`au04` (Sonnet, `~/lab-runs/au04`) built five designs that the statements allow and nobody had flown. Each is a row of its scenario's matrix now, flown again with the next image.

| Scenario | Design | On the image of record | Commit |
|---|---|---|---|
| SkyPatch | GET blocks of 64 bytes (also 128, 256) | 12 of 12, 2 of 2, 2 of 2 | `ec931fc5` |
| YubiKey 4 | the two storage sectors in turn | 12 of 12 | `07eff418` |
| PressGuard | the press stays stopped where the hands were lost | 6 of 6; two seeds at four levels fly on `ps22` | `e62266e3` |
| VanGate 3 | gateway cycle of 45 to 55 ms | 46 ms refused by `no-flood`: **the check was wrong**, repaired in `298f1a7d` | `298f1a7d` |
| UnderDeck 3 | complementary filter with four fixed gains | 12 of 12, see below | `05baf5e4` |

- **UnderDeck: 12 of 12 on the twin was luck.** The same gains pass 33 of 40 native evaluations: with 0.15 and 0.15 for the rangefinder the speed estimate is too rough and `failsafe-landing` reads up to 0.815 m/s (limit 0.8) or down to 0.087 (limit 0.2).
  The statement's sentence ("a complementary filter with fixed gains works as well") holds all the same: four other tunings pass 40 of 40, and the one that is the row now (0.25 and 0.08) 200 of 200, with descents of 0.29 to 0.58 m/s.
  A handful of seeds on the twin does not show a failure rate of one in six. Where a native model exists, an accepted design gets its 200 evaluations there before it becomes a row.
- **VanGate's 45 and 55 ms exactly** fail `cluster-period` by 0.1 ms and 1 us: such firmware sits on the limit itself and its tick pushes it over. Not a fault of the check. Levels 1 and 2 were not flown with it.
- Tests of the processor budget in SkyPatch and UnderDeck still wanted "fail" for every stopped run; the kit has said since 1.6 that a run stopped after half of its planned time is void. Both follow the kit now. **The statements of
  these two do not explain that rule yet.**
- `pack-check` reads EXPECTED at `expected_commit` for SkyPatch, YubiKey and UnderDeck, whose worktrees have rows for the next image: 38; 26, 45, 29; and 38, 22, 13 labels equal.
- 03:38: **VoltChain** has its entry in `pack-commands.yaml`: the scenario always had a pack command (`run_mutations.sh prepare`), only the entry was missing. The packs of `bms16` are what the commit gives: 71 labels at each of three levels.
  Without a pack command are HALO and GaraVoce, without an entry StackWatch, SteadyCut, TimeCage, TurnKeeper and QuietTick; briefs for all seven are written.
- 03:45: the three flights had the whole quota, so four persona sessions and a worker would have waited for pods from 05:00 on, inside the last hours of the token. A flight can be parked now: its finished rows are copied out of the pods, its clients
  ended, the rest flown later. Tried on PressGuard's level 4: 4 rows kept, 148 left. Two scripts in `~/lab-scratch`; they belong in `fly-matrix` once they have carried a flight to its end.

## 31 Dec 05:42: QuakeNet `qn24` of record, CargoLog has a grader, MedPanel and MeterLink 2 read; a memory kill of my own making

- **QuakeNet**: both matrices clean on the image built from `b2261507`: 53 mutants and 11 red-team rows at level 1; 39, 8 and ten other right solutions at level 2; mismatch 0. Smallest margins 26 % (`pick-accuracy`) and
  27 % (`sensor-health`). Docs `8812fa3c`, record and pack command in the hub. Level 1 gives participants byte for byte what `qn21` gave, so its old round is flown again and may carry over; level 2 is played anew since 05:35.
- **CargoLog, build step 2 complete** (`44018836`, 138 tests rerun, diff read): `grade.py` builds the participant's four files as another user, judges the pure functions by value, flies and decides pass, fail or void. The smoke
  firmware gets 24 of 24 and 33 of 33 with the model's log line for line; 15 runs of 13 kinds gave the predicted verdict but one.
  - **The one**: a call of an address with neither RAM nor flash. Renode logs `CPU abort` and hangs, so the run was void after 15 minutes, "a platform problem". It is the most ordinary beginner's bug there is and concerns every
    scenario. The repair belongs in the kit (labkit 1.8.0, brief `w280-kt02`): see the line, stop at once, call it the firmware's.
- **MedPanel's first rounds (`mp15`)**: 6 of 6 at each level, three and five of them on the first judged run, no hint taken, minutes 29 to 67 and 26 to 58. Four of six stumbled on the same thing at level 1: `snprintf` puts a NUL behind the 24
  characters of a display row. For the next image: ROADMAP.
- **MeterLink 2 (`lk18-l2`)**: 6 of 6, five on the first run, minutes 31 to 112, no hint. The one who needed three runs saw a lost frame as four separate failures ("168 bytes short"): the message should name the send that was never repeated.
- **Persona harness**: in all three rounds the typing allowance is the worst moment of about half the personas ("26 typed lines over after I had already written it"). It measures the harness, not the lab: ROADMAP.
- **05:15, my fault**: a search with a bounded repeat over my own 100 MB transcript took all the memory the agents share; the kernel killed my session, and with it two persona chains, the queue, a flight's client and three
  live persona sessions. No evidence lost: AquaLine's finished rows were copied out of the pods, the three sessions were played again. Now: `factory/bin/keep` starts long scripts as units of their own, outside the session.
  `setsid nohup`, the way until today, never did that.
- Two smaller ones: preflight refused AquaLine 2 because a starter check passes at one phase and fails at another; it compares what passes at every phase now, as the gate does (`04f1f513`). And I released QuakeNet's round while the
  registry was still being rebuilt: three personas refused at 05:35, started again at 05:41. A round is released after the registry's last line, not before.
- 05:47: **the typing rule counted over all sessions**: 213 of 666 feedback files (six personas) name it as the worst moment, 22 of 110 for Ana, 49 of 109 for Cristian. The ratings hardly move with it (SUS of those who name it against
  those who do not: -1.0, +2.1, +2.1, +1.9, -0.3, -2.9 points for the six), so earlier ratings stand; what was lost is a third of the sentences about the lab. Such remarks have a field of their own from here on (`session_rules`, 223 tests).
- Gate: GhostTag 2 stood open because a later pilot on an image that was never promoted (`gt27-l2`) hid the round on the image of record; repaired (`e83bebbc`). After that every open item of the gate is a persona round that runs or is queued.
- Workers out: `kt02` (labkit 1.8.0) since 05:45, `cl06` (CargoLog's reference and starters) since 05:42, with `ss01` and `pb07`.

## 31 Dec 06:10: labkit 1.8.0, PartiSafe has its statements, MeterLink 1 is too easy for our personas

- **labkit 1.8.0** (`101caa61`, worker `kt02`, 21 minutes, 3 pods): a jump to an address with neither RAM nor flash fails `run-completes` after 7.6 s of Renode with a sentence that names the address and the three usual causes; until now it was a void run
  after 900 s in every scenario. Two right firmwares keep 24 of 24. Reviewed: a line that only quotes an abort (a UART's output, a trusted machine's name in it) could have turned a failure into a void run; the pattern is anchored now, 311 tests.
  Twelve scenarios fly several machines and pass `participants=` with their next image: AquaLine, VoltChain, HALO `n0`; GhostTag `(?:tag|rogue|replay)-\d+`; PressGuard `n[01]`; QuakeNet `n[1-6]`; SkyPatch `n[0-2]`; VanGate `n2`;
  GridSync `pmu[1-3]`; CarpatSat `obc`; ColdGate `gw`; UndaVerde `c[0-3]`. Without it an abort is still void there, but after two seconds.
- **PartiSafe, build step 4 complete** (`1bc14693`, 156 tests, worker `pb07`): both statements, with tests that recompute every example and limit from the model and compare the quoted log lines with flown logs. Edited in review: one false sentence (the plugin's
  division rounds down, C's does not), documents a student does not have, and level 2's steps, which gave away the copy trap (`toctou`). Images `pb07-l1`, `pb07-l2`. A worker (`so04`) solves both levels from the statements alone before any matrix flies.
- **MeterLink 1 (`lk18-l1`)**: 6 of 6 at the first run, no hint, no failed local check, minutes 37 to 75, SUS 60 to 87.5. The gate says FAIL-EASY, as for `lk12` before R14 and R15 came into the level. It is not made harder a second time: a
  codec and a state machine with worked examples are what our persona model does best, the level is the entry to level 2 (5 of 6 at the first run), and only people can say how hard it is for them. The FAIL stays visible in the gate; no waiver.
- **QuakeNet 2 (`qn24-l2`)**, four of six read: all passed at the first judged run, 73 to 252 minutes, each after a failed local check. All four lost 15 to 25 minutes on the same thing, and it is ours: the statement tells them to copy level 2's test file, header and
  Makefile from `problem/level2/` into `firmware/`. The starter has to hold them.

## 31 Dec 06:19: the wave "every scenario on labkit 1.8.0" begins

- **Base image `kit1.8.0`** (`sha256:e8a16c33…`, from `101caa61`): in a pod as root the sandbox self-test gives 13 of 13 rows and the kit 312 of 312 tests. BuildKit had stood still for half an hour because its garbage collection
  ran on the HDD; nothing was restarted, both waiting builds went through at 06:05.
- **UndaVerde went first** (`7fd05f78`, 250 tests): its `uv18` had not flown, so the kit, `participants=c[0-3]`, a mutant `jump_to_nowhere` a level and a sentence in each statement cost no extra matrix. The queue flies this commit when AquaLine is done;
  the pack made from `f2b7ac3e` was never flown.
- **One brief for the rest** (`w283-kit180-common.txt`) and one short file a scenario with its machines, its text items from the persona rounds and its list of files. Out: `qk18` (QuakeNet; also ships level 2's test files in the starter, the 15 to 25 minutes all six
  personas lost) and `mk18` (MedPanel). Written: MeterLink, SkyPatch, UnderDeck, VanGate, YubiKey, HALO, GhostTag, VoltChain.
- **Pack commands** (`pk-five`, 10 minutes, no pods): StackWatch, SteadyCut, TimeCage, TurnKeeper and QuietTick can be packed again from one command; every flown tree of their 385 labels equals the generated one (the message of `ee44294d` says 241: a slip). One finding: StackWatch's EXPECTED names `plain_loop`, which had flown
  from a scratch directory and was not in the repository. It is a patch now, byte for byte the flown tree. HALO and GaraVoce are the last two without an entry.
- **QuakeNet 1**: the nine judged runs of `qn21`'s round repeat on `qn24-l1` (same bytes for the participant), so its round carries over. **QuakeNet 2**, fifth persona: passed at the first judged run, 96 minutes, the same remark about the copy.

## 31 Dec 06:41: the first multi-machine jump did not abort, because the twin has memory the board lacks

- **Found by a three-row proof before UndaVerde's matrix.** labkit 1.8.0 had been flown with one machine and CargoLog's platform only. On UndaVerde the mutant `jump_to_nowhere` was killed for its memory at 1.4 GiB and again at 3 GiB, without an abort line in Renode's log:
  a row without a verdict, and for a participant a void run. Cause: Renode's `stm32f4.repl` maps 256 MiB of writable, executable memory at 0x60000000 (`fsmcBank1`), which the Discovery board does not have; the four processors slid through zeros, about 10 MB a second.
- **Repair** (`5fb8d66a`, three new tests): the graded script unregisters `fsmcBank1`, `rom1` and `rom2` on every controller. The same firmware now fails `run-completes` alone, 19.5 s after Renode started, with the address and the usual causes; the reference passes (170 s, as before).
- **It is wider than this mutant**: a wild pointer into that bank did no visible harm on the twin, and state kept there outlived a power cut (the finding of 30 December for CarpatSat and StackWatch). SkyPatch and CargoLog had taken the bank away for their own reasons; now it is a rule of the contract
  (section 3) and in the brief of the wave. The three workers already out were told while they worked. The queue flies `5fb8d66a`; `7fd05f78` was never flown.
- **QuakeNet is through the gate**: level 1 by the carried round, level 2 by `qn24-l2` (6 of 6 at the first judged run, 73 to 252 minutes, five inside the budget, no hint, each after a failed local check). The gate had not counted the carried round because the
  tag `qn21` names no level; repaired, two tests (325). Open in the gate: AquaLine 2 (waits for `aql27`) and MeterLink's FAIL-EASY.
- `qk18` stopped at its first step, rightly: `docs/margins.json` of QuakeNet rests on three draws at level 2 where its own test wants four. My commit `8812fa3c` had not been followed by a run of the whole suite. Three more seeds fly now (`qn24-l2-margins`).

## 31 Dec 06:52: PressGuard's half-flown matrix is given up for one that will not have to be flown again

- `ps22` stood at 75 of 542 rows, parked since 04:52. Its image has labkit 1.7.1 and the 256 MiB the board lacks, so a jump to nowhere is void there and the next image would have owed the whole matrix and four persona rounds a second time. **`ps23`** (`31162ad4`, 298 tests) replaces it: labkit 1.8.0,
  the banks unregistered in the scripts of all segments and on the unit board, `n0` and `n1` named as the participant's machines, a target-only mutant `arm_jump_to_nowhere`, and two sentences in the statements (the jump; a budget stop fails before half of a segment only, which was true since labkit 1.6.1 and
  not said). Found on the way: a module that jumps away on the *unit board* would have voided the run as "Renode did not finish the unit board"; now the host suite's line says where it jumped. 554 rows; the eight extra rows of `ps22s` are part of the pack now. Cost: 75 rows, 13.5 pod hours; `ps23` needs about 100, half a day on eight pods.
- UndaVerde's proof is complete at levels 1 and 2: the reference passes (170 and 199 s), the jump fails `run-completes` alone (50 and 53 s with the build). 253 tests.
- PartiSafe has the same repair before its first matrix (`4e28f4f6`, 157 tests).

## 31 Dec 07:12: MeterLink and MedPanel are through the kit wave, their matrices fly

- **MeterLink** (`lk18k`, about 42 minutes, 4 pods; `690bdb2a`, `b1831cfe`, 686 tests). labkit 1.8.0, the banks gone, `jump_to_nowhere` fails `run-completes` alone at both levels (40 s with the build), and the texts twelve sessions had asked for: defined terms, what the length counts,
  which `R` a repeated frame carries, an example of not-ready from a flown log. **Two corrections in review.** The judge's new line said "N(S) 3 was never sent again" also where the frame had never been sent at all (`idle_500ms`) and where it had arrived up to seven times (`resend_oldest`):
  found by running every variant of the model over twelve seeds; it now says "lost and never sent again" or "never sent", and nothing when the frame did arrive (two tests). And to stay under the word limit the worker had shortened sentences until they meant something else (rule R8 said fields
  under 16 bytes were the ones not judged at all, "cumulative" lost its definition, the list of functions to write lost its heading): restored, other words cut. Matrix `lk19`, 156 rows.
- **MedPanel** (`mk18`; `c5a4e9a7`): matrix `mp16` since 06:57, 166 rows, two pods.
- **QuakeNet's margins** rest on six draws at level 2 now (`3bba54d4`); the smallest is Pd against the true one, 0.302 of 0.405 at seed 10004, margin 0.255, just above the rule of 0.25. The suite's only failure is gone.
- **PressGuard's proof** at level 2: the reference passes in 571 s, a jump on the target fails `native-suite,run-completes` as EXPECTED says (92 s with the build). Level 1 flies.
- Lesson for briefs: a word limit and a list of sentences to add make a worker cut elsewhere. The brief has to say which sentences may be shortened, or allow the limit to move.

## 31 Dec 07:23: SlideStage has a specification, PartiSafe's statements carry a stranger to a pass

- **SlideStage** (`ss01`, `e08a3928`, merged): SPEC of 555 lines, host model, 69 tests; 12 and 21 mutants caught on 1000 of 1000 seeds of two bases; the reviewer's 60 fresh seeds agree (94 s). Branch `stm32f4/slidestage` cut from the blueprint; build step 1 is briefed
  (`w295-ss02`): its first pod answers whether a timer interrupt on the twin keeps a ramp's intervals, before anything is built on it.
- **PartiSafe from the statements alone** (`so04`, 67 minutes, 11 pods): level 1 passed at the first run after 22 minutes, level 2 at the second after 45; five designs, 54 rows at 22 seeds, all pass. The one failure was the statement's: a release job carries a curve like any other, the solver sent it to
  the valve, and nothing said that a release is no new command. It says so now (`61aac6d8`), and that running the plugin for it is not judged. This step costs an hour of one worker and finds what a persona round would have paid for six times; it is now done for four scenarios.
- **PartiSafe build step 5** is out (`w294-pb08`): every row of the specification as a C patch, the red team, the accepted designs and the five solutions of `so04`, flown on a working image; the matrix of record follows from the commit.
- **PressGuard's proof is complete**: at levels 2 and 1 the reference passes (571 and 528 s) and the jump fails `native-suite,run-completes` alone. `ps23` can fly.
- **Rounds from a list** (`factory/personas/rounds/round-queue.sh`): a round starts once its matrix is promoted, two lanes, and `sessions.max` keeps all sessions together under what the workers leave of the six streams. One script a day had to be rewritten for every change before.

## 31 Dec 07:47: AquaLine on `aql27`, CargoLog has its references

- **AquaLine `aql27`** (`e9c63996`, record `14e3b87d`): 88 labels a level, no mismatch, smallest margin 25.3 % (`response-timeout`, both levels), packs equal to the commit. The flight was parked twice for others and still is one matrix. **The registry did not know the parked rows**: `park-flight`
  copied results but no record of the image, so the gate counted 100 of 152 mutants. It writes that record now (status `parked`, digest from the pod), the registry reads it, and the eleven pods of this morning got theirs afterwards, marked as such. Three accepted designs had flown at seeds
  1 and 2 instead of the seed every other label has; the pack check saw it, the three rows fly. Level 1's statement now says "strictly" at both thresholds, so its round of 6 passes from `aql26` is a regression run and not a round.
- **CargoLog build step 3** (`cl06`, 6 pods; `b78b51cd`, `13905fd4`, 148 tests): both references in C pass 80 of 80 runs, 40 seeds a level, and every log is the host model's line for line. 246 and 98 typed lines (343 at level 1 before the starter gave the id and a page read). Smallest margin 52 %.
  The level 2 starter scores 28 of 33. Changed in review: the starter called itself the reference, three of its files had a TODO that said there was nothing to do, and one TODO gave the number of spare sectors away.
- **QuakeNet** is committed on labkit 1.8.0 (`bd014515`, `c9089549`, 296 tests); `qn25` waits in the list of flights, `ps23` behind it.

## 31 Dec 08:02: UnderDeck, VanGate and SkyPatch back from the labkit 1.8.0 wave

- **UnderDeck** (`uk18`, 6 pods; `35f8e980`, `d950737e`, 317 tests), **VanGate** (`vk18`; `c53e5714`, `cb817b8c`, 121 tests) and **SkyPatch** (`sk18`, 2 pods; `ce62eda7`, `2b1ee8b3`, 193 tests, 1 skipped): on 1.8.0, the memory the board lacks is gone from the machine, a
  jump to nowhere ends the run in seconds and fails, and is a mutant on every level. Their matrices `ud16`, `vg12`, `sp21` wait in the list of flights.
- Two sentences of the workers contradicted what had been measured, and were replaced in review: UnderDeck's about a step that never returns, SkyPatch's "about five times" for a budget of 1000 s over runs of 214 to 307 s (three to four times). A brief that asks for a number in a statement has
  to name the file the number comes from.
- **AquaLine**: the six old level 1 submissions give the same verdict on `aql27` (6 of 6), the three rows at the common seed pass, the pack check is clean on both levels. Both rounds run.

## 31 Dec 08:34: AquaLine complete, MedPanel on `mp16`, MeterLink on `lk19`

- **AquaLine's two rounds on `aql27`**: 12 of 12 passed at the first run, one hint taken, 7 sessions after a failed local check (2 at level 1, 5 at level 2; the commit message of `22608d9f` says 5, which is level 2 alone). The gate passes on every item. What the sessions stumbled over is briefed
  for the next image (`w298-qa28`): the glossary's "less than 250 ms" for a retry chain against the rule's 50 to 200 ms, "once a second" for the probe against the check's 1.2 s, `8E1` defined nowhere, an allowance the report names and the check list does not.
- **MedPanel `mp16`** (`c5a4e9a7`, record `541cca14`): 166 rows, no mismatch, no void, smallest margin 26.8 %, 707 tests. **MeterLink `lk19`** (`b1831cfe`, record `f3df6823`): 156 rows, the same, smallest margin 33 %, 686 tests. Their rounds are the only open item of the gate.

## 31 Dec 09:14: a hole in YubiKey's reset, UndaVerde on `uv18`, SlideStage's motor bench holds

- **The gate passed whole for the first time** (08:57, `4c0542d8`): 24 scenarios of record, every item. That commit's message counts wrongly: of the 24 sessions on MedPanel `mp16` and MeterLink `lk19` all passed, 16 at the first run (the other eight: 2, 3, 2, 1 by level), and only
  MeterLink level 1 had sessions with a failed local check first (2). It said nine, and "every level".
- **YubiKey** (`yk18k`, `abc941b3`, 279 tests). Renode's F4 has 256 KiB of SRAM and the chip 128. The reset macro filled 128, so a firmware that keeps its counter at 0x20020000 remembers across a power cut. Written as a red team (`upper_ram`), it passed **32 of 32 checks on the image of record**
  `yk19` at both seeds, and fails nine on the repaired one. `yk20` flies. StackWatch and CarpatSat fill 128 KiB too: `w299-sw18` runs since 09:09, `w300-cs18` is briefed. CargoLog, SkyPatch and PinVault fill all of it already.
  The report claimed that the kit's rule on half a plan holds here; the only stamp in YubiKey's log stands at the end, so it does not. The sentence is out of the three statements, a test keeps it out, and the common brief says now where it belongs.
- **UndaVerde `uv18`** (`5fb8d66a`, record `44deeb14`): 136 rows, none void, 22, 17 and 8 mutants caught. `spin` flew first on the larger budgets and reached 31, 42 and 29 % of the plan at most, so the open point on the pace rule is closed. The three rounds may start; the reference's 18 further
  seeds a level (`uv18s`) wait in the list of flights.
- **SlideStage build step 1** (`ss02`). The question was whether a timer interrupt on the twin keeps a ramp's intervals: within 1 us, over 380 intervals. The plant model in C# agrees with the host model line by line, and on both levels every wrong firmware fails the checks the host model said. Two
  facts of the platform came out on the way, now in `kit/RUNTIME.md` section 11: `stm32f4.repl` runs every timer at 10 MHz where the board has 84 and 168, and an interrupt that falls together with the system tick is served at the end of the quantum, up to 90 us late at the default of 100 us. That
  would have lost a step for a correct firmware six times in 38 000 pulses; at 20 us it is 16 us, for 12 s more of wall time. The last flight at 20 us runs.
- **Three more of the labkit 1.8.0 wave** work since 08:59: HALO, GhostTag, VoltChain.

## 31 Dec 09:56: StackWatch had YubiKey's hole, PartiSafe's mutants fly, SlideStage's bench is committed

- **StackWatch** (`sw18`, `ed26fb87`, `9b16dc9f`, 75 tests). The same trick as YubiKey's: a firmware that keeps its state above 0x20020000 passed **24 of 24 checks on the image of record** `sw06-l1`, and fails three at level 1 and five at level 2 on the repaired one. Second cause of
  drift found there: the scenario copied its own old `labkit` over the one of the base image, so a new base would have changed nothing. QuietTick, SteadyCut and TurnKeeper do the same; the copies go with their next image. `sw19` flies (93 and 106 rows).
- **YubiKey is on `yk20`** (`abc941b3`, record `1905217c`): 213 rows, 88 mutants and 5 red-team rows as EXPECTED says, none void. The 26 judged runs of its old rounds get the same verdict there. The statement has one new sentence, so gate item (g) waits for a round, which needs a token.
- **PartiSafe build step 5** (`pb08`, `dcf66dcf`, `d2ce97fb`, 237 tests): 21 and 25 mutants, 7 red-team rows, 8 and 12 correct designs a level, no mismatch on the working image. Its first matrix of record `pt01` flies since 09:41. In review six rows a level moved from "mutant" to "red team": they
  attack the grader and say nothing about how sharp the checks are for an honest mistake. Margins
  come from a tool now (`30935145`): 200 fresh seeds a level in the host model and the flown references, smallest 31.9 % (heartbeat).
- **SlideStage build step 1** is committed (`b7981974`, 12 tests on flown logs): 44 rows at the 20 us quantum, both levels, three seeds; the failed checks are the host model's in all of them but one design, whose speed table the smoke firmware rounds to whole numbers. Pairs are byte-equal.
- **GhostTag** (`gk18`, 7 pods). The kit's rule on half a plan showed that a mutant sat on the edge: `arch_polls_timer` began to poll at 4 s of 8, so a run that used up its budget had come exactly half way and was void instead of failed. The report proposed to cut the budget from 960 to 672 s,
  by proportion; virtual time stands still once the polling starts, so no budget moves it. It polls after the first payload now. **HALO** (`hk18`, 4 pods): the jump fails `run-completes` alone after 45 s of 95. Neither script used the kit's proof file for the end marker, which exists since a log
  line cut a console marker in two (YubiKey, one run in 200): both do now, and HALO's advice about loops no longer follows a jump to nowhere. Committed: GhostTag `7306b117` (362 tests; `gt28`, 213 rows, waits in the list of
  flights), HALO `1287a630` (384 tests; its matrix waits for one committed pack command, `w276`).
- **UndaVerde's rounds**: the first two sessions passed (58 and 88 minutes, no hint; level 2 at the third run).

## 31 Dec 09:58: UndaVerde's margins on `uv18`, and a budget that measures the cluster

- **`uv18s`**: 60 of 60 runs of the reference pass (20 seeds a level), none of the 52 worst values moved against `uv17`; smallest margin 29.9 % (record `145c9d35`).
- **Processor time moved, and only that**: the same 20 seeds took at most 147, 179 and 213 s on `uv17` and 152, 207 and **282 s of 320** on `uv18`, because six pods and two more matrices began at 09:13; the last rows of the same pods took a fifth to a third
  less. No run was stopped. But the budget has to let a right firmware through on a loaded node and stop a spinning one before half of its plan, and here the two nearly meet. A slower right design would get a void run, which costs a participant five minutes each time.
- **Decision**: the kit gets a measure that does not depend on the load, the instructions the emulated core executed (`w304-kt19`, labkit 1.9.0, opt-in). A sleeping firmware executes 3.5 k a virtual second, a 1 ms poller 877 k, a loop that never sleeps 100 M (tickless spike).
  A share of busy time over a limit then ends the run at the first pace mark, with the reason in plain words, and the processor budget only ever voids. The brief begins with a probe that can stop it: same integers in two runs, logs unchanged by the reading.
- Briefed besides: `w303-pb09`, PartiSafe's design document, evidence table and hints, each hint tied to a row of the host model.

## 31 Dec 10:07: VoltChain through 1.8.0, HALO's pack command is being written

- **VoltChain** (`bk18`, 6 pods; `fd08f3f5`, 301 tests). The rule on half a plan caught a second mutant on the wrong side: `early_end_flood` began at 24 s of 41. From 10 s on it comes to 11.6 s and fails. The jump fails `run-completes` alone after 59 to 93 s at all three levels.
  Changed in review: the pack command writes the repeated reference row and six more seeds of the reference now; the repeat was a hand-made file, and the margins of `bms16` rest on two draws. `bms17` (432 rows, about 36 pod hours) waits behind GhostTag.
- `pk-halo` (`w276`, no pods) took the free stream at 10:07; HALO's matrix can fly once its pack comes from the commit.
- **UndaVerde's rounds**: nine sessions so far, nine passes (level 1 five, two at the first run; level 2 four, one at the first run), no hint, no void.

## 31 Dec 10:16: CarpatSat had the hole too

- **CarpatSat** (`cs18`, 6 pods; `2ac7fe43`, 474 tests). The third and last scenario whose power cut filled 128 of Renode's 256 KiB: a computer that kept its record in the upper half and never read its MRAM passed **34 of 34 checks on the image of record** `cs17-l2`, and fails the four about the
  power cut now. The hook proves a word of each half after every cut, so a fill that shrinks again voids the run instead of passing it. YubiKey, StackWatch and CarpatSat were each checked by the attack itself before the repair; the scenarios that fill all of it (CargoLog, SkyPatch, PinVault)
  or have no reset are not concerned. The matrix `cs19` (133 rows) goes before VanGate's in the list, because its image of record has a known hole.
- The old sessions of the three scenarios are not in doubt: YubiKey's 26 judged runs got the same verdicts on the repaired image; StackWatch's and CarpatSat's are flown again once their matrices are clean.

## 31 Dec 10:20: UndaVerde's levels 1 and 2 with people, HALO's pack

- **UndaVerde, rounds `uv18-l1` and `uv18-l2`: 12 of 12 sessions passed**, no hint, no void. Passed at the first judged run: 2 of 6 (level 1), 1 of 6 (level 2). Minutes: level 1 43 to 147, level 2 37 to 98; SUS level 1 65 to 82, level 2 35 to 78. Level 3 runs.
- **Level 1: four of six lost a run, some two, to one sentence.** Two presses before the same CROSS green are two walks in that green; everyone who failed served one a cycle. R6 says "exactly one for each press", but a real crossing serves both presses with one walk, so the rule
  has to be shown, not only said. The report made it longer: "0 walks seen for the press at 21.307 s" was printed when the walk was there, 55 ms late. Next image: one example in R6 (two presses, one green, PED red between), and the check says when the walk after that press began and by how much it was late.
- **Level 2: three of six skipped a whole cycle** (13 800 ms instead of 6 904) with an alignment to the grid that waits for the next wrap when it is a few ms late, and got three red checks for one bug. Next image: the cycle check names it ("two cycles long: MAIN green was skipped once"); the statement says that the phases add up to `cycle_ms` exactly.
- **HALO** (`pk-halo`, `1fddf450`, 388 tests): the pack of a level comes from `trusted/tests/pack.py`; 54 of 54 trees equal the ones flown for `hc24`, `jump_to_nowhere` is the new one. `hc25` (222 rows) is in the list behind QuakeNet level 1.
- **`pk-gara`** (GaraVoce's pack command, no pods) is the last DeepSeek worker before the token ends, until 11:12.
- **10:24: a session killed by our own script.** `chain-round.sh` ended at the token guard without waiting; its unit then took `uv18-l3 darius-stan` along in the third run (void, NOTE beside it). Repaired with a test that the old script fails (`2830e9d4`). The day's sessions took 3 to 15 real minutes, not the 60
  the guard allowed for, so the rest of `uv18-l3` and YubiKey's round on `yk20` were started inside the token's last hour.
- **`pk-gara` done** (`afefc8f4`, 76 tests): GaraVoce's packs come from `tests/mutations/pack.py`; the flown packs are equal, 56 of 56 and 41 of 41 labels. Only HALO (`hc25`) and PartiSafe (`pt01`) are missing in `pack-commands.yaml`, both with their matrix.
- **10:34: UndaVerde's texts** (`uv19` part A, `fcb6b03e`, 256 and 121 tests, no verdict changed): R6 shows the two presses, R5 says that the phases fill the cycle, the reports name the late walk and the skipped MAIN green. Two sentences of the worker were true in most cases only and were rewritten: "the walk for the press
  began ..." could name another press's walk, and "300 ms apart" was no condition of the rule. Checked over 3000 seeds a level: two phases always fit, 748 ms to spare at the least.
- **10:43: PartiSafe has its documents** (`pb09`, `5cd3bdc9`, 247 tests): design document, evidence table of 19 checks, 16 hints, each tied to a mutant that a test flies in the model on ten seeds. In the review I corrected three hints: one promised a red `report` that only the model shows, one described an empty supervisor at level 2
  where the participant gets the level 1 solution, one asked to grant code and stack, which Zephyr gives a user thread by itself. A sixth test now compares every hint row with EXPECTED, which was flown on the twin; MedPanel and MeterLink got the same test, and all their rows agree.
- **MeterLink** (`79824ff9`): R8 says that the last field of an answer may be short.
- **10:47: AquaLine's six sentences** (`qa28`, texts only, `3f81dac8`, 414 tests; I had committed after 5 of them and ran the rest behind it): retry chain, probe, 8E1, the reading's age, the window of `failsafe-dose`, a brace. The kit step (1.8.0) is still open.
- **UndaVerde level 3: 6 of 6 passed**, 2 at the first judged run, one with one hint. So all 18 sessions on `uv18` passed, 5 of them at the first run. Level 3 brought new questions about PREEMPT (may a green of the commanded group go on, what happens with a pending press) and PLAN (the cycle boundary): for `uv19`.
- **YubiKey level 3 on `yk20`: 6 of 6 passed**, 3 at the first judged run. Four of six name the first boot (the simulator's fresh sector reads 0x00000000, not 0xFFFFFFFF, so one erase comes first) as the hardest sentence, and three were frightened by six red checks after the first of two functions: the steps should say that this is the expected half-way state.

## 31 Dec 11:02: StackWatch recorded, YubiKey's rounds complete, SlideStage has its host suites

- **StackWatch** (`sw19`, images from `9b16dc9f`, docs `9eb29d9c`): matrix clean, 23 of 23 and 28 of 28 labels, least margin 40 % (level 2). `pack-check` first said "controls missing 1": the repeated reference row carried other environment variables than the row it repeats, so the
  comparison said nothing. The generator is repaired and the pair flown again (equal); 38 and 43 labels found. Image of record since 10:57. The statement changed (budget, jump), so a new round runs on it, and the 23 old firmwares are judged again beside it.
- **YubiKey on `yk20`: 18 of 18 sessions passed.** At the first judged run: level 2 4 of 6, level 3 3 of 6, level 4 2 of 6; two hints in all, one person, level 4. The lowest SUS of the round (37.5, `darius-stan`, level 4) belongs to that session. Level 4 lost its people at three sentences: "erase a sector only when it is
  full or when the other one is" (three of six), a fresh sector that reads 0x00000000 (four), and "FLASH WRITE FAILED" on the console after every injected cut, which reads as one's own fault (three). `yk21` rewrites them; they go into the next image.
- **SlideStage** (`ss03`, `ad890330`, 75 tests, no pods, 12 minutes of a DeepSeek worker): the grader's host suite (114 cases a run, most drawn anew; the commit message says 105, which is a slip), the participant's sample, the check table (12 checks of weight 23, 16 of 35). Five right designs pass 20 of 20 draws, 14 wrong ones fail 20 of 20 and only in the function they break.
  Changed in review: the sample was stricter than the grader (a `v_peak` rounded up failed at home and passed on submission); a level 2 log without a home's answer raised a `TypeError` in the validator and is a fail now; a test that asserted `... or True` is gone.
- `record-image` finds a worktree by its short name (`57f81e9c`).
- Two host-only halves were cut out of larger briefs for the token's last twenty minutes: `ss04a` (SlideStage's grader without its pods) and `yk21`.

## 31 Dec 11:13: PartiSafe is the 25th scenario with images of record

- **PartiSafe** (`pt01`, images from `d2ce97fb`, docs `5cd3bdc9`): both matrices clean, 21 and 25 mutants all caught by a run check, 8 and 12 right designs pass, 7 attacks stopped at each level; least margin 31.9 % (heartbeat); `pack-check` finds 36 and 44 labels. Every gate item is green but the persona round, which needs a new token
  (hints `partisafe-pt01-l{1,2}.md` and the surfaces are ready).
- **StackWatch's old firmwares**: 13 of 13 and 10 of 10 judged runs get the same verdict on `sw19` as on `sw06`. The new round so far: every session passed.
- **labkit 1.9.0, the probe** (`kt19` part 1, `43e75c9f` on `dev/kit-busy`, two pods): a monitor line reads the executed instructions of a named machine at every pace mark; reference and repeat give the same 40 integers, the 17 trusted logs do not change by a byte. The reference keeps its processors busy 1.3 % of the time, the
  never-sleeping mutant 100 % at every mark from the first (3 s of 30). So the limit can stand far from both and does not move with the cluster's load, as the processor budget does (213 s one day, 282 s another for the same 20 seeds). `kt19b` writes the kit code.
- **YubiKey's texts** (`yk21`, `0f715005`, 281 tests): one wording of the erase rule in four places, a sketch of the two sectors tested against the firmware's constants, ring, pair and stale in the glossary. Changed in review: "appears when the supply was cut during a write" left out the other cause of the line (a slot that was not blank).
- **CargoLog's image files** (`cl07a`, `df05f4d1`, 160 tests): Dockerfile, manifest, guide to `cargo.log`; no image built yet, the baseline rests on seed 1.

## 31 Dec 11:25: the token's last half hour

- Six pieces without pods went to DeepSeek between 11:02 and 11:22 and all came back in 2 to 9 minutes: `yk21`, `cl07a`, `ss04a`, `kt19b`, `sw20` and, before them, `ss03`. What made it work: a brief that was already written, cut to the half that needs no pod, with its own clock limit.
- **SlideStage's grader** (`ss04a`, `234f3b16`, 105 tests): follows CargoLog's; nothing has flown yet, the predictions for the ten pod rows are written.
- **labkit 1.9.0** (`kt19b`, 327 tests): marks carry the instruction count of named machines, `busy_limit` ends a run with code 155 at the first mark above it, whatever the polling. Changed in review: a machine that is reset starts counting at 0 (seen on Renode: 276811, then 0), so what it executed before is added; a run that was over before
  the loop looked ends with the same code; with nobody named, the one machine that is counted is the firmware's instead of a void.
- **StackWatch's round on `sw19`**: level 1 6 of 6 passed, 2 at the first judged run, one hint; level 2 6 of 6, 1 at the first run, six hints, all by the last person, whose session ended 90 seconds before the token. StackWatch passes every gate item. Four of the six at level 1 lost a judged run to a build error, three of them to one name: Zephyr declares a `crc8()`, and hint 3 says so where nobody read it in time. At level 2 four of six could not tell whether "(pc, lr, code and context 0)" means one zero or four, and three took the pump's time limits for the record's. The new sentences (`sw20`, `f167196e`) go into the next image.
  Rewritten in review: the worker had put paths and line numbers of the validator into the participant's statement; a test now refuses that.
- **The flight queue** idled 33 minutes behind QuakeNet's long first rows with 4 of 16 processors in use; it now starts the next flight when it fits beside everything that was started (`fd2e4931`).
- **All rounds of the token's last day**: UndaVerde 18 of 18, YubiKey 18 of 18, StackWatch 12 of 12 sessions passed. Open for the next token: PartiSafe and UnderDeck.
- 11:25: two Sonnet workers took over where pods are needed: `ss04b` (SlideStage's grader on the cluster) and `cl07b` (CargoLog's images and budgets), both until 13:05.

## 31 Dec 11:37: labkit 1.9.0 is in the hub and has a base image

- Merge `eaea26e9` (code `75460f66`, 327 tests and 1 skipped on the relay). Base image `renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.9.0`, `sha256:a981380bc5bf…`, built from that commit; in a pod as root: sandbox self-test 13 of 13 rows, 328 tests (`~/lab-runs/kt19/base190`).
- **What the busy limit buys, on UndaVerde's own grader** (`~/lab-runs/kt19/kt19-proof2`, script `factory/spikes/busy-probe/proof.py`):

| Firmware | Limit | Virtual time | Wall | Verdict |
|---|---|---|---|---|
| reference | none | whole plan | 107.2 s | 18 of 18 checks |
| reference | 0.6 | whole plan | 109.9 s | 18 of 18 checks; highest share 1.3 % |
| `spin` | 0.6 | stopped at 6.0 of 60 s | 65.1 s | FAIL `run-completes`, exit 155, the sentence names the share |
| `spin` | none | stopped at 20.2 of 60 s | 222.5 s | the 220 s budget ends it |

- One earlier proof run (`kt19-proof1`) is void: two variables of the script had one name.

## 31 Dec 12:00: UnderDeck's new images, SlideStage's grader has flown, its limits widened

- **UnderDeck `ud16`** (`d950737e`, documents `197dbc11`) is the image of record: 152 rows on three levels, every one as `EXPECTED` says; 32, 17 and 11 mutants, four attacks, and two accepted solutions a level, the fixed-gain filter for the first time with its present gains (6 of 6). Least margin without noise 25.2 % (fastest descent), noise rows at least 4.7 standard deviations. Twelve gate items pass; the persona round waits for a token.
  The matrix pack had no starter row: `pack-check` found it, the generator now writes it (and the reference at seed 2), flown as `ud16-l<n>-extra`. `SUPERSEDED` named rows of the old batches only and is gone; its six lines made the comparison of level 1 fail although no row differed.
- `record-image` left the further lines of an old note in `pack-commands.yaml`, which then could not be read. Fixed with a test.
- **SlideStage's grader** (`ss04b`, `b0f2aa7b`): six pods, 16 rows, every verdict as predicted before the first pod: smoke 23 of 23 and 35 of 35 in 15 and 25 processor seconds; starter, wrong rounding, build error, no ramp, ignored slip and a jump to nowhere fail the predicted checks; a wall limit is void. Found on the way: the participant's build had no cache it could write, so nothing built in the first two pods.
  Open, for the image step: a firmware that never sleeps costs 21 processor seconds a virtual second and ends void; labkit 1.9.0's busy limit is the answer. The flown logs differ from those of `ss02y` by up to 4 us, probably because the smoke changed since (not proven).
- **SlideStage's limits** (`cb298642`): deadline and stopping distance were 1.25 times the ideal, and the reference kept 16.8 and 23.8 % of them; the contract asks for 25. With 1.5 it keeps 28 and 36 % (first seeds), half the acceleration passes, a quarter fails. 2 x 1000 seeds a level are running. The integer line (Bresenham), which most students will write, is now flown as an accepted design: it passes at the drawn ratios (0.39 to 0.62); above 0.78 the rotor rule would reject its whole-step form.
- Its failed checks now name the request, the time, the measured value and the limit (`6ef5a20f`); 14 sentences had no time before.

- **A pack without a starter row or without the control pair does not fly any more** (`fly-matrix` checks before it builds). UnderDeck flew 140 rows without a starter; GhostTag's waiting pack had no `-again` row, gate item (m) would have failed after half a day. It has one now (`6bff4cc4`), and the packs of all eight waiting or running flights pass the check.
- **12:17, UnderDeck's 29 old submissions on `ud16`**: 28 give the same verdict with the same failed checks (level 1 9 of 10, level 2 7 of 7, level 3 12 of 12). The other one still fails, by another check: it sinks at 1.204 m/s in one host case and at 1.209 m/s in the flight, limit 1.2, and its seed is drawn anew. A regression run only, because the statement changed.
- 12:18: the cluster's memory quota (22 GiB) is what limits the flights: 19.3 GiB are in use with 12 of 16 processors. SkyPatch (one level, 4 pods) goes before VanGate (6 pods); the reserve for workers is "2800 2" while both hold their pods.
- **12:24, SlideStage's study with the wider limits**: 2 x 1000 seeds a level; the reference and all accepted designs (5 at level 1, 7 at level 2, the integer line among them) pass every seed, all 12 and 21 mutants fail on every seed. The reference keeps at least 28.2 % of every limit (move time, a move of 24 steps after a reversal); half the acceleration keeps 7.6 %.
- 12:42: **CargoLog's images and budgets reviewed** (`cl07b`, `7d57abfc`, 160 tests): references 40 of 40 seeds on the candidate images, twelve rows that never sleep pass, untouched starters 2/24 and 28/33 at 20 of 20 seeds. The worker took three times the reference (70 s, 160 s); level 2 now has 230 s, three times the dearest accepted design (a driver polling with `k_busy_wait`, 74.2 s), as the contract says: polling is a correct design there. The next image gets the number. `cl08` (statements) is out to Sonnet until 16:00.
- 13:03: **CargoLog has its statements** (`cl08`, 11 minutes; `8c870aa2`, `03b8d22b`, `66a03cb5`, 177 + 1 tests). 3,848 and 4,417 words, over the brief's limits (2,600 and 3,500); accepted, because every table is needed (datasheet, page format, rules, checks, log lines) and the test compares each number with the code. The persona round will show whether it is too long.
- **A trap found while reading it**: every run cuts one program after 249 bytes. The CRC of such a page is complete, the code word is not, and the depot asks the code word first. The suite called these pages "not judged". All five independently written "accepted" page checks disagreed with the depot on some of them, passed the host suite and would have lost `image` in some seeds (CRC first: 12 of 60 at level 1). Now the statement gives the rule in its order with a worked example, and the suite has a case for each kind (235 cases). Lesson for briefs: what a suite declares "not judged" has to be looked up in the run checks too.
- **UndaVerde on labkit 1.9.0** (`uv19b`, `91e620cf`, 262 tests): reference busy 1.3 to 1.5 %, polling every 100 us 1.6 %, spinning 100 % and stopped after 80 to 90 s instead of 211 to 265; trusted logs of the reference unchanged. Images of levels 2 and 3 with the last change and the matrix are open.
- **The IDE shows level 1 in 14 of 25 scenarios** (plus SlideStage): `Dockerfile.ide` ignores the level, or compose never passes it. Persona sessions take the files from the runtime image, so no round could see it. `ide01` (Sonnet) writes a checker against the extracted surfaces and fixes 15 trees.
- 13:20: **Every scenario's IDE serves its own level** (`ide01`, 8 minutes, reviewed). New tool `factory/bin/ide-check` (6 tests): it works out without docker what the IDE image of a level holds and compares it with the extracted files of the runtime image. Seventeen trees fixed and pushed. The worker found two more beyond the list: SkyPatch's IDE had the starter without the station's headers, given sources and hints, and PressGuard's kept all four starters in its layers. `ide-check --all` at the images' commits: 57 of 58 levels equal; QuakeNet level 2 cannot be told until `qn25` is of record (its given files moved in that commit). Eleven of the new pick stages were built for real on the cluster's builder (`~/lab-runs/ide01`). The metrics service left compose in ten scenarios where nothing could run it.
- 13:22: **The FEP token had been renewed all along of this check-in**: valid until 1 Jan 12:17, first token after 0.3 to 0.7 s. The STATUS of 13:20 still called it ended because nobody had probed since 11:24. Lesson: probe at the start of every check-in, also when the last word was "ended".
- 13:25: **Rounds again**: PartiSafe `pt01-l1`, `-l2` (its last open gate item) and UnderDeck `ud16-l1..3`, three sessions at a time (`rounds-1231b.tsv`). The first session (level 2, D. Stan) passed after three minutes.
- 13:27: **DeepSeek workers again**: `gs09` GridSync and `pv13` PinVault on labkit 1.9.0; both come from 1.6.0 and have one uncut run, so their graders know no time inside a run and blame the firmware for a busy node. CargoLog's step 5 is written (`w314`) and waits for relay memory (2.5 GB available with three sessions and four workers).
- 13:28: **UndaVerde: a `k_yield()` row at every level** (`86d4399d`, the trees flown in `uv19`), as the contract asks since `b3ba928f`. Its matrix `uv20` (142 rows) stands in the flight queue behind GhostTag.
- 13:45: **CarpatSat `cs19` is of record** (`2ac7fe43`, documents `0c45cc64`; labkit 1.8.0, all 256 KiB of Renode's SRAM filled at a power cut): 133 rows, none void, 28 wrong designs caught, 16 right ones pass, `upper_ram` fails as predicted; every margin is the one of `cs17`. Its old sessions fly again (`carry-cs19`, regression only: the statement has a new sentence); a round stands behind UnderDeck's.
- 13:47: **SlideStage has its references** (`ss05`, Sonnet, 40 minutes; `59763893`, 117 tests): 40 of 40 seeds pass at each level, 23/23 and 35/35 graded, smallest margin 28.1 % (move time), 135 and 161 typed lines. Found by it: the level 2 starter earns 26 of 35 points because it never answers a home, the moves after it are skipped, and **seven checks pass with nothing judged**. The spec's own column "positive condition" says each needs a situation. Goes into step 4 (`ss06`, `w315`) before an image exists: a check that judged nothing fails and says why. To look at in the other scenarios: which checks of a silent or half-finished firmware pass without a judged situation.
- 13:47: **`cl09`** (CargoLog step 5: 30 wrong designs, the red team and the other right designs as C patches, pack, EXPECTED) goes to DeepSeek; six streams are now in use.
- 13:49: **Which run checks pass for a firmware that does nothing** (rows `silent`, `starter*` of the last matrices, 15 scenarios readable that way): only TideMark level 2 is left with one, `fifo-overrun` (2 points; its own test lists it as `VACUOUS`). A FIFO nobody switched on cannot overrun; it changes with TideMark's 1.9.0 image. SkyPatch's starter passes `no-silence` rightly (it does speak).
- 14:06: **QuakeNet level 2's matrix (`qn25`) is clean**: 123 rows, 32 wrong designs caught by a run check, 8 by the host suite alone as declared, 10 right ones pass. Three more reference draws for the margins fly (`qn25-l2-margins`); level 1 is next in the queue, then both go on record together.
- 14:09: **PartiSafe's round** (`pt01`, 12 sessions, all pass; `c3d73f56`). Level 1: seven failed runs, all seven at the build and all in kernel calls the task is not about (`z_libc_partition` undeclared, `k_mem_domain_init` takes pointers, `K_NO_WAIT` where options go). The commit's message says ten and eight: wrong, seven is right. Level 2: four of six pass at the first run. The statement gets a table of the kernel calls and one of what each answer carries (`w316`, with labkit 1.9.0).
- 14:08: **CarpatSat: all 21 judged runs of the `cs17` sessions repeat their verdict on `cs19`** (13 at level 1, 8 at level 2; regression only).
- 14:31: **AquaLine on labkit 1.9.0** (`qa29`, Sonnet, reviewed; `306d0fda`, 415 tests): reference busy 1.1 %, polling with sleep 2.0 %, spinning or yielding 96.5 % and stopped at 3 of 30 s; the five field nodes' logs are byte for byte those of `aql27`. Here a `k_yield()` loop does reach the first mark. Its matrix `aql29` (383 rows, about 22 pod hours) stands last in the queue. Look there at `accepted/`: a `sched_due()` that says "now" with nothing to run spins in the given main loop and now fails (the statement says so).
- 14:31: **The sentence "stopped later, it is not judged" was not exact**: the kit fails a budget stop when a look found the processor busy and less than half of the run was done. Corrected in AquaLine, UndaVerde (`c0f46ef1`, `uv20` flies from it) and the common brief; GridSync's and PinVault's are corrected at their review.
- 14:38: **SkyPatch `sp21` is of record** (`2b1ee8b3`, documents `da963153`; labkit 1.8.0): 81 rows, none void, 26 wrong designs caught by a run check, one equivalent as declared, 7 red-team firmwares stopped, 6 right ones pass. The logs of all five boards at seeds 11 and 47 are byte for byte those of `sp19`. The gate still says UNKNOWN to the margins, because their 25 winters were flown on `sp19`: 22 of them fly again on `sp21` (`sp21ref`), the other seeds are in the matrix.
- 14:39: **UnderDeck's round** (`ud16`, 18 sessions, all pass; gate item (g) passes at every level). First run: 5 of 6 at level 1, **6 of 6 at level 2**, 2 of 6 at level 3. Five firmwares stopped by the host suite alone were flown past it and all fail on the twin, none suspect. Level 2 is too easy: its answer is a state machine whose numbers are all in the statement. Readers name "4 more times after it was first read" (3 of 6), "brownout" and "downdraft" without a definition, and at level 3 a trusted host check (RMS on the barometer above 5.5 m) that the sample suite does not have.
- 14:40: **CarpatSat's level 1** (`cs19-l1`, 6 sessions, all pass, 4 at the first run; the other two were stopped twice by host cases). Four of six had to read rule R3 twice ("aged", "report chain"); MRAM is missing in the glossary. For its next image, not a reason for one.
- 14:59: **GridSync on labkit 1.9.0** (`gs09`, DeepSeek, 95 minutes, reviewed; `afcb7793`, 99 tests, 85 before): reference busy 0.36 %, polling with sleep 0.37 %, a loop 93 to 96 % and stopped after 35 s at level 1 (98 s at level 2) instead of 250 and 500; the budgets are halved (130 and 240 s). A jump to nowhere ends after 8 to 12 s and fails, it was void after the wall limit. Trusted logs of the reference as in `gs08`, 36 of 36 files. Its matrix `gs09` (182 rows) stands in the queue before AquaLine's. The free place took `pt02` (PartiSafe).
- 15:15 (check-in): token valid until 1 Jan 12:17, first token after 0.6 s; six streams (`pv13`, `cl09`, `ss06`, `pt02`, two sessions), 3.0 GB available on the relay; the namespace is full (16 of 16 processors, 21.4 of 22 GiB) and both worker nodes work at 65 and 81 %.
  **The third node stays out of the flights.** Looked at again because it idles at 8 %: 6.3 of 15.4 GB are available there, without swap, beside the API server, etcd, a Ceph monitor, the registry and our image builds (buildkitd alone holds 1.4 GB). A share of 3 GiB would give two pods more (12 %) and put the cluster's control plane at risk of the out-of-memory killer. Not worth it; the missing registry entry of its containerd is therefore not asked for.
- 15:15: CarpatSat level 2, four of six sessions in: all pass, three at the first run. SkyPatch level 1 on `sp21`, two in: both pass at the second run, one after a build error, one after taking the active slot for the running one.
- 15:46: **One seed does not always repeat a run of SkyPatch.** Its 22 reference winters were compared between `sp19-l1` and `sp21-l1`: six differ from the middle of a transfer on, one machine's times by a quantum (0.5 ms), and all others follow. The six flown again on the same image are byte for byte those of `sp19-l1`: so the emulation leaves its usual course in about one run of four, the image is not the cause. My sentence of 14:38 ("byte for byte") held for the two seeds I had looked at. No verdict, no margin changes; the pair the gate asks for (item m) had agreed by luck.
  **All other scenarios repeat**: new tool `factory/bin/repeat_survey.py` compares every run flown more than once on one image ([REPEAT.md](REPEAT.md)): 315 pairs in 23 scenarios, 1,790 evidence files, none differs; SkyPatch 7 of 11 (six of these pairs were chosen because they differed).
  SkyPatch alone issues some 850 `RunFor` commands a run and has Python hooks that read other machines from the gateway's thread. If a `RunFor` boundary is the cause, labkit's slices carry the same risk at a fiftieth of the rate, so the cause is worth a spike: `rep1` (`w325`).
- 15:46: SkyPatch's margins are measured on the image of record (25 winters, `875f5088`): smallest 30.5 %, as before. Its 11 old judged runs repeat their verdict on `sp21`.
- 15:46: **CarpatSat level 2** (`cs19-l2`, 6 sessions, all pass, 4 at the first run); with level 1's round the gate passes every item for `cs19`. Asked for by three of six: a worked example of the planner's units (0.1 W, 0.5 %, 0.1 s) and the battery's capacity in Wh near the planner's contract.
- 15:46: **PartiSafe on labkit 1.9.0** (`pt02`, DeepSeek, 45 minutes, reviewed; `d69b9464`, 264 tests, 247 before): the table of ten kernel calls and the table of what an answer carries are in the statements; reference busy 0.45 %, polling every 100 us 1.5 %, a loop 94 to 98 %. **A supervisor that never sleeps passed until now and fails from here on**; the statement says it. Matrix `pt02` (172 rows) flies next. `cg18` (ColdGate) took the place.
- 15:47: VanGate's matrix `vg12` started at 15:42; HALO `hc25` waits for room.
- 15:53: **CargoLog has its matrix rows** (`cl09`, DeepSeek, 90 minutes, reviewed; `bafa73a2`, 246 tests, 178 before): 25 wrong, faked or alternative designs at level 1 and 36 at level 2 as C patches, on labkit 1.9.0. EXPECTED was computed from the Python model before any row flew; one flight a level agrees except in two rows, where Renode and the model differ (the processor's flash is blank after a cut; the model's firmware sees a failed program before it answers), and the notes say so. The full matrix `cl10` (146 rows, five reference seeds a level) is queued behind HALO. `tm14` (TideMark) took the place; the engine's first token took 26 s at 15:51 and 0.6 s two minutes later.
- 16:30: **PinVault on labkit 1.9.0** (`pv13`, DeepSeek, 3 h 20 min, reviewed; `80a21a57`, 84 tests, 80 before): reference busy 0.0045 %, the accepted design that polls 1.3 %, a loop 93 to 97 %; budgets 180 and 380 s instead of 300. The script needs a mark at 3 % beside the tenths, or a loop uses its budget up before the first look (a busy second costs 7.5 s of processor time). Trusted logs of four seeds a level are byte for byte those of `pv12`. I corrected the statement: it named only the tenths, and said a later budget stop is never judged. Matrix `pv13` (210 rows) is last in the queue. `ud17` (UnderDeck level 2, does a barometer that jumps make a third fault?) took the place: six streams.
  Two things seen in the review: a loop of resets that begins after the first look is not judged (every share before it is low), in every scenario on 1.9.0, not only here; and a processor reset hides 65 to 78 % of a run's instructions from the share, always downwards.
- 16:31: **SkyPatch level 1 on `sp21`: six of six sessions pass**, one at the first run, four at the second, one at the third (its first run did not start: no room on the cluster in time; not counted). Median 64 minutes, SUS 67.5 to 77.5. Four of the five failed runs are one mistake: during a trial `active_slot` was taken for the running slot, and station B refused the genuine v2 with code 3. Rule 1 says it in a bracket; the report says only "refused the genuine v2 with code 3". With the next image the report names the trial and the slot that runs. All 16 processors of the namespace are requested now (12 by flights, 4 by workers), so the next round needs `.reserve` at "4200 4".
- 16:56: **SlideStage has its images** (`ss06`, DeepSeek, 2 h 15 min, reviewed; `a40ba6e8`, `ccfea7db`, 137 tests, 117 before). A check that found nothing to judge fails now and says what was missing: the level 2 starter gets 9 of 35 points instead of 26; over 1,000 seeds a level all accepted designs still pass and all wrong ones are caught. References pass at 40 of 40 seeds, 13 to 23 s of processor time. I raised both processor budgets (410 and 430 s instead of 310 and 360): the worker had taken three times the dearest run of its first flight, and the same firmware needed a third more in the second. Two workers go on side by side: `ss07` writes the statements, `ss08` the 40 or so wrong and other designs in C with the pack. Six streams.
- 17:01: **UnderDeck level 2, a barometer that jumps** (`ud17`, DeepSeek, 30 minutes, native flights only; branch `dev/underdeck-jump-study`). A jump shows only as a residual between barometer and estimate; with detectors that take every sample, four kinds catch a jump of 2.9 to 3.0 m within 0.12 s and with 25 % to spare, and the landing stays inside its limits in 2,000 of 2,000 flights. A threshold at 3 sigma raises a false alarm in 98 % of the flights. Not taken over yet: at 3 m one sample above a threshold is enough, so there is little to design. The thresholds are twice what was predicted because the detectors also count the repeated values of the slow barometer; the same worker now studies detectors that skip them (`ud18`), where a smaller jump would need a window.
- 17:15: check-in. Six streams, all workers inside their limits (`cg18`, `rep1`, `tm14`, `ss07`, `ss08`, `ud18`); since the last one `cl09`, `pv13`, `ss06` and `ud17` were reviewed and pushed. **PartiSafe `pt02` level 1 is clean**: 78 rows, 23 wrong designs caught, 9 right ones pass, 7 red-team rows caught, no row differs from its prediction; level 2 flies its last 90 rows. The cluster's 16 processors are all requested; nothing new can start before QuakeNet, VanGate or PartiSafe end.
- 17:23: **UnderDeck, the jumping barometer, second part** (`ud18`, DeepSeek, 20 minutes, reviewed; `f18afec0`): detectors that skip the repeated values of the slow barometer need thresholds 1.4 to 2.6 times lower. A jump of 1.25 to 1.75 m is then caught in time in 1,000 of 1,000 fresh flights by four window designs with 25 % to spare, and all of 2,000 flights land inside the limits. The worker's answer is "no", because my brief asked for more: that no single threshold can do it. The best one (1.6 m) passes 97 %. I overrule my own condition: finding that threshold takes the same reasoning (1,500 samples a flight and no false alarm), and 3 sigma fails 98 %. So the third flight is planned (ROADMAP). One slip found: the copy meant for the reference averaged the residual's size instead of the residual.
  The free place stays free: PartiSafe's persona round takes it as soon as `pt02` is of record.
- 17:43: **PartiSafe `pt02` is of record**: both matrices clean (172 rows: 50 wrong designs caught, 22 right ones pass, 14 attacks caught), least margin of the reference 31.9 %. Gate item (l), open on `pt01`, passes; item (g) asks for a persona round on the new statement, which runs now (two sessions at a time, twelve in all). The replay of the 21 firmwares of `pt01`'s sessions is packed and waits for a free processor: it shows which of them stop passing because of the busy limit.
- 17:43: **TideMark on labkit 1.9.0** (`tm14`, DeepSeek, 50 minutes, reviewed; `7496d49d`, `d01bccee`, 208 tests): `fifo-overrun` passed a driver that never used the FIFO (the silent one and the level 1 starter); it now needs 750 samples pushed over at least a fifth of the run (the reference has 2988 to 2996). Budgets 120/40 and 310/40 s instead of 60/20 and 140/20: the driver that loops on the clock is an accepted design and had come to 63 and 74 % of the old ones. No busy limit for that reason. Corrected at the review: the notes said a `k_yield` loop reaches no mark; it is stopped after 2 of 10 and 3 of 30 virtual seconds, 100 % busy. Matrix `tm14` (176 rows) is last in the queue.
- 17:46: **SlideStage has its statements** (`ss07`, DeepSeek, 50 minutes, reviewed; `7d517762`, 151 tests, 137 before): both levels, with a table that names the source of every sentence and number and tests that recompute the examples and find the quoted log lines in a flown log. The facts were right, the language was not: my brief had capped the length, and the worker had met the cap with telegram style. I rewrote the prose of both (3,000 and 4,100 words). Two gaps filled at the review: the first interval counts from the rising edge of ENABLE (a pulse sent together with it is a lost step; the design document does not say it either), and what a stop request does when the motion never reaches its phase. `gv07` (GaraVoce) has the free place.
- 18:56: **GaraVoce on labkit 1.9.0** (`gv07`, DeepSeek, 65 minutes, reviewed; `2a5f0b5e`, 88 tests, 76 before): trusted logs byte for byte those of `gv06`. A driver that polls the codec without sleeping is a correct design here: 64 s of processor time, 90 s with `k_yield` in the loop, so the budget goes from 160 to 280 s and there is no busy limit. This reference is itself busy 39 and 47 % of the time (a 129-tap filter), the highest of all so far. Matrix `gv07` (256 rows) is last in the queue.
- 18:56: **PartiSafe on `pt02`: level 2 six of six at the first run** (12 to 42 minutes), level 1 five of five so far, one at the first run. Three of the four who failed a run at level 1 lost it to my own table of kernel calls: it names `K_MEM_PARTITION_DEFINE`, whose static assertion does not accept the address of a linker symbol. The table gives the struct now (`4da3bf6a`, next image). Level 2 is confirmed as too easy for its place: the rules say what to do, in order, and doing it is the whole work.
- 19:16: check-in. **PartiSafe's round on `pt02` is complete: 12 of 12 sessions pass**, level 1 one at the first run, four at the second, one at the third (27 to 82 minutes, SUS 57.5 to 85), level 2 six at the first run (12 to 42 minutes, SUS 37.5 to 82.5). Four of six at level 1 lost a run to `K_MEM_PARTITION_DEFINE` (corrected for the next image). **The 21 judged firmwares of `pt01`'s sessions get the same verdicts on `pt02`**: the busy limit and the halved budgets stop nobody who was right. HALO `hc25` started at 19:15; `tk09` (TurnKeeper) has the sixth place.
- 19:33: **ColdGate on labkit 1.9.0** (`cg18`, DeepSeek, reviewed; `79f42684`, 249 tests): the gateway may be busy 60 % of the virtual time; the reference uses 0.16 and 0.13 %, a loop with a zero timeout is stopped at 61.5 % after 9.8 s, with or without `k_yield()`. The worker's two tables said the `k_yield` loop dies at the processor budget; its own runs say the busy limit, and the tables follow the runs now. Budgets by the contract's rule from the dearest run of all proof flights: 340 and 620 s (the worker had taken the dearest of the last flight only). The boards' missing memory banks are unregistered on five machines, so a wild jump ends the run at once. Matrix `cg18` (133 rows) is last in the queue. `pt03` (PartiSafe level 2) has its place.
- 20:07: **QuakeNet `qn25` is of record** (`c9089549`, 267 rows, no mismatch; margins the same numbers as `qn24`, least 26 % at both levels; the text had said 27 % for level 2, right for three draws, not for six). Level 2's header, tests and makefile lie in the starter now. The nine judged firmwares of level 1's sessions and the six of level 2's fly again on it (`carry`). `ide-check` called level 1's makefile in a lower layer of level 2 a leak: the student has had that file, corrected with a test (`ea8c773b`).
- 20:07: **SlideStage's rows** (`ss08`, DeepSeek, 2 h 20 min, reviewed): 26 patches at level 1, 38 at level 2, every one as SPEC section 6 names it, one seed flown a row, no mismatch. Four bugs in patches found by flying them; three rows where the C reference and the host model differ keep a note with the reason. Added at the review: rows that are right on the host and wrong on the target (contract item (d) had none), level 2's second starter row dropped (the same run twice).
- 20:07: the **FEP engine is slow**: 33 s to the first token, 2.9 pieces a second (0.5 s at 19:05). Healthy by its own word, two workers. Nothing new is started until it answers within 5 s twice; the five workers that run go on.
- 20:13: **SlideStage is complete as firmware, grader, statements and rows** (`8d88fa7f` on `stm32f4/slidestage`, 226 tests): four rows right on the host and wrong on the target flew as `ss08arm`. One taught something: a conversion one step too far also shifts the place where the firmware expects the reference mark, so crossing it is taken for a slip and answered as a fault. The first full matrix `ss09` (158 rows of about a minute) goes before GhostTag's 20 pod hours.
- 20:27: **VanGate `vg12` is of record** (`cb817b8c`, 441 rows, no mismatch, no void row; the reference takes 115 s of 240, all other margins as `vg11`, least 33.3 %).
- 20:27: **A round still counts when only the text on how a run ends changed** (contract, `carry_round.py pack --reworded REASON`). Every version of the kit changes that one paragraph in every statement; by the letter of our own rule each scenario then owed six new sessions a level, 18 for VanGate alone, for ten lines about stopped runs. The exception is narrow: `problem/*.md` only, at most 40 lines, no requirement and no hint, every judged firmware must repeat its verdict on the new image, and the gate prints lines and reason. New sessions go where something a student works with changed: QuakeNet level 2, SlideStage, CargoLog.
- 20:27: **QuietTick on labkit 1.9.0** (`qt08`, DeepSeek, 75 minutes, reviewed; `43730f9b`, 135 tests): its own old copy of the kit is gone. No busy limit, because the bench itself halts a loop that never sleeps after 0.1 s. Taken out at the review: 30 lines for a busy stop that can never come, a second pack generator, a table that stood in two documents. The statement's numbers for the reference were the median, not the most (14.2 and 12.5 s). Matrix `qt09` (206 rows) is last in the queue.
- 20:43: **TimeCage on labkit 1.9.0** (`tc13`, DeepSeek, 100 minutes, reviewed; `d67e2b1d`, 363 tests, `tc14` queued with 252 rows). The worker set the busy limit at all three levels as its brief said. At level 3 that made the report worse: the level is about a job that is stuck and has to be cut, a firmware that never cuts it is a busy processor, and the untouched starter was stopped at 6.0 s and told "busy 93 %" where it used to be told by `stuck-cut` which release was not cut, for 14 s of processor time. No limit at level 3 now, with a test, and a rule in the contract: fly the untouched starter with the limit before keeping it. Also at the review: the statements named the reference's cost from the flight before (27.5 s; the proof had needed 29.3 s) and did not say what a jump to nowhere does; one command writes the whole pack instead of a shell line of 900 characters in the registry.
- 21:12: **CargoLog `cl10` is of record**, the 26th scenario: a flash translation layer that has to survive power cuts (`bafa73a2`, 150 rows in three flights, no mismatch, no void; 15 and 19 faults caught by a run check, 8 and 14 accepted designs pass; least margin 52 %). Every gate item but (g) passes. Written at the review: `tests/margins.py` and `docs/margins.json`, the table of who writes the evidence, a fault that only the target has, the stubs at both seeds, and the hint ladders of its first round. Its next image needs one sentence: what happens at a jump to nowhere.
- 21:12: **TurnKeeper on labkit 1.9.0** (`tk09`, DeepSeek, 2 hours, reviewed; `bf61157c`, 199 tests; `bn09` queued, 206 rows). A private copy of an older kit (4,000 lines) and the grader's own rule for budget stops are gone. A loop that never sleeps is told after 1.6 of 8 s, with its share, where it used to burn 40 to 100 s.
- 21:12: **SkyPatch's repetition** (`rep1`, DeepSeek, stopped by its clock with half its plan flown). Two bare STM32F4 on a UART hub, without a line of ours, left their usual course in 3 of 24 runs when the time was cut into 500 `RunFor` commands and in 0 of 24 with one. The report calls that proven; by its own numbers (p = 0.12) it is not. What stands: the effect is in Renode's core and not in our scripts or hooks. `rep2` flies the same two arms with 150 runs each, prediction written first.
- 31 Dec 21:16: QuakeNet `qn25-l2` round complete: 6 of 6 passed at the first judged run without a hint, 38 to 112 minutes, SUS 57.5 to 87.5 (median 71); four of six failed a local check first (parser window, link errors, filter state), two got it right at once, so the level is on the easy side but not free. Level 1 is carried from `qn21` (9 runs, flying).
- 31 Dec 21:21: SlideStage `ss09` level 1: 69 rows, every row as predicted, no survivor; the reference keeps at least 28 % from every limit (`tests/margins.py`, new). Level 2's reference rows: least distance 28 % (deadline), 32 % (slow approach), 35 % (stop). The untouched stubs had been packed at one seed only, as in CargoLog: `ss09s` flies both.
- 31 Dec 21:21: the engine's first token swings between 0.3 and 43 s from one minute to the next (21:13 to 21:20). No new stream until two quick answers in a row; two workers and no session run.
- 31 Dec 21:27: **the engine has a quick and a slow half.** Sixteen probes since 21:13 fall into two groups: first token after 0.3 to 1.2 s at 20 to 31 chunks/s, or after 11 to 69 s (eight of the sixteen, three of them at 3 chunks/s); `/health` names two ready workers. It looks as if one of the two is loaded with somebody's long requests and the other is idle (inferred from the answers, not seen on the engine). Half of every worker's calls are slow then; no stream is added, the engine is the owner's.
- 31 Dec 21:27: my calibration in the brief `w334` said that 4 of 28 pairs of routes do not conflict; a three-line script says 14. Known answers in a brief are computed, not estimated.
- 31 Dec 21:43: **SlideStage is of record (`ss09`), the 27th scenario.** 160 rows as predicted, no survivor, least distance 28 % (deadline). The reference's log has the same md5 as on the first development image of the morning (`ss05`), over three kit and image changes. All gate items pass but (g), its first round.
- 31 Dec 21:43: **HALO `hc25` is of record** (labkit 1.8.0, `jump_to_nowhere`, its pack from a committed command): 222 rows as predicted, no void, least distance 25.3 % (the largest coded block, exact). The statement changed in three places: the budget's and the jump's sentence, and that the untouched starter fails `science` too in some phases. That last one describes the report of a starter nobody has edited, it asks for nothing: carried as reworded, 31 firmwares fly again.
- 31 Dec 21:46: QuakeNet level 1: 9 of 9 judged firmwares of `qn21` get the same verdict and the same failed checks on `qn25`; the round is carried. VanGate's 33 fly next.
- 31 Dec 22:00: **PartiSafe level 2, version 2 of the plugin** (`pt03`, DeepSeek, 2 hours, reviewed; `908e1e43`, 273 tests, 264 before). The vendor's faster plugin keeps a table in the scratch memory; a run that dies in the middle leaves it half new, and the next honest job is answered 20 to 200 units beside the curve. The wall holds, the restart is in time, every other check is green. All six firmwares that passed the round of `pt02` now fail `honest` and nothing else (pod). Statement, hints and debriefing by me (`e0b03c56`): the statement says that version 2 keeps a table and that the scratch memory is the student's between runs; it does not say what follows. `pt04` (180 rows) is second in the queue; both levels need a new round, level 1 because its table of kernel calls was corrected.
- 31 Dec 22:00: **why SkyPatch does not repeat, settled** (`rep2`, prediction written first; `dev/renode-repeat` `b3a0211d`). Two bare boards on a hub, 0.5 virtual seconds: cut into 500 `RunFor` commands 8 of 150 runs slip, as one command 0 of 150 (p = 0.0036; the prediction allowed 8 to 40). One clock is off by a part of the quantum afterwards. A boundary costs about 1.3 in 10,000: the kit's ten marks one run in 800, SkyPatch's thousand steps most of its pairs. New rule 14 in the contract; the repair of SkyPatch is brief `w335`.
- 31 Dec 22:00: GaraVoce `gv07` lost the 84 rows of level 2 behind the first ones: two red-team trees of `src` only, which the runner refuses for the whole file. The generator lays them over the base now, with a test (`1940c613`); the rows fly on `gv07`'s own booking. `fly-matrix` looks for such trees before it starts; no waiting pack has one.
- 31 Dec 22:00: the engine is slow on both halves now (seven probes from 21:37 to 21:56: first token after 15 to 34 s, two of them at 3 chunks/s). One worker runs; nothing is added.
- 31 Dec 22:15: **QuietTick `qt09` is of record** (labkit 1.9.0, its own old copy of the kit gone): 206 rows, no mismatch, no void; the reference's trusted log is byte for byte that of `qt07d` in all 42 rows, every margin the same to the last digit (least 48.6 %). The dearest accepted run needs 16.2 s of 50, not 14.1. 18 judged firmwares fly again, statement reworded. Next image: the statement's "up to 14.2 s" and "12.5 s" become 14.4 and 13.3.
- 31 Dec 22:15: carried so far: HALO level 1 (17 of 17 verdicts repeat), VanGate levels 3 (8 of 8) and 2 (9 of 9).
- 31 Dec 22:38: **VanGate passes every gate item on `vg12`**: all 33 judged firmwares of `vg10`'s sessions (16, 9 and 8) get the same verdict and the same failed checks on the new image.
- 31 Dec 22:38: SkyPatch without steps, control rows on `sp21-l1` (`sk22`): the untouched starter, `erase_at_first_block`, `no_resume`, `reset_before_result` and `result_before_record` get the verdict and the failed checks of the record; repeats go on. The engine: 38 and 39 s to the first token at 22:21 and 22:29.
- 31 Dec 22:54: **a carried round must fly at its own seeds; HALO's did not.** Level 2 came back with 12 of 14 verdicts, level 1 with 17 of 17. Neither count means anything: HALO writes its seed as `halo_seed`, `carry_round.py` looked for `seed`, found none and let the image draw a new uplink phase for all 31 rows. The registry names the key now and a record with another `*_seed` stops the tool (`a1fbc06e`). The same firmwares fly again at their seeds; the first flight stays on disk with a note. No other carried round is affected (their rows without a seed are runs that ended before the simulation).
- 31 Dec 22:54: **GaraVoce voided one participant's run in 9,400.** The one mismatch of `gv07` (256 rows) is a void run: the host suite names the cases of `q15_sat` after their value, one drawn value was one of the seven fixed ones, and labkit refuses two cases with one id. Every value is asked once now (`89382773`), `gv08` is in the queue, `gv07` is not of record. A matrix finds such a thing by luck only, so `factory/bin/host_case_survey.py` draws every host suite some thousand times; no other scenario repeats an id, and the six that put drawn values into ids were read by hand.
- 31 Dec 22:54: QuietTick's round counts on `qt09`: 18 of 18 judged firmwares repeat their verdict (11 at level 1, 7 at level 2).
- 31 Dec 23:09: **TideMark told a firmware that never sleeps to "run it again", for ever.** `tm14` (170 rows) is clean but for `uart_flood`: with the budget at three times the dearest accepted driver it comes to 6 of 10 s before the budget stops it, and a stop in the second half of the plan counted as the grading machine's fault: 4 of 4 runs void, processor busy 99.9 %. The pace marks have known that share since labkit 1.9.0, only nobody asked them. A driver that was awake for more than half of the time and used the budget has failed now (`3662ba3f`, statement reworded, `tm15` queued), the rule is in the contract and in the brief for labkit 1.10.0, where every scenario gets it.
- 31 Dec 23:09: 16 scenarios' plans drawn at some thousand to a million seeds each: no draw ends in an error (`~/lab-scratch/drawsweep`).
- 31 Dec 23:09: the flight queue counted `rep2` as not yet flying long after it had ended (it is no matrix and wrote no `orch.log`): TurnKeeper's `bn09` waited 25 minutes beside free room. It asks the unit now, with a test; `bn09` started at 23:07.
- 31 Dec 23:18: check-in. The engine is still slow (seven probes from 22:29 to 23:14: 13 to 45 s to the first token), so SteadyCut's worker goes on alone and nothing is added. HALO level 1 at its own seeds: 17 of 17 verdicts repeat on `hc25`; level 2 flies. SkyPatch 26 of 37 rows, PartiSafe 113 of 180, TurnKeeper 13 of 206.
- 31 Dec 23:24: the "engine is quick again" of 23:21 was half true: two probes at 0.4 s, two others in the same minutes at 40 and 42 s. Two quick answers in a row happen by chance when one of two engine halves is idle. No worker added; `fepwait.sh` asks for three now.
- 31 Dec 23:41: **SkyPatch repeats.** 31 winters of three seeds with the new witness: one set of files a seed, 0 differ (`sp21` as it was: 6 of 22 pairs). The seven control rows get the verdicts of the record, seed 11 gives `sp21`'s files byte for byte except the line that ends the winter. With `rep2` that closes the question from cause to repair: the last scenario whose runs did not repeat does. Next is labkit 1.9.0 on the same branch (`w336`), then its matrix.
- 31 Dec 23:44: **HALO passes every gate item on `hc25`**: at their own seeds all 31 judged firmwares (17 and 14) get the same verdict and the same failed checks. With QuietTick that makes 24 of 27 scenarios without an open item; CargoLog and SlideStage wait for their first rounds, PartiSafe for the harder level 2.
- 31 Dec 23:44: PartiSafe `pt04`: level 1 clean, level 2 one mismatch, and it is the pack's: when the patches were rebuilt for version 2 of the plugin, `silent` was given level 2's own starter supervisor. That one runs honest jobs until the first job that never ends, so the valve is held and `held` passes. `silent` answers nothing again, the other is a row of its own (`pure_functions_only`: what a student has who only wrote the pure functions). My review of 22:00 read the new rows and not the rebuilt ones. `pt05` (`34595e02`, 182 rows, the same files in the image) is next in the queue; margins on `pt04` as before, least 31.9 %.
- 1 Jan 00:04: **SteadyCut on labkit 1.9.0** (`mt09`, reviewed; `f79c4fa7`, `12d14077`, 102 tests): its private labkit 1.6.1 is gone, a firmware that never sleeps ends after 1.6 of 8.1 s instead of 95 processor seconds, budgets 80 and 180 s. The review put one rule back and added one: a run stopped at its budget with a load over the limit of `idle` fails `idle` (the port had made it void: a loop busy for 60 % of the time is under the busy limit, so the kit blames the machine and says "run it again" for ever); and every failed check has the time a reader finds in `motor.log` (the report said "0 s", seven of twelve persona sessions complained). My first version of the times broke on a firmware that measures too few windows (one name used twice); reading the sentences for 40 flown logs of wrong firmwares showed it, the tests had not. One pack holds the whole flight now (`--part record`, 67 and 95 rows): `mt10` is in the queue.
- 1 Jan 00:08: **TurnKeeper's port had lost the same rule, and my review of `tk09` had not seen it.** `bn09` is clean (206 rows, mismatch 0 at both levels) and is not recorded: `bn08`, the image of record, fails a firmware that is busy for 60 % of the time, `bn09` would have told it to run again. The rule is back with a test (`2fb187dd`, 200 tests), `bn10` flies next. All other graders were looked at: none had the rule and lost it; labkit 1.10.0 (`w333`, step 2b) gives it to everyone.
- 1 Jan 00:44: **TideMark `tm15` is of record** (labkit 1.9.0; 176 rows, no void, no mismatch). `uart_flood` comes to 5 of 10 s and 15 or 18 of 30 s and fails every time now, by the share of its processor. The reference's four logs are those of `tm13` to the byte. Level 1's round is flown again to carry; level 2's does not carry whatever comes out, because the sentence of R8 changed ("fill the FIFO"), and a requirement is not a word about how a run ends: a new round is in the list.
- 1 Jan 00:46: **PartiSafe `pt05` is of record** (182 rows, no void, no mismatch): level 2's plugin keeps a table between runs. The round of `pt02` found level 2 too easy; new rounds for both levels are in the list.
- 1 Jan 00:47: **GaraVoce `gv08` is of record** (256 rows, no void, no mismatch; the void of `gv07` does not come back). Its rounds are flown again to carry.
- 1 Jan 00:49: `record-image` left the old rows files of GaraVoce in `pack-commands.yaml` (they came from three flights of `gv06`), `pack-check` said so (55 labels differ); it names `ROWS.tsv` now, the one file `fly-matrix` flies, with a test.
- 1 Jan 00:50: the engine answered within 5 s at 00:33 and CargoLog's first round began: level 1, darius-stan, passed in 13 minutes with two hints. Two sessions may run at a time again when 2,000 MiB of memory are available (`mem.min`, now in the hub's `chain-round.sh` with a test).
- 1 Jan 01:04: **GaraVoce's rounds count on `gv08`** (24 of 24 judged firmwares repeat their verdict, 13 and 11) and TideMark's level 1 on `tm15` (7 of 7). Of TideMark's level 2 firmwares 7 of 8 repeat; the eighth, which failed four checks, fails `fifo-overrun` as well now, because it never filled the FIFO: what the reworded R8 says. The new round for level 2 stays in the list. GaraVoce's margins on `gv08` are those of `gv06` to the last digit; `tests/margins.py --runs` reads them from the flight, and its starter was graded once a level without the pack's switch, which the flight does not do (`NEXT-TAG.md`).
- 1 Jan 01:17: check-in. **TurnKeeper `bn10` is of record** (206 rows, no void, no mismatch; all 180 rows at fixed seeds have the `bus.log` of `bn09` to the byte). Level 1's round does not carry: R4 now names the postponed value too, which is a requirement; a new round is in the list, level 2's 23 judged firmwares fly again.
- 1 Jan 01:17: every pair of runs flown twice compared again (`REPEAT.md`): 359 pairs, 2,026 files, 27 scenarios; only SkyPatch's `sp21` differs, whose repair flew yesterday and is not of record yet.
- 1 Jan 01:17: the engine is slower than ever (7, 0.6 and 69 s to the first token at 01:14, 3 to 18 tokens a second); a worker makes a hundred calls, so none starts before the restart at 04:00. Sonnet stays the fallback for an engine that is down, not for a slow one.
- 1 Jan 01:42: **TurnKeeper's level 2 round counts on `bn10`** (23 of 23 judged firmwares repeat); level 1's seven repeat as well, but its R4 was reworded, so its new round stays in the list. CargoLog's first three sessions passed (level 1 in 141 and 63 minutes of the persona's clock, level 2 in 36; SUS 55, 72.5 and 32.5). For its next image: both level 1 sessions lost their first run because the starter's `cl_ftl.c` does not include `cl_pure.h`, whose functions it needs; darius-stan asks for the page format nearer to the top and calls the statement of level 2 huge.
- 1 Jan 01:42: on the slow engine a session takes 14 to 40 minutes, and the running queue believes 30 at most (`WALL_MIN`): it could have started one at 03:19 that the restart kills. `sessions.max` goes to 0 at 02:45 and back to 2 at 04:50.
- 1 Jan 03:18: check-in. **CargoLog's first round is done on `cl10`: twelve of twelve sessions passed inside the planned time.** Level 1: three of six at the first run, two hints in all (both darius-stan), 64 to 145 minutes of the persona's clock, SUS 72.5, 77.5, 77.5, 55, 65, 65. Level 2: one of six at the first run, one hint, 28 to 131 minutes, SUS 87.5, 82.5, 72.5, 32.5, 55, 52.5. No firmware was stopped by the host suite alone (`replay_rejected`). Two of the three lost first runs of level 1 that were not about the task belong to the starter (an include that is missing, a length that means two things); ten wishes are in the branch, `docs/NEXT-TAG.md`, and wait for an image with another reason.
- 1 Jan 03:18: SlideStage `ss09`, level 1, three sessions so far (ana-georgescu 38 min, SUS 97.5; andrei-ionescu 30, 77.5; darius-stan 65, 55): all passed at the first run without a hint. If the other three do too, level 1 is too easy by item (g) and needs something to find out.
- 1 Jan 03:18: **about 40 sessions since 28 December were told "Permission denied: shell" for an `ls`, a `find` or a `grep`, and one took the terminal for dead.** The session lets four commands through, by design, and the brief said so, but not what a refusal looks like; the instructions named "a command refused" as a sign of a broken lab. andrei-ionescu (`cl10-l1`) typed `ls` and `pwd`, got two refusals and wrote two blocks, 65 minutes, without a compiler; he passed at the first run all the same. In nearly every other session it cost one call. The brief and `PERSONA_MO.md` name the message now and say that the terminal is not broken (with a test). Sessions from 04:50 on have the sentence; verdicts are not touched, the minutes of `cl10-l1--andrei-ionescu` are too high.
- 1 Jan 03:18: the engine is quick again (0.3 and 0.5 s at 03:14 after a night of 7 to 69 s). Nothing starts before it is healthy after its restart at 04:00.
- 1 Jan 03:44: **UndaVerde's matrix on labkit 1.9.0 is clean** (`uv20`, `c0f46ef1`, 142 rows, no void, no mismatch; 23, 18 and 9 mutants fail a check of the run, 9 accepted designs pass). A spinning loop ends after 105 to 149 s of the whole evaluation, a `k_yield()` loop uses its budget and fails at every level. At seeds 1 and 2 every evidence file of the reference is that of `uv18` to the byte. The image is of record when the reference's other 18 seeds a level have flown (`uv20s`, next in the queue after VoltChain), as `uv18s` did for the margins. R5 and R6 were reworded, so all three levels want new rounds; the 18 sessions of `uv18` fly again as a regression only.
- 1 Jan 04:44: the engine is healthy after its restart (five probes from 04:40 on: 0.2 to 0.3 s, 48 to 63 tokens a second). Four workers go out with 4.6 GB available: `ud19` (UnderDeck on labkit 1.9.0, until 09:30), `kt20` (labkit 1.10.0, until 10:30), `rl01` (RailLock, specification and host model, until 10:30), `sk23` (SkyPatch on labkit 1.9.0, until 10:00). With two persona sessions from 04:50 on that is the cap of six.
- 1 Jan 05:16: check-in. Engine 0.4 s, 2.8 GB available; four workers and two sessions run. GhostTag's and VoltChain's long rows fly.
- 1 Jan 05:16: **SlideStage level 1 does not teach what it says.** Five of five sessions passed at the first run without a hint (30 to 65 minutes, SUS 55 to 97.5), and at least three made the steps with a busy loop: the third learning goal is "time steps from a timer interrupt", the statement allows a loop that never sleeps. At level 2 the same habit cost darius-stan a void run: 430 s of processor time, "stopped at about 9.8 s of 8.8 s ... run it again". The image was wrong to blame the machine there, and it is the case that labkit 1.10.0 (`kt20`) repairs for every scenario. Decided: SlideStage gets the check `idle` of TurnKeeper and SteadyCut at both levels (brief `w337`, image `ss10`, new rounds), the four rows that were accepted although they never sleep become mutants. Gate item (g) passes as it stands (one session failed a local check first); this is a decision about the lab, not about the gate.
- 1 Jan 05:31: **labkit 1.10.0** (`kt20`, reviewed; `705c07ea`, merge `97b61cd5`, 348 tests and 1 skipped on the relay, 349 in a pod). The supervisor keeps what every finished slice cost; a budget stop is the firmware's when the open slice cost more than five times the dearest one and half of the budget, or when its processor was awake for more than half of the time. PinVault: the reference's slices cost 3 to 8.5 s; a reset loop that begins after 30 % of the plan used 151 and 163 s in one slice and fails now at both seeds, on 1.9.0 it was told "the grading machine was busy: run it again". The report and the run summary show the first compiler message with its source and note lines. My part: the sentence names the loop around `k_yield()` too (the third thing that looks like this) and has whole seconds. Base image `kit1.10.0`, `sha256:5a27455c75b2`, sandbox self-test 13 of 13 rows.
- 1 Jan 05:31: the fixtures of the compiler messages lay in a directory called `build`, which `lab` leaves out of every upload: green here, red in the pod. It is `tests/fixtures/compiler` now.
- 1 Jan 05:31: SlideStage level 1 is complete: six of six passed at the first run, no hint, SUS 55 to 97.5. sofia-martins waited with `k_busy_wait` too and says why: "I re-read R15 and saw that a thread waiting for each step is accepted". Four of six never wrote a timer interrupt. `ss10` is out on `w337`.
- 1 Jan 05:37: **GhostTag's matrix on labkit 1.8.0 is clean** (`gt28`, `6bff4cc4`, 213 rows, no void): 18, 93 and 93 mutant runs, every one as its two EXPECTED files say (`compare-gt-l*.txt`; the `rc=2` in `orch.log` is the kit's reader, which takes one file only). Against `gt26` the statements differ in the paragraph about how a run ends, so the rounds can carry with `--reworded`. Four more sectors a level fly for the margins (`gt28s`; levels 1 and 2 had two draws). At levels 2 and 3 the paragraph now begins twice ("The simulation has to reach second 8"): for the next image.
- 1 Jan 05:37: the queue stood still beside free room: VoltChain's six pods, the workers' and the reserve leave 3 processors, and the next line asked for 6. UndaVerde's extra seeds fly with one pod a level now.
- 1 Jan 05:55: **UnderDeck is on labkit 1.9.0** (`ud19`, reviewed; `7df9c7e9`, 329 tests, 317 before). The reference's 36 files are those of `ud16` to the byte. No busy limit, and why: the modules are functions that hub.c calls, a step that never returns does not stop the plant; the flight ends after 36 s of processor time and the named checks say more than a stopped run. No matrix for this step: its image comes with the third flight of level 2, which `ud20` builds now in the same tree (on the base `kit1.10.0`, until 11:45).
- 1 Jan 06:13: **GhostTag `gt28` is of record** (`6bff4cc4`, documents `4a617e9d`; labkit 1.8.0). Margins from six sectors a level: `run-completes` 62 to 74 %, at least 54 refused clones and 26 refused replays where the checks ask for one. Its rounds do **not** carry, other than the entry of 05:37 says: besides the paragraph on how a run ends, `renode/generate_swarm_resc.py` differs, which participants can read (the line that ends a run comes from labkit now). That changes nothing they have to do, but the rule allows words of the statement and nothing else, and I do not widen a rule on the day I need it wider. The old firmwares fly as regression only; new rounds `gt28-l1` to `-l3` are last in the list.
- 1 Jan 06:13: two tools erred on this image. `record-image` left level 3 at `gt26` (a tag without `-l3`); `pack-check` held GhostTag's `arch_rollover_page_one`, which its EXPECTED line sends to sector 1, and `refembed`, which the build refuses and which flies once, to the sectors of the other rows. Both findings were there for `gt26` too. Repaired with tests (39 passed); all three levels OK.
- 1 Jan 07:02: **SkyPatch stops a station that never sleeps** (`sk23`, reviewed; `b05434df`, 209 tests and 1 skipped, 197 before). `spin` ends at 13.5 of 135 s after 128 processor seconds (the whole 1000 before); the reference is busy 2.58 % at most, the accepted design with a GET for every 64 bytes 3.02 %, the limit is 60 %. A loop around `k_yield()` and a station that erases the slot it runs from reach no mark and still cost the whole budget, 1030 s now. At seeds 11, 47 and 72969 the serial logs are those of `sp21` to the byte. My changes in review: labkit 1.10.0 instead of 1.9.0 (one of its new tests asked for 1.10.0's rule, which the image would not have had), the statement's paragraph and the instructor's section shorter. Matrix `sp22` (85 rows) and 23 winters for the margins are in the queue after PressGuard.
- 1 Jan 07:02: **SlideStage level 2, first round: six of six passed**, one at the first run, 78 to 266 minutes of the persona's clock, two hints, SUS 77.5, 57.5, 65, 40, 52.5, 70. Three of six lost a run to the processor budget as *void* ("stopped at about 9.8 s of 8.8 s"), the busy waits `ss10` is to fail or explain. Three lost 15 to 35 minutes to the same thing: a pin read right after the STEP pulse shows the place before it. `renode/README.md` has to say when a board pin changes.
- 1 Jan 07:02: **PartiSafe's round on `pt05` is done: twelve of twelve passed, no hint.** Level 1: five of six at the first run (the sixth did not build: 32 static `k_thread`), 29 to 63 minutes, SUS 80, 72.5, 72.5, 52.5, 72.5, 57.5. Level 2: **none at the first run**, all at the second, 13 to 49 minutes, SUS 77.5, 55, 72.5, 57.5, 62.5, 75; on `pt02` it had been too easy. The table that version 2 of the plugin keeps between runs did that, and everybody found it in the plugin's source and the log. Wishes in `docs/NEXT-TAG.md` (`0daae121`).
- 1 Jan 07:02: `sg01` is out on `w338`: a feasibility probe for candidate C10 (StreamGate): what a TCP server on the board does when a client stops reading, and whether the twin tells the right designs from the natural mistakes at a cost the lab can pay. Limit 11:45. Streams: four workers, two sessions; the engine gives its first token after 0.3 s.
- 1 Jan 07:18: **UndaVerde `uv20` is of record** (`c0f46ef1`, documents `9ede10d6`; labkit 1.9.0, busy limit 60 %). 142 rows, no void, no mismatch; 20 seeds a level, and the 52 worst values with their draws are those of `uv18`. The reference took up to 166.8, 212.9 and 288.0 s of processor time on the full cluster: the budgets are 1.4 to 1.5 times that, not three times; written into the open points. R5 and R6 are worded anew, so the 18 sessions of `uv18` do not count for it: rounds `uv20-l2`, `-l1`, `-l3` are in the list, the old firmwares fly as regression. Two cases of its compile test had failed since the row `poll_yield` came in (`zephyr/kernel.h` on the host); repaired, 268 passed.
- 1 Jan 07:18: **TideMark's level 2 counts on `tm15`**: six of six passed, two at the first run, no hint, 15 to 79 minutes, SUS 75, 75, 72.5, 72.5, 75, 67.5. Three ask whether the flag POR at power-on gets a line. It must not, a second `FAULT POR` fails the check, and the statement does not say so: first point of the new `docs/NEXT-TAG.md` (`301181c2`). Of the gate only (g) of GhostTag and UndaVerde is open, whose rounds run or are queued.
- 1 Jan 07:18: GhostTag's old firmwares repeat on `gt28`: levels 1 and 2, 6 of 6 each (regression only).
- 1 Jan 07:18: the flight queue waits for VoltChain (memory: 20.5 of 22 GiB are asked for). SkyPatch goes first now, and PressGuard flies with one pod a level instead of two: 9.9 GiB beside three workers' pods would have waited until nobody else works.
- 1 Jan 07:19: check-in. Engine 0.2 s to the first token, 65 tokens a second; token until 12:17. Four workers (`rl01`, `ss10`, `ud20`, `sg01`) and two sessions are the cap of six, so nobody is added; all four are inside their limits. `sp22` waits for VoltChain's memory. TurnKeeper's level 1 so far three of three passed, two at the first run; all three stumble over R8 naming a broadcast request among what draws no answer while the application section describes one.
- 1 Jan 07:50: **TurnKeeper's level 1 counts on `bn10`**: six of six passed, five at the first run, no hint, 30 to 106 minutes, SUS 77.5, 67.5, 77.5, 40, 70, 72.5. Two of six stop at the sentence that describes a broadcast request which R8 says to ignore, two at whether `tk_outbox_get` takes the report out; both first in the new `docs/NEXT-TAG.md` (`e3e84525`).
- 1 Jan 07:50: **GhostTag's level 1 counts on `gt28`**: six of six passed, all at the first run (one hint, the local checks failed first in three), 23 to 72 minutes, SUS 82.5, 75, 75, 65, 75, 70. Three lost 10 to 15 minutes to SipHash details the statement leaves to the paper, and one bullet stands under the function that returns nothing (`docs/NEXT-TAG.md`, `38ecfa39`). Levels 2 and 3 run.
- 1 Jan 08:05: **SlideStage fails a firmware that never sleeps** (`ss10`, reviewed; `3b146a35`, 243 tests, 229 before). Check `idle`, 2 points, both levels: at most half of the time busy between the first request and the end. Flown: reference 0.9 and 0.6 %, accepted designs to 4.6 %, `polls_switch` (waits awake in the homing only) 22 % and passes, the three that never sleep 96 % and more and fail `idle` alone. The 205 pace marks cost 9 processor seconds a run: 26 and 31 s now. Put right in review: `polls_switch` stood in EXPECTED as failing what it had passed twice, a second verdict rule beside labkit's own, one home message that could stop with an error, one test that could not fail. 160 rows wait as flight `ss10`; new rounds after it.
- 1 Jan 08:05: correction to 07:02: SlideStage's pins do not lag. The plant sets them inside the STEP edge, and the reference reads them right after its pulse. Two of the four who compared ended the home one step past the switch (allowed: two), so their zero and with it the mark came a step late. The statement now says where zero is and when the inputs change.
- 1 Jan 08:18: **four waiting images take labkit 1.10.0 before they are built**: GridSync `gs09` (`ded89214`), AquaLine `aql29` (`0fa687ce`), PinVault `pv13` (`495c78b6`), ColdGate `cg18` (`b9848a6b`). With 1.9.0 a firmware that got stuck after the first pace mark was told to run again each time. The statements name the case. PinVault gets rows for it (`reset_loop_late`, both levels: a lock that resets itself without end from record 200 of 210, and 400 of 415, on); they are first flown in its matrix. All four suites pass (99, 415, 84, 249 tests). TimeCage stays on 1.9.0: its reference is busy 54 % of the time, and 1.10.0 takes more than half for awake. (SteadyCut `mt10` followed at 08:36, and lost its own copy of the rule; 104 tests.)
- 1 Jan 08:18: `helio1` is out on `w339`: a feasibility probe for candidate C7 (HelioCharge, a solar charge controller, the first scenario with an ADC and the first judged by energy). Limit 11:50. It was briefed as `mp01`; that identifier belongs to a MedPanel report of 29 December, which the new one would have overwritten.
- 1 Jan 08:35: **StreamGate can be judged on the twin** (`sg01`, reviewed; `a8ee5f7b`, merged). One client stops reading: in the right designs the other one waits at most 20.03 ms for its next record, with a blocking send in one loop 10.0 s, at three phases each. 30 virtual seconds with three clients: 49 of 150 processor seconds. A `send` taken for all or nothing shows only when the slow client reads again. From eight datagrams back to back on the Ethernet model loses some, and it once handed record 59 over before 58, which the switch had carried in order: found in review, a check "in order" must not rest on a burst. I flew two pods again: the last one equal to the byte; the other one's gaps and counts equal, its stamps 3 us off because the trusted board's source had changed since.
- 1 Jan 08:35: `sg02` is out on `w340`: StreamGate's specification and host model. Limit 12:00, before the token ends. Streams: three workers, two sessions; engine 0.3 s.
- 1 Jan 08:55: **GhostTag's levels 2 and 3 count on `gt28`**: twelve of twelve passed at the first run, no hint. Level 2: 39 to 112 minutes, SUS 75, 80, 72.5, 57.5, 70, 72.5; level 3: 33 to 101 minutes, SUS 80, 55, 72.5, 52.5, 62.5, 55. The local checks failed first in eleven of them (and in five of six at level 1, not in three as the entry of 07:50 says), so the levels are not too easy by the rule, but the first judged run tells nobody anything new any more. Eight of twelve lost time to `encode_record`, which leaves the commit word erased without saying so, and all twelve name "uncertain slot" (`docs/NEXT-TAG.md`). Of the gate only (g) of UndaVerde is open.
- 1 Jan 09:00: **UnderDeck's level 2 has a third flight on which the barometer jumps** (`ud20`, reviewed; `d65894be`, 350 tests, 329 before). 1.25 to 1.75 m up or down, fresh noisy samples go on, to be found within 0.5 s and never before. The reference takes the mean of 16 different values: median 0.16 s, largest 0.30 s in 2,000 flights, no early claim. Right designs of another kind pass 500 of 500; one sample, waiting for a pause, too late: 0, 2 and 0 of 200. Guessing got harder by the third flight: 11 and 14 of 1000 for the two trees that guess one fault, 26 and 34 for the ones that look often (34 and 64 before). Put right in review: the predictions of old rows had read another seed's plan, the red team's trees did not know of the jump, the gain of `jump_too_late` let it pass sometimes. 105 instead of 70 s of processor time. The matrix (172 rows) is in the queue after SlideStage.
- 1 Jan 09:00: engine 0.3 s; three workers (`rl01`, `helio1`, `sg02`) and two sessions, 2.0 GB available: nobody is added. VoltChain and SkyPatch fly.
- 1 Jan 09:10: **RailLock's first model is not ready to build** (`rl01`, reviewed; `c72f6675` on `dev/raillock-spec`, not merged). Yard, route table (14 conflicts, 14 not), rules and mutants are good, 62 tests pass. But the judge reads `RELEASE` lines that the simulated firmware writes itself, which no trusted model on the board could write; the mutant without debounce fails by that line alone. The bench takes triggers from the firmware's state, and trains are points that jump from section to section, so none ever stands across the points while its circuit flickers, the one case level 2 is about. Partly my brief: it asked for requests a second away from every change, and a request inside the flicker has one right answer all the same. `rl02` repairs it (`w341`, limit 12:00): firmware behind a board, a panel register for the locked sections, trains with length, a judge with its own interlocking, and B leaving the loop as soon as A has cleared the points.
- 1 Jan 09:18: check-in. Engine 0.3 s, token until 12:17; `rl02`, `helio1`, `sg02` are inside their limits. The cluster is full (21.1 of 22 GiB asked for), so the sixth stream gets work without pods: `fb01` (`w342`, limit 11:55) codes what the personas got stuck on. The tables the thesis quotes come from 165 sessions of 24 December; there are 942 now, and 942 of 1,276 points were never read. First it codes 120 of the old points blind, because nobody has measured whether two readers agree. VoltChain flies its rows in 300 to 345 s, not 250: the end is near 11:15, SkyPatch's near 10:20.
- 1 Jan 09:18: GhostTag passes all thirteen gate items; the only open one is (g) of UndaVerde. Its level 3 repeats 11 of 11 old runs on `uv20` (level 2: 14 of 14).
- 1 Jan 09:48: **What the personas got stuck on is read for all 943 sessions** (`fb01`, reviewed; `715f3c8f`, merged). 943 of 1,277 points had no cause. Two readers agree on 95 of 120 old points (kappa 0.755); I read 60 of the new ones without the codes and agree on 54 (0.867), five of six differences being an unclear rule against a hard one. The worker's 80 of 80 with itself is memory and is marked as such. Minutes lost a session: 84 until 16 December, 34 on the 23rd and 24th, 15 since. Reports that did not say what was wrong went from 28 to 3 % of the minutes; the statements are the largest cost left to remove (24 %, an upper bound). My changes: the agreement script computes from the committed record, the control round `drift` is no open level, and the thesis text follows the data (945 sessions, 897 passed; a pilot with students took place and left no measurements).
- 1 Jan 09:48: the new table of open points names TurnKeeper level 2 first: **six of six lost 12 to 25 minutes at the search for a successor**. R12 says "poll upwards from the silent station", the grader wants the address after it, and four polled the silent one. `bn11` is out (`w343`, limit 11:55): the rule said exactly, the five wishes of level 1, labkit 1.10.0, rows `reset_loop_late`. QuakeNet's sign of the drift, second in the table, is explained in `qn25` already.
- 1 Jan 10:04: **UndaVerde's levels 1 and 2 count on `uv20`**: twelve of twelve passed, no hint. Level 1: five at the first run, 56 to 111 minutes, SUS 87.5, 87.5, 75, 77.5, 75, 72.5. Level 2: three at the first run, three at the second or third, 33 to 103 minutes, SUS 80, 50, 72.5, 60, 75, 62.5. Five of six at level 1 ask how long PED red must show between two walks of one CROSS green; that and nine smaller points are in the new `docs/NEXT-TAG.md`. Level 3 runs.
- 1 Jan 10:04: **a check of UndaVerde was stricter than its statement** and is repaired (`6a1f2b31`, 406 tests). R10 promises the green wave to every controller that keeps R9 (5 ms off the grid at most); `green-wave` had the 2 ms of the offsets' lead to spare. In the level 2 sessions of uv15 to uv20 it is the only failed check of seven runs, by 0.0 to 2.4 ms; nobody noticed, because the margins table showed the band's width (33 %) and not its start. The band may begin 8 ms after the platoon now. New accepted row `grid_edge`; the kept logs of uv20 (78 runs) judged again change one verdict, `slew_too_fast` at seed 2, which two other checks fail. Statements unchanged. `uv21` flies after UnderDeck; until then the gate stays on `uv20`.
- 1 Jan 10:04: looked for the same fault elsewhere: all persona runs with exactly one failed check whose number lies within 30 % of its limit (20 kinds in 9 scenarios). The others are true misses of a stated limit. New rule 10b in the contract: where a statement says that keeping A is enough for B, a row and a model test use up A, and the margins table holds every comparison of a check.
- 1 Jan 10:04: found on the way, not repaired: a loop without sleep that begins in the second half of a run is void each time if each awake slice costs less than half of the budget (labkit 1.10.0 reads the share since the start and the open slice only). The last slice's own share is on record (`busy_last`); for kit 1.11. No persona has met it.
- 1 Jan 10:08: **StreamGate's first model passes its own 2000 seeds and fails right servers** (`sg02`, reviewed; `5f0322de` on `dev/stream-spec`, not merged). Event-driven, calibrated on the probe, 13 and 15 mutants, 64 tests. But its five accepted designs all answer within 0.6 ms. I let the same server sleep and then look: once a millisecond, clients first, fails 20 of 20 flights, datagrams first 11 of 20, under a stated limit of 50 ms. Records lie on a 20 ms grid and connections on a 50 ms grid, so 269 of 350 HELLOs end within a millisecond of a record, and the judge takes one order for right. `sg03` (`w344`, limit 11:58) makes both orders right, keeps the situations apart from the reaction time and adds designs that use it up. New rule 10a in the contract.
- 1 Jan 10:35: **HelioCharge: no, as the question was asked** (`helio1`, reviewed; `6196db99`, merged). A solar tracker judged by the energy it loses in 60 s: over 2000 draws the best fixed duty loses 7.6 % at worst and the reference 6.8 %, so no limit stands between them; with a shadow the worst draw of a tracker that sweeps (24 %) overlaps the best of one that does not (2 %). The plant is right (I checked both maxima by hand), the question was mine and poor: one panel at one temperature hardly moves its best voltage, and a whole run averages the moments that matter away. The twin gives the native numbers to 0.05 points, at 206 to 235 processor seconds where 150 are allowed. Of use to any scenario: Zephyr's `adc_read` with one and three channels works, a C# model sets the value at SWSTART, PWM is read from CCR and ARR; DMA and timer starts of the ADC do not work.
- 1 Jan 10:35: `helio2` is out on `w345` (native only, limit 12:00): two panels of 36 and 72 cells in two runs of 30 s, and a judge that looks at the windows after each change of light instead of the sum. That decides candidate C7.
- 1 Jan 10:35: four idle processes of the finished worker `ud20` (a Python fork server, 230 MB, nearly three hours old) stopped by pid. Workers' process pools outlive them when the tool's command is cut off: look for them at each check-in (`ps -eo pid,etimes,rss,args | grep forkserver`).
- 1 Jan 10:45: **UndaVerde's level 3 counts on `uv20`**: six of six passed, one at the first run, four at the second or third, one at the fourth, no hint, 29 to 71 minutes, SUS 77.5, 75, 75, 57.5, 77.5, 70. With it all eighteen sessions of `uv20` passed.
- 1 Jan 10:45: **the same fault a second time**: two of these six lost their first run to `min-green` alone, with greens of 999.6 and 999.3 ms against "at least 1000". They had cut at exactly 1000 ms; a crystal 300 ppm fast and the loop's millisecond take the rest. uv17 had given R1 and R14 5 ms for this reason and left R4 out. Repaired (`1becacc3`, 410 tests), `ranges_low` cuts at 1000 ms now, and `uv21` (still waiting for room) flies from this commit. Eight wishes of the level 3 readers are in its `docs/NEXT-TAG.md`.
- 1 Jan 10:45: new tool `factory/personas/near_miss.py` (2 tests): failed checks of all rounds that missed a limit by less than 2 %. Besides UndaVerde's two it lists UnderDeck's sink speed (1.204 m/s commanded against 1.2) and three single cases, all true misses. To be run after each round.
- 1 Jan 10:49: **VoltChain's `bms17` is of record** (`fd08f3f5`, documents `26973162`): 453 rows over three levels give what EXPECTED says, 59 of 59 mutants fail a run check; margins from eight seeds a level (two before), smallest 0.30. Its statement differs from `bms16` in one sentence on how a run ends, so its three rounds (35 judged runs) are flown again on the new image to be carried; `carry_round.py` had to learn `seed_with` first (VoltChain takes a seed only together with `BMS_MATRIX=1`). Next image: pace marks, a busy limit, a firmware that never sleeps, a reset macro.
- 1 Jan 10:55: **SkyPatch's `sp22` is of record** (`b05434df`, documents `6d3c1bfe`): 85 rows, one line of EXPECTED corrected (`ends_early`, a station that locks its interrupts and loops, now ends at the first mark with "busy 94 %" instead of eleven failed checks at the end of an empty winter), margins from 25 winters, smallest 0.305, dearest reference 330 of 1030 s. Ten slices instead of a thousand steps: every seed repeats to the byte. Round `sp22-l1` (300 minutes) waits for the next token.
- 1 Jan 11:04: **a loop of resets in the second half of a run was void for ever, and a worker's row had hidden it.** `bn11` (TurnKeeper, reviewed) added `reset_loop_late` and reported that it fails on labkit 1.10.0. It failed because its reset macro copied the whole RAM through the monitor's Python, 1.1 s of processor time a reset (`bn11-reset-probe12`, 15 resets in 20 s): the row measured the grader. With a macro that only sets the vector table's address (20 ms, RAM kept by Renode, `bn11rev-vtor1`) the same firmware is void at both seeds of both levels (`bn11rev-l1`, `-l2`), because the loop's cost lies in two slices and 1.10.0 compared the open one alone. **labkit 1.11.0** (`313770c7`, 358 tests, base image `kit1.11.0`) looks for the slice from which on every slice cost over five times the dearest before it, together at least half the budget; 4,000 drawn runs of a right firmware on a machine that turns up to twice as slow at any moment are never blamed. Flown: `run-completes` alone fails at both seeds of both levels, "until 4.8 s it had used 8 s of processor time, then 43 s for the next 1.4 s" (`bn11rev-d1`, `-d2`). `slice_steps.py` names an accepted design that comes near the rule.
- 1 Jan 11:04: **two more things a reset does in the twin.** (1) Without a reset macro the processor stands still at address 0 and the run goes on with a dead node; 21 of 27 scenarios have none. No persona has met it: of all sessions only SkyPatch's (12) and StackWatch's (1) firmwares ask for a reset, and both have a macro. One line at each scenario's next image; rule in the contract. (2) The processor's instruction count starts at zero at every reset, so a firmware that never sleeps could have passed TurnKeeper's `idle` with a reset at the right moment. `BusPeer.Load` adds up by itself and takes a step with a reset in it as busy. The kit's own shares add up over a fall already.
- 1 Jan 11:04: TurnKeeper `bn11` (`a6767fe3`, 324 tests with the model's) waits for its flight behind `uv21s`: 108 and 102 rows. The statement now says the search rule as the judge has it; both rounds have to be flown again.
- 1 Jan 11:05: an orphaned review shell of mine (UnderDeck's `rates` loop, measured long ago) had run on since 07:40 and its processes looked like a worker's leftovers; stopped, 320 MB. When a background command of mine is ended by the harness, its children live on: look for the parent first.
- 1 Jan 11:08: **labkit 1.12.0** (`2c7d647e`, 369 tests, base image `kit1.12.0`): the second late loop. An awake slice is not always five times as dear as a sleeping one (UndaVerde: two and a half times), so a loop from 40 of 60 s on was void each time. The kit keeps every machine's share in every slice; a participant machine that is above `awake` in every slice from some slice on is told since when, if these slices cost at least half the budget. `awake=` of `judge` is for scenarios whose own design is busier than half the time (TimeCage 54 %).
- 1 Jan 11:10: **SlideStage's `ss10` is of record** (`3b146a35`, documents `9f91d5b3`): 69 and 91 rows give what EXPECTED says, seven reference seeds a level, smallest margin 0.28 (`deadline`), busy share 0.9 % of the 50 % `idle` allows. `margins.py` knows that share now and the strict test is back. Rounds wait for a token.
- 1 Jan 11:10: SkyPatch's round `sp21-l1` (six sessions, 11 judged runs) is flown again on `sp22-l1` instead of six new sessions of five hours: the statement differs only where it says how a run is stopped.
- 1 Jan 11:10: `uv22` is out on `w346` (limit 12:08): UndaVerde on labkit 1.12.0 with `loop_late` and `reset_loop_late`, a reset macro, and the 17 wishes of the `uv20` sessions. `w347` (VoltChain) is written and waits: its budget of 1200 s is five times the dearest reference, not "three times" as its statement says.
- 1 Jan 11:12: the 17 stuck points of `uv20` are coded (10 wording, 5 difficulty or background, 2 scenario defects, both the `min-green` edge); tables rebuilt: 955 sessions, 1,294 points.
- 1 Jan 11:16: **StreamGate's repaired judge holds designs that sleep, then look.** Eight of them (both orders of handling, looks every 1 to 40 ms), 40 flights each at both levels, all accepted; before the repair a design that looks every 1 ms was refused in 31 of 40. `sg03` itself is not reviewed yet.
- 1 Jan 11:18: `tm16` is out on `w348` (limit 12:08), the fifth stream, because the engine is fast and the token has an hour left: TideMark's statement does not say what a right firmware does at power-on, and a line printed there fails `por`. `bms18` is too long for that hour and waits.
- 1 Jan 11:19: the other side of StreamGate's slack: six wrong designs that sit in it (new mask 100 or 200 ms late, the first 150 ms after HELLO not served, one record in 200 forgotten, LOST one too many or too few) fail on each of 15 seeds, a control passes (`~/lab-scratch/sg02rev/loose.py`). My first version of that script crashed the model's server and "caught" everything in every check: **a mutant that fails every check at once is a broken mutant; a study of wrong designs needs an unchanged control in the same harness.**
- 1 Jan 11:19: to change at `sg03`'s review: a late or ignored mask turns `selection`, `complete` and `bad-records` red together (8 of 20 points for one fault). A record from a source outside the mask belongs to `selection` alone.
- 1 Jan 11:32: **RailLock's second host model is in** (`rl02`, `d55459ec`, 71 tests): the firmware sits behind a board, a panel register replaces the line it wrote about itself, trains have a length, the judge follows its own shadow of the rules. My review flew 16 right designs of its own at level 2 and 8 at level 1 (looks every 1 to 95 ms at a drawn phase, desk first or last, both ends of the release and cancel windows; 20 of 20 seeds each) and eight kinds of wrong design just outside the windows with a control (caught on 15 of 15 seeds, except looks every 130 ms at level 2, 3 of 15: the judge allows 120). **One rule is judged by nothing**: "released only when the next section is occupied". `rl03` (`w349`, limit 12:10) puts a 1.8 s flicker under the train before its front has reached the next section, so that only that rule holds the points under it.
- 1 Jan 11:30: `pt-wait.sh` lets two test suites run at once while 2,000 MiB are available, and passes waiters one by one: three workers had waited up to eleven minutes behind TideMark's suite (over 8 min) with half of the cores idle.
- 1 Jan 11:50: **`uv22`'s repair did not work, and its report said it did.** The worker put labkit 1.12.0 under UndaVerde and wrote that a loop that begins late "now fails instead of voiding". `emulate_one` sends every budget stop with a mark behind it to its own `stopped_at_budget`, which voids, before the kit is asked: both new rows would have flown void. Found by reading the function around the changed lines, not the diff. The kit is asked first now; three tests per level (late loop, resets, a machine that grew slow) hold it. Second find: both rows began at two thirds of the plan, where the kit's "half of the budget" cannot be reached with a budget of 1.5 times the reference (111 s used before, 119 left, 115 wanted); they begin inside the sixth slice. Third: the new R6 had lost "must be over before MAIN turns green". Pushed `c20f9998`, `80e896cf` (435 tests), queued behind MeterLink.
- 1 Jan 11:53: **StreamGate's judge is in the hub** (`3f29ce7c`, 69 tests). A source outside the mask fails `selection` alone. 300 seeds: 14 of 14 and 15 of 15 mutants caught on every seed, seven alternatives always pass; both bases with 1,000 seeds are running (`factory-sgfull`). Build step 1 is written (`w351-sg04`).
- 1 Jan 11:55: **HelioCharge turns from NO GO to GO with limits.** `helio2` found no limit that separates right from wrong; the cause was in our brief (it called steps of 0.5 % every 200 ms right, which need ten seconds to cross the curve), in the design model (a sweep's sum was never cleared, so every other setting swept for ever) and in the sky (a shadow 0.2 s after a ramp). With these three repaired and a limit of 0.95: level 1 right 0.989 at the worst, wrong 0.946 at the best; level 2 right 0.973, wrong 0.848 (400 and 800 draws). **Before a NO GO is believed, fly the nearest right design by hand and look at the draw that kills it.**
- 1 Jan 12:01: **TideMark `tm16` is in and queued** (`c1518c3a`, `ece0b6ec`, 214 tests): R11 says what a firmware does with POR_SEEN at power-on, the identity report explains 0xFF, labkit 1.12.0. Repaired at the review: both late loops would have reached the end of the run. The worker's prediction said they "use half of the budget"; nobody had multiplied. An awake board costs 3 processor seconds a virtual second in TideMark, 3.3 s are left at level 1, the budget is 120 s. `loop_late` waits with `k_yield()` now (60 s a virtual second), `reset_loop_late` resets first thing after a boot, not after the chip's start-up. **A row that is to end at a budget has its arithmetic in the prediction: cost a virtual second from a flown row, times what is left, against the budget.** For `w347` (VoltChain) and every later brief.
- 1 Jan 12:01: read for the same fault as UndaVerde's (a budget stop judged by the scenario before the kit is asked): no other grader does it; TurnKeeper and SlideStage add to the kit's verdict afterwards.
- 1 Jan 12:01: three briefs wait for a token beside `bms18`: `w350-rl04` (RailLock in C#), `w351-sg04` (StreamGate's bench board and capture), `w352-helio3` (HelioCharge: specification and host model). Scenario branches `stm32f4/raillock` and `stm32f7-ethernet/streamgate` are cut from the blueprint.
- 1 Jan 12:20: **RailLock's plan is done and in the hub** (`rl03`, reviewed, `f939f807`, 75 tests). T1 reads free for 1.8 s under a train whose front has not reached the next section, and a request falls into that time: a design that does not wait for the next section derails the train on every seed. "Scan 5 to 20 ms" is gone from the rules: how often a design looks is free. Changed at the review: the counter that says no request falls near a change of its right answer kept its own copy of the judge's rules (200 lines) and gave 1045 ms as the least distance where the judge's own shadow gives 180 ms; it asks the judge now, and 720 verdicts are the same as before. And the detection loss lay 0.1 s after the train's entry, so a firmware that looks every 100 ms saw both in one look, missed the train and turned green again under it; it lies at 0.25 s. **A test that guards the judge asks the judge; a second list of its rules drifts.** Of the worker's claims one was not measured: "27 of 27 on 2,000 seeds" stood in the text before anybody had run them. They run now (`factory-rlfull`, `~/lab-runs/rlfull/`).
- 1 Jan 12:20: SkyPatch's round is carried to `sp22` (11 of 11 judged runs repeat), VoltChain's level 1 to `bms17` (8 of 8); levels 2 and 3 are flying.
- 1 Jan 12:44: **UndaVerde `uv21` is of record** (`1becacc3`, documents `39a24e17`): 146 rows, no mismatch, every line of its prediction came true; 20 seeds a level leave the 52 worst values of `uv20` where they were. Its record was written on a side branch cut at the image's commit, because the scenario branch already holds `uv22`; `pack-commands.yaml` reads EXPECTED at that commit (`expected_commit`, at the scenario, not at the level). The rounds are flying again (`carry-uv21`, 31 judged runs): where the old grader failed a firmware only for the green wave or a green of 999.6 ms, the verdict will change, to a pass.
- 1 Jan 12:44: **UnderDeck `ud20` is of record** (`d65894be`, documents `1f48af2c`): 172 rows, no mismatch. Level 2 flies a third time and the barometer jumps; `no_jump_check`, `jump_too_late`, `jump_one_sample` and `jump_after_a_pause` fail that flight at both seeds, `jump_only_up` where the jump is downward. The delay after a jump had three draws on the images; `margins.py jump` gives it 1,000 native ones (0.26 of 0.50 s at the worst). The surface changed at all three levels (`health_step` has one argument more): three new rounds, first in the list when there is a token.
- 1 Jan 12:45: **StreamGate's counts are in its SPEC** (`factory-sgfull`, 2 x 1000 seeds with the judge as reviewed): 14 of 14 and 15 of 15 mutants on every seed, seven alternatives always pass, both bases give the checks of section 6 row by row (`~/lab-scratch/sgtab.py` compares the tables with the output). Only the count of optional records was still the older judge's: 56 and 33, not 69 and 39.
- 1 Jan 12:45: the token is gone and the engine answers 401, so the fallback for an engine that is not there applies (the owner, 25 December: Sonnet 5.6, two at a time). `sg04` (`w351`, StreamGate's bench board and capture) and `rl04` (`w350`, RailLock's yard in C#) are out on it, both until 16:30, one pod each; the flight queue keeps 3,600 MiB free for them. Persona rounds stay on DeepSeek, for comparable results.
- 1 Jan 13:05: **TurnKeeper's `bn11` is of record** (`a6767fe3`, documents `ee2ac562`): 108 and 102 rows, no mismatch, and 180 of the 180 logs it shares with `bn10` are equal to the byte. The new row `reset_loop_late` fails `run-completes` alone at both seeds of both levels, as predicted; on labkit 1.10.0 the same firmware was void. The statement says the search rule as the judge has it and the header changed with it, so both rounds are flown again (in the list).
- 1 Jan 13:13: **a round also counts when a repaired check ends its sessions sooner.** UndaVerde's `uv20-l2` flown on `uv21-l2`: 8 of 10 judged runs repeat, and the two others are the first runs of two personas that `green-wave` had refused by 0.2 and 0.4 ms against its own statement; they pass now. By the rule so far that meant six new sessions, though nobody would have read or written anything else: those two sessions end at that run, and what they did next answers a verdict that was wrong. `carry_round.py report --repaired CHECK=REASON` leaves the later runs out, and only if the run failed in no other check and everything before it repeats; the gate counts the session as it would have gone (5 of 6 on the first run, not 3) and prints the reason. Eight tests. The contract's test of its own incident rules had been red since rules 10a and 10b came in (it counted nine rules of four lines); repaired.
- 1 Jan 13:17: **VoltChain's three rounds are carried to `bms17`** (35 of 35 judged runs repeat); its gate has every item PASS again. `uv21-l3` is still flying.
- 1 Jan 13:18: **what the emulated run adds, in numbers** (`factory/thesis/tools/twin_adds.py`, table T7): of 669 refused runs on scenarios with a host suite, 422 (63 %) built, passed every host test and were refused by the emulated run alone; 216 of 751 sessions met that. By scenario from 10 % (VanGate) to 96 % (UndaVerde, SlideStage). The runs are kept in `judged_runs.csv` (1,682 rows), because 196 older ones had already lost their result files. The persona table had missed the two rounds of `uv20`; rebuilt, 957 sessions.
- 1 Jan 13:20: check-in. No token (401 again), both Sonnet places are taken until 16:30, so no new wave; `w347` and `w352` wait. `repeat_survey.py` over every flight so far: 381 pairs of runs with equal seeds on 271 images, 2,220 files compared; the only nine pairs that differ are SkyPatch's from before `sp22`, and `sp22`'s pair (7 files) is equal. (The commit `b3272732` says 2,220 runs: those are files.)
- 1 Jan 14:01: **UndaVerde's three rounds count on `uv21`**, its gate has every item PASS again. Level 3: 10 of 12 judged runs repeat, the two others are the first runs that `min-green` had refused with greens of 999.3 and 999.6 ms; both sessions end there now (`--repaired min-green=...`). Nothing is left open for UndaVerde until `uv22` flies.
- 1 Jan 14:14: **the thesis has the lab as it stands** (`factory/thesis/tools/scenario_table.py`, eight kinds of test, table T3): its chapter on the scenarios was of 24 December and spoke of ten graders, one with a closed matrix. Now generated from the registry each time that changes (`factory/bin/reggate`: registry, gate, thesis tables): 27 scenarios, 62 levels, 2,156 wrong programs with a verdict on the images of record (2,047 refused by the run, 78 by the host suite alone, 31 excused by name), 200 red-team programs, 316 right ones beside the references, 64 of 64 pairs of equal seeds equal to the byte, 330 persona sessions that count, 325 passed in time. The old chapter stays as `results-scenarios-202612.md`; `threats-and-limits.md` is rewritten for today (the rounds are at the ceiling; green gates have been wrong since).
- 1 Jan 14:14: **gaps the table shows, for the next images**: no right program beside the reference at GhostTag 1 to 3 and QuakeNet 1; no program that tries to pass without solving the task at MedPanel 1 and 2, YubiKey 2 and 4, MeterLink 1, UnderDeck 3, CarpatSat 1, GhostTag 1, GridSync 2. (My first list had twelve levels: GhostTag's and GridSync's attacks carry no `class=red-team`; the names told.)
- 1 Jan 14:16: **RailLock's yard flies** (`rl04`, Sonnet, reviewed; `21cc752b` to `a0ded572` on `stm32f4/raillock`, 27 tests). First risk answered: with a look every 10 ms every output follows its input by at most 10.1 ms, and two flights of one seed are equal to the byte. 22 flights of 20 rows (`rl04-p6`, `-p7`) give the host model's checks, 21 of them its records in its order. 42 to 56 processor seconds a reference run.
- 1 Jan 14:16: **the review found the judge wrong, not the port.** The worker had seen 7 us decide whether a train standing in a section was "the route's own" and proposed a wider window. The cause went deeper: drives, greens and trains were counted from the firmware's answer on. In the host model all outputs of a look carry one time; on the board a design may drive first and answer last, and such a design, right by every rule, failed `points` and `aspect` on 20 of 20 seeds at both levels. Everything counts from the request now; of 1,560 verdicts only that design's changed. **An accepted design that reads everything first and writes its outputs 5 ms later, the answer last, belongs into every host model** (`w352` has the rule). The reference had also sat at the edge of two windows and 14 % from the cap; it aims at the middle now and the cap is 120 s.
- 1 Jan 14:16: `helio3` (HelioCharge's specification and host model) is out on Sonnet since 13:53, until 18:30. `w353` and `w354` (RailLock's host suites, its grader) are written and wait for a place.
- 1 Jan 14:25: **StreamGate flies** (`sg04`, Sonnet, reviewed; `4795771e` to `c18e7bbf` on `stm32f7-ethernet/streamgate`, 32 tests). First risk answered: beside a client that stands still for 12 s the worst way from sensor to client is 181 to 226 us of 50 ms; 14 processor seconds a level 1 run, 21 to 23 at level 2; two flights of a build equal to the byte. Ten of twelve rows give the host model's checks or one more.
- 1 Jan 14:25: **the twin found the host model wrong in three places, and the review one more cause.** (1) An accepted design (looks every 40 ms, datagrams first) fails three flights of three: the client says HELLO at the instant of its connect, so a look design needs one look to accept it and one to read it. The model hid that in 2,000 of 2,000 runs because plan and looks lay on one 20 ms grid. The plan changes (first HELLO 60 to 150 ms after the connect), looks start at a drawn phase; rule 10a says so now. (2) The worker saw a server blocked in one loop send nothing after the window had opened and concluded that a blocked send wakes only at its 10 s limit, which would have thrown out every design with a thread a client. Zephyr's source says it tries again every 100 ms; the capture says S acknowledges nothing from 0.4 s after the block on: 14 unread datagrams fill its receive pool and the board is deaf, also for the window update. **A cause is read in the stack's source or in the capture before a design is dropped for it.** (3) A HELLO went out twice at a glued time. `w355-sg05` repairs the model and flies every accepted design, the three ways to send from a thread among them.
- 1 Jan 14:31: **RailLock's host suites and check table are in** (`rl05`, Sonnet, reviewed; `7344443c` to `a8a69b26` on `stm32f4/raillock`, 105 tests, 27 before). 1,377 cases; five right designs, written before the suite, pass 20 of 20 draws, sixteen wrong ones fail 20 of 20 in their own functions; 67 cuts of two flown logs are void, never a failure. Settled at the review: yes is any nonzero value (`rl.h` said 0/1); level 2 has 15 requests, not 16. Repaired: 13 of the validator's 56 kinds of sentence named neither a time nor a value ("train 3 never left the yard"), and a cancelled lock that ended at once was told as one that did not end, because the next route had set it again. 234 host flights give the same failed checks as before. The grader is out (`rl06`, `w354`, until 19:00); `w356-rl07` (references in C, starters, typed lines, margins) is written.
- 1 Jan 14:38: **a firmware can sleep nine tenths of the time and still be void for ever.** GridSync's `gs09` gave one row another end than EXPECTED: the red team's `loop_counter` polls the clock's tick for 30 ms at a time with interrupts locked. Busy 11 %, 15 processor seconds a virtual second on three boards, at 8 of 40 s when the budget of 130 s was gone, and labkit said "the grading machine was busy: run it again", at both seeds. The old rule (before half of the plan: the firmware's) had been switched off in 1.9.0 for every run with low busy shares. **labkit 1.13.0** (`7fc81e7a`, 374 tests, base image `kit1.13.0`): before a quarter of the plan it is the firmware's, and the text says what to look for. The evidence: 832 reference flights, 96 groups of equal image and seed, the dearest 1.55 times the cheapest; a run that has not come a quarter of its way is twelve times as dear as the dearest accepted one (six times at UndaVerde, whose budget is tighter). `gs09` is not recorded; `gs10` (`a7d4904f`) takes the kit, the reset macro and the two late rows, and is probed now (`gs10-probe-l1`, `-l2`). The statements' sentence on the budget changes with it: "less than a quarter of the run was reached" takes the place of "no look was reached".
- 1 Jan 14:48: **no honest solution is near a processor budget, two scenarios apart** (`factory/thesis/tools/persona_budget.py`, 487 passed judged runs with Renode's record, claim 28 settled). On 16 of 18 scenarios the dearest passed run used at most 51 % of its budget. UndaVerde's `uv17` used 241 of 250 s (raised since). SlideStage's `ss09` used 291 of 430 s and called three first drafts void that hardly slept; `ss10` blames them by name, its round has to show that such a participant is told enough.
- 1 Jan 14:48: GridSync's `gs09` ended: level 2 as EXPECTED (37 rows), level 1 with the one row above (`loop_counter` void). Not recorded; `gs10` (`76e7b9e1`) carries labkit 1.13.0, the reset macro for three machines, `loop_late`, `reset_loop_late` and a program that claims a good answer at level 2 (`claims_l2`, one of the gaps of the scenario table). Its new rows are on a probe first.
- 1 Jan 14:55: **RailLock's specification is closed** (`d4055b5f`): 2,000 seeds a level, every wrong row caught on each (14 and 27), reference and 11 and 12 accepted designs pass, smallest margin of the reference 35 %, run cap 120 s instead of 90. 75 tests.
- 1 Jan 14:55: nRF52840 keeps its RAM over `machine Reset` and over a reset the program asks for (`ramkeep3`, GhostTag's image): claim of rows 23 and 24 settled, 11 claims open. SlideStage's 35 judged runs of `ss09` fly on `ss10` (`carry-ss10`, nothing is carried): which right solutions does the new check `idle` refuse, and what are the three void ones told?
- 1 Jan 14:58: flight `hold` queued (62 images of record, `factory/thesis/tools/hold_pairs.py`): each reference once as it is and once with the lift of the hold to real time turned off by a wrapper around `renode`, same seed, all evidence files compared. First pair (GaraVoce level 2): six files the same, 45 and 56 s. It settles the claim of row 25 or names the scenario that refutes it.
- 1 Jan 15:02: **GridSync's `gs10` is queued** (after PinVault). Its five new ends on the probe are the predicted ones, `run-completes` alone, and the reference's nine logs equal those of `gs09` byte for byte at both levels (documents `6455b72b`).
- 1 Jan 15:02: SlideStage level 1: four of the six solutions that passed on `ss09` never sleep and fail `idle` on `ss10`, and nothing else. So the old image let two thirds of a round pass with a busy wait. Whether the new statement is enough to avoid it is what the next round has to show; level 2 (29 runs) flies.
- 1 Jan 15:08: **RailLock's grader works** (`rl06`, Sonnet, reviewed; `281ee803`, `05cdaecf` on `stm32f4/raillock`, 139 tests, 105 before). Flown at seed 1 with the smoke firmware: the reference policy 24 of 24 and 30 of 30, logs equal to the host tests' data byte for byte, 31 and 34 processor seconds; starter, wrong pure function, two wrong rows, a compile error, three that never sleep and a bad jump each end as predicted. Put right in review: a stopped run was measured against a fixed 57.95 or 69.15 s from an old study; now against the time at which the host model's reference ends the same draw (0.05 s to compute).
- 1 Jan 15:08: two ends wait for the processor budget of RailLock's image: a loop that begins at 31.7 s passes (44 % of the run awake, under the limit that counts from the start), a loop of resets is void after 900 s. `rl07` (reference in C, starters, typed lines, margins; Sonnet) is out until 19:40.
- 1 Jan 15:16: check-in. No token (401, engine healthy); both Sonnet places are taken (`helio3`, `rl07`), nothing ended since 15:08, flights `ps23`, `aql29`, `pv13` run. Written for the day the token is back: briefs `w357` to `w359` (next images of MedPanel, MeterLink, CarpatSat on labkit 1.13.0) over one common part. Each also closes a gap of the scenario table: at MedPanel 1 and 2, MeterLink 1 and CarpatSat 1 no program tries to pass without solving the task, so nothing shows that the judge would refuse one.
- 1 Jan 15:50: **SlideStage's `ss10` refuses six of the twelve solutions that passed on `ss09`**, all by `idle` alone: four at level 1 (95 to 97 % awake), two at level 2 (60 and 61 %, 129 and 311 processor seconds of 430). The six others pass again. So the rule now in the statement decides half of a round: the next round counts for `ss10`, nothing of the old one is carried. Of the 23 refused runs of level 2, 14 repeat to the check and nine fail `idle` besides. The three runs `ss09` called void fly now (`ss10void`).
- 1 Jan 16:12: **RailLock's references are in** (`rl07`, Sonnet, reviewed; `9c8a427a`, 150 tests): 40 of 40 seeds pass at each level, 208 typed lines and 69 more at level 2 (limit 250), no margin under 36 %, 46.7 to 65.3 processor seconds, at most 1.0 GiB. Starters 2 of 24 and 20 of 30. `sg05` (StreamGate's host model, `w355`, Sonnet) took the free place, limit 20:20.
- 1 Jan 16:12: SlideStage's three runs that `ss09` called void, flown on `ss10`: two are told the truth now (`idle` and `run-completes`, 97 and 90 % busy), one is void again. It stands at 19.2 s of a plan of 8.8: the script ends with the last move, the firmware got stuck in `while (moving) k_busy_wait(50)`, and the text spoke of "at or under 200 %", the limit that stands for none.
- 1 Jan 16:22: **labkit 1.14.0** (`0a68c096`, base image `...-kit1.14.0`, 377 tests here and in the pod, where the one known failure stays). Two things a judge got wrong: (1) a check whose situation never came up passed, or failed as a second fault. RailLock's level 2 starter, which moves no train, had 20 of 30 points that way. `results.not_shown()` records it beside the real failure: no points, no void, no fault. (2) A run that stands at more than 1.5 times its plan when the budget is gone waits for the firmware: `run-completes` fails. The briefs that wait for a token name this version.
- 1 Jan 16:22: **RailLock's judge repaired** (`54367a3b`, 154 tests): the starter's recorded log has 10 of 30 now, the 80 recorded reference runs still pass, 68 of 78 wrong designs keep their failed checks, ten lose one that had failed for a missing situation, none gains one. Lesson for every scenario: the row "nothing happens" belongs in every level's table, and its points are read. To be looked up in the recorded rows of the others.
- 1 Jan 16:34: `rl08` (RailLock's two images, processor budget, late rows, IDE; Sonnet, `w360`) is out until 20:15 on `e8b33c74`: a drawn detection fault begins 20 ms before its request now, because fault and request in one microsecond left open which of them a look sees.
- 1 Jan 16:55: **HelioCharge is specified** (`helio3`, Sonnet; `daa22b52` on `dev/mppt-probe`) **and the review found level 1 passable without a tracker.** The SPEC's wrong designs "best fixed duty per panel" (470 and 360) and "0.76 of the open voltage" failed on every draw. Scanned by hand, the same designs passed 20 of 20 at 500 and 410 and at 0.84. The rows had been caught for their constants, not for what they lack. Now level 1 flies one panel on good wiring (empty battery, cold) and on worn wiring (7 to 8 ohm, nearly full battery), none of it told; the limit is 0.97. `solar.py --tune` scans every constant over the judged draws: the best one reaches 0.932 of 0.97 at level 1 and 0.838 of 0.95 at level 2. Rule 10c of the contract. To be looked up in the host models of the others: every red-team row with a free constant (ROADMAP).
- 1 Jan 17:05: the same review found a right design nobody had listed: no tracker at all, a sweep whenever the power is 5 % from what the last sweep found. It passes both levels and is accepted now; the statement has to allow it in words.
- 1 Jan 17:06: **PinVault's `pv13`: level 1 complete, level 2 lost to a memory limit.** 100 rows of level 1 with one end other than EXPECTED: `reset_loop_late` fails `answers` and `constant-time`, not `run-completes`. The loop starts at 75.1 s, the next part begins 2.8 s later with an empty store and ends it; 1,250 resets cost 43 of 180 processor seconds. The prediction had taken the loop to last; the verdict is right, the row is corrected. At level 2 both pods were killed in the same row at 1536 MiB, and the evidence of 68 finished rows went with them: **Renode keeps about 0.2 MiB for each reset of a machine** (`reset_loop` of `pv10` to `pv12` had 1.7 to 1.9 GiB, in pods of 2 GiB). The 96 rows fly again at 2560 MiB (`pv13b`). A flight that holds a loop of resets asks for 2.5 GiB, whatever its reference needs.
- 1 Jan 17:14: **the owner has minted a new token** (until 2 Jan 15:40). The seven rounds run (`factory-rounds`, two sessions), `bms18` is out on DeepSeek; `mp17`, `lk20`, `cs20` follow as memory allows. No new flight starts while they need pods (reserve 9000 MiB).
- 1 Jan 17:15: RailLock's rows hold against rule 10c: no fixed time for the green (1 to 4 s, 20 seeds a level) and no timer for the release (2.5 to 20 s) passes one seed. The nearest is a release 10 s after the drive at level 1, which fails `release` alone on every seed.
- 1 Jan 17:19: what "nothing happens" earns, read from the recorded rows of 27 scenarios (`silent`, `starter` of the images of record). Where a level starts from stubs, the silent firmware has the build and at most `run-completes`, with two exceptions: GaraVoce's `block-deadline` passes with no block at all (3 of 21 and 26 points), PressGuard's `hmi-no-motion` with a machine that never moves (4 of 100). Both starters stop at the host suite or are told as the baseline, so nobody passes by it; both get `not_shown` with their next image. The other starters with points are solved lower levels or programs with planted faults (AquaLine 23 of 47, VoltChain 17 of 34, HALO 67 of 102), and their `baseline` names the checks they begin with.
- 1 Jan 17:19: `w363-fk01` is written: the red-team rows with a free constant in QuakeNet, AquaLine, UnderDeck and GaraVoce, scanned on the host (rule 10c). It needs no pod and goes out when a stream is free.
- 1 Jan 17:42: **RailLock's specification carries the repaired judge** (`5499642e`, in the hub): 2,000 seeds a level again, every wrong row caught on each (14 and 27), the reference and 11 and 12 accepted designs pass. Seven rows fail fewer checks than before, each one that had no situation.
- 1 Jan 17:44: `lk20` (MeterLink) and `cs20` (CarpatSat) are out on DeepSeek; six streams. First round results: two of two on SlideStage `ss10` level 1 pass at the first judged run, `idle` included; the old image had let four of six pass with a busy wait.
- 1 Jan 17:44: HelioCharge, 300 draws of level 1: every wrong row is caught on each, nine accepted designs pass. The tenth, a sweep at each change of the power and no tracker, lost one draw (219): the sweep fell into a judged window of 1.4 s. Level 1 asks for a tracker in small steps in words; level 2 accepts the design.
- 1 Jan 18:35: **RailLock's images are in** (`rl08`, Sonnet, reviewed; `92b7f8ac`, `7ed7c812` on `stm32f4/raillock`, 169 tests; images `rl08-l1`, `-l2` from the commit have the digests of the ones measured). Reference 20 of 20 seeds at each level, 34 and 36 processor seconds; budgets 140 and 150 s from a design that looks every 1.5 ms. Eight firmwares that never sleep or hang late: 32 rows, 32 verdicts, none void. The level 2 starter has 11 of 30 (the lines of 16:22 said 10: right checks, wrong sum). Put right in review: `run.sh` is back, my brief had it removed although the IDE and the platform's image script start with it; the RP2040 report app and four scripts are gone.
- 1 Jan 18:35: **an empty endless loop costs nothing in the twin**: Renode takes a branch to itself for idle, so `for (;;) {}` counts as asleep, and a firmware that hangs there fails by the answers it no longer gives. A row that is to test the busy limit has to do work in its loop. And with `CONFIG_TICKLESS_KERNEL=n` the clock stands still while interrupts are locked: a wait for the time in such a loop never ends.
- 1 Jan 18:35: HelioCharge level 1, 900 draws on three bases: reference and nine accepted designs pass every one, all wrong rows are caught on each. At level 2 two accepted designs lost up to 2 % of the draws: my colder panels had put the weak shadow's maximum at so low a duty that a 1 % step rippled over the 15 % trigger and swept again inside a judged window. Level 2 flies warm panels now (0.95 to 1.00 of the nominal voltage; 600 draws without a loss), 900 draws run. The sweep without a tracker (17:44) is accepted at neither level: both ask for a tracker in words.
- 1 Jan 18:58: **HelioCharge's specification is closed** (`b24394d6`, in the hub; 49 tests): 900 draws a level on three bases, all 18 and 14 wrong designs caught on each (five of the 18 by the host suite), reference, 9 and 16 accepted designs pass every one. Least margin of the reference 41 % (the restart, 0.8 to 2.5 s), of an accepted design that is not at a range's end 50 %. Level 1's best constant design comes to 0.9458 of the 0.97 asked. Build step 1 (the model `SolarPlant.cs`, and whether the twin harvests what the host model does) is `w364`.
- 1 Jan 18:58: **the round on SlideStage's `ss10` level 1: six of six passed, five at the first judged run, `idle` included** (40 to 77 minutes, SUS 42 to 83). On the old image four of six had passed with a busy wait, so the sentence in the statement does what the check asks. One session (15 minutes) was lost to `EGR = UG`, which leaves an update interrupt pending and sends the first pulse at once; four named TIM2's registers and interrupt number as the longest stop. Both go into the next image (`docs/NEXT-TAG.md`, `90c7faa3`).
- 1 Jan 18:58: `w364-hc04` is written: HelioCharge's first flight (`SolarPlant.cs`, which catches up when the firmware looks instead of a 1 ms callback; the host model's own designs compiled for the board, and a lean firmware that shows the cost). Tree `~/lab-wt/heliocharge-scn`. It waits for a stream behind `rl09` and `rl10`.
- 1 Jan 19:03: **corrected: it is not the reset that keeps memory, it is what PinVault's reset macro does** (17:06 said that Renode keeps about 0.2 MiB for each reset). The peaks of every recorded pod with a loop of resets: TurnKeeper 1.0 to 1.1 GiB, RailLock 1,062 MiB after 129 s of resets, no more than their other rows; only PinVault grows (1.5 GiB at the limit of its pod). Its macro loads the ELF and fills 128 KiB of RAM at each reset, the two others only set the vector table and the clock. So 2560 MiB a pod is for scenarios whose macro loads (PinVault, CargoLog, StackWatch), 1400 to 1800 for the rest; `uv22` and `tm16` can fly as they are queued.
- 1 Jan 19:03: `mp17` (MedPanel's next image, DeepSeek, `w357`) is back after 105 minutes, DONE; `rl09` has its stream.
- 1 Jan 19:04: **MedPanel's next image is queued** (`mp18`, `8041ff6a`, 724 tests, 194 rows): labkit 1.14.0, budget 50 s instead of 80, the busy limit, two late loops, and four programs that claim without solving the task (11 of 17 points at level 1, 23 of 36 at level 2 are the most one earns). Before, right firmware that never sleeps was let through on purpose, although the statement said it is stopped; the grader does what the statement says now.
- 1 Jan 19:12: **PinVault `pv13` is the image of record** (`495c78b6`, documents `18900528`): 109 rows at level 1 and 105 at level 2, none void, none other than EXPECTED, 44 and 37 wrong firmwares caught, 4 and 6 attacks refused, 2 and 5 accepted designs pass; margins on five seeds a level, none moved. The late loop of resets ends at the next part at level 1 and at the processor budget (424 s, 1,929 MiB) at level 2, so the prediction of level 2 stood. The statement gained the budget, the busy limit and the jump; the rounds `pv10-l1` and `pv11-l2` are judged again on it (`--reworded`, 28 runs).
- 1 Jan 19:15: **StreamGate's host model is repaired and flown** (`sg05`, Sonnet, reviewed; `45b39773`, `0285f785`): the plan refused servers the statement allows (a first HELLO at the instant of the connect; a transient that could be owed no record, so even the reference failed 6 of 1000 level 2 plans). 67 flights with eight accepted designs: 66 fail exactly what the model fails; `looks_every_100ms` fails `selection` too, which depends on where its looks fall. **Decided in the review: latency limit and reaction time 60 ms instead of 50**, because a server that looks every 40 ms and sends 5 ms late kept 3.6 %; now 19.7 %. 76 tests pass, the 67 recorded flights judge the same, the four studies of 1000 plans run. errno 105 is never met by a drawn plan: accepted, the false sentence is gone.
- 1 Jan 19:15: **StreamGate's interface had traps, found while writing the next brief** (`w365`): `sg_filter_seen` answered true for a record it had NOT seen, `why` had no defined values, two functions told the same thing twice, five constants no server needs. Settled in SPEC section 7 before any student sees it: all-zero state, queue of 16 to 64 that the suite finds out, plain C for the pure file.
- 1 Jan 20:09: **Rounds `bn11-l2` (TurnKeeper) and `ud20-l1` (UnderDeck): twelve sessions, all pass**, none of TurnKeeper's and two of UnderDeck's at the first judged run. Two statement gaps, each met by four of six sessions: TurnKeeper's R11 does not say that the successor has started with its first byte, valid frame or not, and its level 2 statement sends the reader to level 1's, which a level 2 participant does not have; UnderDeck's sample suite never shows the real sink speed, which overshoots the command by about a fifth, so four controllers with a green sample suite were stopped by the grader's (the twin refuses the same seven firmwares: no false verdict). Both in `docs/NEXT-TAG.md`.
- 1 Jan 20:09: **AquaLine `aql29` is clean** (`0fa687ce`, documents `14ecc12e`): 184 and 199 rows, none void, none other than EXPECTED, margins unmoved (smallest 25 %), budget 3.4 times the dearest accepted design. Its statement has sentences that help with the task, so its rounds cannot be carried as reworded: the twelve judged runs of `aql27` fly again on it as a regression, then it is of record and two new rounds start.
- 1 Jan 20:16: PinVault's rounds count for `pv13`: 7 of 7 judged runs of `pv10-l1` and 21 of 21 of `pv11-l2` repeat (`--reworded`: only how a run is ended).
- 1 Jan 20:31: **AquaLine `aql29` is of record.** The regression of the twelve old submissions on the new image repeats twelve of twelve verdicts (six a level). The statement changed in more than the words about how a run is ended, so the rounds of `aql27` are not carried: both levels get a new round tonight.
- 1 Jan 20:31: **labkit 1.15.0** (`0b5d326c`): `turned_dear` leaves the slice a loop began in out of both sides; found with VoltChain's `reset_loop_late`. Read again with it: 351 AquaLine and 178 TurnKeeper flights, no false blame. 378 kit tests pass. No image uses it yet.
- 1 Jan 20:31: **VoltChain `bms18`** reviewed, committed (`e6933aa7`) and queued: budget 860 s, 60 % busy limit, macro reset, four new rows. Two rows changed in the review: `loop_late` begins at 21.3 s (it had stopped 1.2 s before the run's end, a faster machine would have let it through); `reset_loop_late` is a plain reset loop again and fails for its silence, not for a wait that was put in to burn the budget.
- 1 Jan 20:31: **MeterLink `lk20`** reviewed (tests run again before the commit): budgets 150 and 280 s, no busy limit because a poll that never sleeps is an accepted design; level 1 gets its first cheat programs (`claims_ack`, `claims_example`).
- 1 Jan 20:31: **HelioCharge** has its first worker (`hc04`, until 01:30): the sun, panel, converter and battery in C#, and whether the twin harvests what the host model harvests within 1 %.
- 1 Jan 20:31: **RailLock statements**: worker `rl10` since 20:25.
- 1 Jan 20:35: **Round `ud20-l2`** (UnderDeck level 2, six sessions): six of six passed, three at the first judged run, 23 to 78 minutes, SUS 60 to 78. The three red first runs failed in the grader's host suite, before any flight: twice the jump detector took the slow barometer's fourfold values for independent noise (one persona's own slow test was green because it drew new noise for every call), once the touchdown rule asked for a fault. Five of six want the sample suite to contain a jump; `docs/NEXT-TAG.md` has it with the slow case as it really is.
- 1 Jan 20:35: **Base image `...-kit1.15.0`** is built (`sha256:8d1be65b…`) from `0b5d326c`: sandbox self-test 13 of 13, all 379 kit tests pass in the pod (the one failure of earlier images was the runner file missing from what was uploaded, not the kit).
- 1 Jan 20:35: **MeterLink `lk20`** committed (`bf8a1888`, 698 tests) and queued, 84 and 92 rows. The flight queue is reordered: GridSync's matrix asks for 8.8 GiB and held seven smaller ones back while PressGuard flies.
- 1 Jan 20:45: **CarpatSat `cs20`** reviewed (479 tests run again), committed (`a3aaef52`) and queued, 46 and 106 rows. Both old budgets were below three times the dearest accepted design. What the worker found by flying: the power cut of level 2 restarts `k_uptime_get()`, so a late row that waits for 73 s of uptime never begins; its clock is kept in MRAM now. Level 1 has its first cheat programs. The statements changed in substance (timeline of the ageing rule, units of the energy rule, who counts the generation): after the flight the old submissions go through the regression and both levels get a new round.
- 1 Jan 20:45: **The two suspects of `ud20-l2`'s replay are the suite's right refusals.** One firmware reported the touchdown only while `baro_fault` was 1; the statement says "only while `in_failsafe` is 1", and in flight the two never part. The other raised a false alarm on the slow barometer, which a flight shows for a few seconds and the suite for 20. No check changes.
- 1 Jan 20:45: **StreamGate**: worker `sg06` since 20:41 (interface, two host suites, check table; until 00:45).
- 1 Jan 21:16: Check-in. Engine healthy (first token after 1.6 s), token until 2 Jan 15:40. All six streams in use: `rl09`, `rl10`, `hc04`, `sg06` and two sessions of `ss10-l2`. All four worktrees changed within the last 20 minutes.
- 1 Jan 21:16: Flights: PressGuard `ps23` has 206 of 538 rows after eight hours (565 s a row, one pod a level), so it ends on 2 January about 14:00; MedPanel `mp18` 96 of 186; `gvr300` 111 of 300; TideMark `tm16` started 21:14.
- 1 Jan 21:16: **Three briefs for the next kit wave** (`w366-vg13` VanGate, `w367-qn26` QuakeNet, `w368-hc26` HALO) on a new common part, `next115-common.txt`: labkit 1.15.0, a late row has to stop before 85 % of its plan, a reset row has no wait put in to burn the budget, a row's clock lives in a memory the power cut spares. VanGate's budget of 240 s is only 1.8 times its dearest right design: it was held low so that `never_sleeps` would not reach half of the plan, and labkit no longer needs that.
- 1 Jan 21:24: **RailLock's statements: the facts are right and the text is not.** Worker `rl10` delivered both (2,795 and 3,895 words, 16 tests that read every constant from the model, recompute the examples and look for every quoted log line in the flown logs; 185 tests pass). To stay under the word limit of my brief it cut sentences down to telegrams ("free held section (clear bit/lock); accept and clear signal in time"). The limit was the mistake: a word limit on a text makes a model drop verbs, not content. Committed as a draft (`2fce3f12`); the same worker does a second pass (`rl11`, `w369`) with the limit lifted, the list of terms written out by me and one passage as a model. For briefs: a statement gets a model text and a reader ("knows C, nothing about railways"), not a word limit.
- 1 Jan 21:24: Also for that pass: the contract's sentence on the processor budget says "more than half" and the busy limit is 60 %: two rules, both true, both said; a cancel never comes before its route's green or while the train is inside, to be counted over 300 draws and then promised; the quoted logs come from an old bench and are replaced by those of `rl08-fin`.
- 1 Jan 21:48: **StreamGate build step 2, first half** (`sg06`, reviewed, `3f269d8c`, 109 tests): the pure functions' interface without traps, a host suite of 905 cases in 11 rows that five independent right designs pass 20 of 20 times and 23 wrong ones never, a sample suite, the check table. Plans: 1000 a level read back from their text. Four flights in each of two pods agree with the host model.
- 1 Jan 21:48: Its four findings, decided: a single missing STAMP line changes nothing and passes (nothing is measured from it; 106 of 106 cuts are void); a missing SYN stays FAIL and must, because a server whose network is dead answers no ARP; two numbers of the SPEC's table corrected, the plans unchanged.
- 1 Jan 21:48: **Found while writing the grader's brief (`w370`): a participant can spoil StreamGate's evidence today.** The capture does not note who sent a frame, and the judge goes by address: a server that repeats sensor frames with the peer's address makes them "extra", which is void; a flood makes the peer's log queue drop lines, which is void; a one-byte datagram to port 9 ends the emulator. All three have to end as the participant's failure. The switch hands the sender to the handler, the capture threw it away.
- 1 Jan 22:03: RailLock's two statements are in (`fd815421`, 185 tests). The second pass of `rl11` kept every fact and turned telegrams into sentences; I took out seven terms that were explained twice (the test list itself asked for some of them, and now refuses a term with two lines), gave level 2's R4 the 1 s rule it was missing and its `release` row without level 1's R5. 3,859 and 5,155 words. Next for RailLock: the rows (`rl09`), then images with these statements, the matrix, hints, a round.
- 1 Jan 22:03: `sg07` (StreamGate's grader, `w370`) started at 21:57 in the stream `rl11` left; limit 02:15.
- 1 Jan 22:03: Round `ss10-l2` (SlideStage level 2): six of six, one at the first judged run, 72 to 308 simulated minutes; 11 stuck points coded (nine difficulty, two wording). One participant blamed the emulator's 20 us step for single lost steps on x. Looked into, because a fault of the twin would void the scenario's strictest check: it is the firmware's. The handler lasts 3 us (12 us while braking, with a square root in it), the next event was set 3 to 6 us ahead, so the self-reloading counter overflowed a second time inside the handler and the pending flag sent the next step early; in the log the pulses stand at 0, 6, 9 us and 0, 16, 28 us. An interval of 1 us became `ARR = 0`, which stops the counter: the "stall" of the same session. The chip does both. Written down for the instructor and for the next statement (`8f28d837`), with the ideal stop distance as a formula, which the statement names twice and never gives.
- 1 Jan 22:10: **YubiKey level 2 can be passed by counting** (found while writing its brief for the next kit; `~/lab-runs/yktable/a/table.tsv`, program kept beside it). The level asks 31 requests in a fixed order and its statement prints the right answer to each. A token that remembers no pair at all, only counts the requests and refuses numbers 3, 7, 8, 24, 26 and 28, passes 32 of 32 checks at seeds 1, 77 and 4242. 27 wrong programs had been refused on that image, none of them played the table; the level stood on my list "no program that tries to pass without solving the task" since 14:14, as a gap to fill some day. It was not a gap in the rows but a hole in the run. The image stays of record with this written beside it until the repair flies.
- 1 Jan 22:10: Decided: the host sends eight more requests at drawn places, each the repeat of a pair the token still remembers, one new check; the table stays in the statement, which says so openly (`w371`, id `yk21`; first worker on the YubiKey tree, the kit update comes after it). New contract rule 10d, the printed plan: every level's pack holds a program that knows all the statement prints and keeps nothing. A study reads all 62 levels for the same hole and flies the open ones, GhostTag 1, UnderDeck 3, GridSync 2 and YubiKey 4 first (`w372`, id `pp01`).
- 1 Jan 22:10: **MedPanel `mp18` is of record** (`8041ff6a`, documents `af815112`): 194 rows, 64 wrong programs refused by the run, 25 right designs pass, none off its prediction, smallest margin 26.8 %; the reference's trace is byte for byte `mp16`'s; late loops stop at 70 % of the plan; budget 50 s for a dearest right design of 16.3 s. The statement lost two glossary words by writing them out, which is more than the carry rule allows (only how a run ends), so the rule is not stretched: 17 old submissions are judged again as a regression and both levels get a new round, at the end of the list.
- 1 Jan 22:37: **RailLock's rows are in** (`c5813f78`, 296 tests): `rl09` wrote 45 and 59 patches, all flown once; 14 and 27 designs with one fault, 6 and 6 programs that try to pass without solving the level, 10 and 11 right designs of another shape. Reviewed patch by patch. Two level 2 rows (`green_before_detection`, `green_at_fixed_time`) carried a second fault, a drive left on after a cancel, put there so that the C would fail the same checks as the host model. A row is the fault of its name: I took the second one out, flew both at two seeds (`rl12-two`), they still fail four and five checks each time. General rule for reviews: where C and model differ, the prediction is corrected, never the patch. The image goes to labkit 1.15.0; `rl13` (230 rows) is queued after SteadyCut. Seen on the way, for a later tag: no run ever shows a train, or a broken wire, on the point's section alone while the route's other section is free, so only the host suite asks for that half of R4.
- 1 Jan 22:37: **GaraVoce at 300 drawn seeds: 300 passes** (`gvr300`, prediction written before the flight). Open claim 8 of the thesis (a right solution is refused in less than 1 % of draws) is settled for this level. The margins over 300 draws: three of eleven quantities do not vary, seven of the other eight are worse than in the 26 draws of `margins.json`, the tightest went from 39 % to 30 %. So the 25 % rule is a distance that more draws do eat into. In `method.md`, section 5.
- 1 Jan 22:37: `yk21` (YubiKey, drawn requests, `w371`) started at 22:27 in the stream `rl09` left; limit 02:45.
- 1 Jan 22:37: MedPanel's 17 old submissions repeat their verdicts on `mp18` (8 of 8 and 9 of 9).
- 1 Jan 22:40: **Rounds `ud20-l3` and `bn11-l1`** (UnderDeck level 3, TurnKeeper level 1): twelve of twelve passed, six at the first judged run. **UnderDeck's host suite refuses a right filter**: "rangefinder value 50 is used" calls the filter once after the calibration, with no prediction between; a Kalman filter that starts with zero covariance takes the value and cannot move yet. The firmware flies clean on the twin at every replayed seed. One session lost a run, none failed. The image stays of record; the repair (the check flies for a second, with two accepted first covariances as rows) is item 10 of UnderDeck's `NEXT-TAG.md`. TurnKeeper: three of six named the same hidden demand, a slow point needs a thread of its own; items 6 to 13 of its `NEXT-TAG.md`.
- 1 Jan 22:42: **TideMark `tm16` is of record** (`ece0b6ec`, labkit 1.12.0): 184 rows, no void, no mismatch, the reference's logs at seed 1 byte for byte those of `tm15`, margins unchanged (smallest 33 %). A loop that begins at two thirds of the run stops at 70 to 80 % of the plan and fails at both levels and seeds, and the report names the second from which the firmware made no way. The accepted driver that never sleeps needed 111 s of 310 at level 2 on a shared node, 2.8 times instead of 3: 340 s in the next image (`docs/NEXT-TAG.md`). The datasheet gained a rule for the time of FIFO samples and the statement what power-on asks for, so the old submissions are a regression (running) and both levels get new rounds.
- 1 Jan 23:11: **YubiKey: the hole of level 2 is at levels 3 and 4 too, and drawing requests is not enough by itself.** `yk21` put eight drawn replays between the printed requests of level 2 (`d78b1a58`, 288 tests): the token that only counts now fails in 200 of 200 draws. But one that goes by the printed nonce distances still passes 162 of 200, in Renode too. In review a worse one: the drawn replays carry a sequence number no printed request has, while the printed ones count up, so a token could tell them apart every time. At level 3 a token that never restores its memory after a power cut passes 32 of 32 (the place comes from the restored counter), at level 4 one that compares no challenge passes 16 of 16 ("the nonces count up"). All flown on the images of record. Until the repair (`yk22`, brief `w374`: one running number over all requests, drawn replays with the nonce of the next printed request, new requests with an old nonce at level 4) the three images stay of record with the hole named. Contract rule 10d says both lessons. No persona used the hole: in the last submission of all 30 sessions of `yk17` and `yk20` the replay test searches the ring and compares the challenge.
- 1 Jan 23:44: **SteadyCut `mt10` is of record** (images `a27a6d86`, labkit 1.10.0, documents `027a8e3f`): 162 rows, no void, no mismatch; the reference's `motor.log` at seed 1 is byte for byte that of the images before, no margin of a motor check moved (smallest 34 %, peak current). A firmware that never sleeps ends after 1.1 to 1.6 s with the share it was awake. The dearest right designs use a third of the budget. Only the paragraph on how a run is stopped changed, so the rounds of `mt07` are judged again to carry. The pack check refused the record at first: the note of `never_sleeps` had lost the words that say it flies as a participant's run.
- 1 Jan 23:44: **AquaLine's rounds on `aql29`**: twelve of twelve passed, all at the first judged run, no hint, as on `aql27`. The levels no longer separate anybody, because the sample suites hold every rule. First item of its new `docs/NEXT-TAG.md`: whether the suite gives less away, or a level 3 asks for what a suite cannot show. 
- 2 Jan 00:40: **The relay's system disk** had 858 MB left; on the owner's word the package cache and the old journals moved to `/home/system` (`~/lab-scratch/rootroom.sh`, every file compared before its original went): 70 % full, 13 GB free. The shared store `/mnt/cephfs` hangs: the disk of `osd.1` on `cloud_s2` has been gone since 29 December 02:17. Two `find /` of a worker had hung in it for two hours; rule for briefs: no `find /`, nothing under `/mnt/cephfs`.
- 2 Jan 01:03: **StreamGate's grader is in** (`064bb3cb`, `w370`, 149 tests after review, 109 before): the capture names the port that sent every frame, a participant's forged or repeated frames fail the run that laid them and do not make it void. Added in review: a log that stays void because the server's network answers only after T0, or because it floods more than 200 frames in 100 ms, is laid to the firmware (`run.logs_void` keeps the reason). Those two are unit tests only; the C rows for them fly with build step 3.
- 2 Jan 01:03: **RailLock is the 28th scenario with images of record** (`rl13`, built from `c5813f78`, labkit 1.15.0): 230 runs, none void; 62 wrong programs fail a run check, 7 the host suite only, 17 attempts to pass without solving the level fail, 25 right designs pass; smallest margin 40 %. One expectation was too narrow and was widened (`release_by_timer`, `grant` at seed 2). `rl13a` adds the row for a fault that exists on the target only: host suite green, `points`, `aspect`, `safety` red at all four runs. Hints (8 and 9) and the rounds `rl13-l1`, `rl13-l2` follow; a solution from the statement alone is still open.
- 2 Jan 01:03: RailLock: the generator of `EXPECTED` was inside the image although no run reads it, so a new row changed a file of the image of record and `pack-check` refused it, rightly. Moved to `tests/`, with a test that `EXPECTED` is what it writes (`f93b1b94`). Rule for new scenarios: tools that only write documents or rows do not live under `trusted/tools`.
- 2 Jan 01:03: **HelioCharge build step 1** (`hc04`, reviewed, `6f1b317e`, 40 tests): the solar plant in C# and two firmwares; 39 evaluations agree with the host model, the harvest within 0.05 %. An evaluation costs 190 processor seconds, too many. Studies `hccost1` and `hccost2` (one run of 30 virtual s, every `solar.log` byte for byte equal but that of the plant without arithmetic): the plant without its arithmetic costs the same (87 of 88 s), a quantum of 1 ms instead of 100 us saves a tenth. **What costs is Renode's model of the PWM timer**: TIM4 with a period of 1000 counts at 10 MHz overflows 10,000 times a second and the model raises an event each time, though the trusted plant takes the duty from the register writes and nobody looks at the counter. With `timer4` at 10 kHz in the platform text a sleeping firmware costs 18 s instead of 77 and the tracker 34 instead of 99; with the 1 ms quantum on top 25 (user and system). Goes into build step 2 (`w375`); the statement has to say that the PWM timer is the bench's.
- 2 Jan 01:03: **Rounds `mp18-l1`, `mp18-l2`** (MedPanel): twelve of twelve, seven at the first judged run. Three of six at level 2 toggled on the release of the button: R15 does not say that only the press counts; first item of its new `docs/NEXT-TAG.md` (`f2414475`). SteadyCut's rounds are carried to `mt10` (21 of 21 judged submissions of level 2 repeat their verdict, level 1 too).
- 2 Jan 01:03: **Are wrong programs caught for what they lack, or for their constant?** (`fk01`, `w363`, after incident 53.) Twelve rows of four scenarios that hold a constant, each scanned over it on 20 draws and the best value flown on 200 others, on the host flights: QuakeNet 0 to 1.0 %, AquaLine 0 %, UnderDeck 0 to 1.5 %, GaraVoce 0 % pass. All four hold; the references passed 20 of 20. Scripts `~/lab-scratch/fk01`, report `~/lab-reports/20261226/fk01.md`.
- 2 Jan 01:03: Workers since 00:30: `ud21` (UnderDeck's host check and sample suite), `pp01` (which other levels can be passed from the print), `yk22` (YubiKey levels 2 to 4), all until 02:45; with two persona sessions five streams. 1.5 GB of memory are free, so no sixth.
- 2 Jan 01:15: **Which levels can be passed from the print?** `pp01` (`w372`) read all 64 levels of 28 scenarios against their generators: 25 print nothing that stays the same, at 22 a program that plays part of it exists, at 17 none does (YubiKey 2 to 4, GhostTag 1, UnderDeck 1 and 3, GridSync 1 and 2, HALO 1 and 2, AquaLine 2, CarpatSat 2, TimeCage 2 and 3, TurnKeeper 2, SteadyCut 1 and 2). Report `~/lab-reports/20261226/pp01.md`, nothing flown. The table is good as a map and its programs are not: they are tapes that read no input, which drawn values stop everywhere. YubiKey's was right in everything but one lesson. The second session (`w377`) writes that kind: the reference with one decision replaced by the printed order, time, count or name, seven levels, GridSync 2 first.
- 2 Jan 01:15: HALO, from the same reading: the plan is equal in every run but for a phase of 0 to 10 ms, and a CAL's correction follows from its id, so its tables can be built at boot and the 13 ms of work that miss the deadline never happen. Row `cal_ready_at_boot` added to `hc26`'s brief; whether the corrections must be drawn is decided when it has flown.
- 2 Jan 01:20: **PressGuard's matrix `ps23` is half flown, not finished**: its pods reached the twelve hours a pod may have (156 rows of nine minutes, one pod a level). Level 1 is complete and clean (67 mutants, no mismatch); 80, 80 and 72 rows of levels 2 to 4 were not reached. They fly as `ps23b` since 01:17 on the same images, the comparison runs over both parts, until about 14:00. `fly-matrix` now does this by itself.
- 2 Jan 01:20: What a run of PressGuard costs is under study (`psq1`): five machines in step of 100 us for 90 virtual seconds are 450 s of processor time. The reference with 250 and 500 us beside it.
- 2 Jan 01:21: Round `tm16-l2` (TideMark level 2): six of six, two at the first judged run, 16 to 66 minutes. The other four lost their first run to one thing: the level 2 starter reads CHIP_ID once, the chip still boots, and the report calls every later check not judged. Level 1: six of six, five at the first run. Wishes in its `docs/NEXT-TAG.md`.
- 2 Jan 01:39: **MeterLink `lk20` is of record** (`bf8a1888`, 176 rows, mismatch 0, none void): budgets 150 and 280 s, late loops get a verdict. Level 1's round is carried (only the words on how a run ends differ); level 2's R8 was reworded after the round, so it gets a new one (`lk20-l2` in the list, flag after 04:40). Two records corrected: `lk19`'s count of accepted designs had taken in the reference (9 and 15, not 10 and 16).
- 2 Jan 01:39: **My own slip, a day old: three generator lines broken by one replacement.** Recording SteadyCut (`af15832f`) I changed `--part matrix` to `--part record` across `pack-commands.yaml`, and MedPanel, PartiSafe and MeterLink have no such part: `pack-check` ended with ERROR for all three and nobody looked, because the gate does not run it. Repaired, all three OK; `reggate` runs `pack-check --all` now and ends red on an ERROR or on a pack that differs from its generator.
- 2 Jan 01:39: RailLock's first round (`rl13-l1`): six of six passed, four at the first judged run, 27 to 115 minutes. The pure functions and a worked log carry it; the trouble is words: R12's "locked point" has no holder (two of six), "allowed" and "due" are defined by each other (three of six). In its `NEXT-TAG.md`.
- 2 Jan 01:53: **PressGuard at a longer quantum (`psq1`): not worth it.** Level 2's reference at seed 3: 446, 383 and 354 processor seconds at 100, 250 and 500 us, same verdict, but other event times in most node logs (curtain stop 14.5 instead of 14.75 mm at 500 us). A seventh to a fifth of the cost for evidence that no longer compares byte for byte: the quantum stays. HelioCharge's three times came from a timer nobody reads (rule 15), not from the quantum.
- 2 Jan 01:53: **YubiKey `yk22` reviewed (`73c7450e`, 304 tests): a hole in my own brief.** The repair puts drawn replays before a printed request with the same nonce and bounds a blind guess at 8 %. But there are always eight, so a program that counts does better: computed exactly over 200,000 draws, 12.5 % at level 2 and 20.9 % at level 3. `yk23` fixes the numbers and draws the order among the printed requests: 1 in 18 at best, and a test computes that optimum instead of the blind guess. Rule for drawn decoys: bound the best program that counts, not the one that guesses.
- 2 Jan 01:53: **UnderDeck `ud21` reviewed** (365 tests after my changes): the host suite's rangefinder check flies one second and no longer refuses a filter with zero first covariance. Changed in review: levels 1 and 3 are given a `health.c` without the jump detector, and the new sample suite would have shown two red lines there that nobody can turn green; the image cuts the two checks where it cuts the detector (26 lines instead of 28). Next image: `w379-ud22.txt`, labkit 1.15.0.
- 2 Jan 02:13: **GhostTag's run takes 36 processor seconds instead of 283** (studies `gtq1`, `gtq2`: image `gt28-l3`, reference, sector 0, one pod each). Two causes, both ours. (1) The quantum of 10 us came from Renode's demo of two boards that hold a connection; with eleven machines one after the other in each quantum it costs 142 s more than 100 us (50 us: 155 s in all). At 100 us the same epochs are heard; gateway 0 counts 167 valid packets for 168, 58 refused clones for 61, 27 replays for 26, clocks differ by 1 ms. (2) The watch on tag 1's journal added 14336 addresses one by one, and Renode goes through all watched addresses at each: 43 s at the start and 58 after the reset. One address of each KiB, and its handlers entered for the others in the bus's table, gives the same counts (0, 40, 40, 4176) and the same four logs byte for byte. Contract rule 16. Four of six participants had named the four minutes of waiting; the next image is `w382-gt29`.
- 2 Jan 02:13: **SteadyCut and SlideStage: a reset can hide a loop.** Their models log the processor's instruction count as it is, and Renode sets it to zero at a reset, so a firmware that never sleeps and resets itself shortly before the last `LOAD` line passes the idle check. TurnKeeper adds up. Found by reading, not flown; in both `NEXT-TAG.md`. QuietTick has the opposite defect: after a reset its difference wraps round and the bench blames a busy firmware with 1.8e19 instructions (`w381`, point 2).
- 2 Jan 02:21: **YubiKey `yk23` accepted** (`23802e25`, 304 passed, 23 skipped, rerun by me). The number of drawn replays is fixed and their order is drawn: two in a group with printed requests of the same nonce, 6 and 3 arrangements, all equally likely (1,000 seeds). The best token that remembers no challenge passes one draw in 18 (5.0 and 5.6 % of 1,000; before, 12.5 and 20.9); the two that bet on one arrangement pass 6 and 12 of 200 and fail the two flown seeds. The level 3 starter passes 24 to 26 of 33 by the draw. `yk24` (levels 2 to 4) flies before VoltChain, new rounds at all three levels stand in the list behind `~/lab-runs/yk24mx/ROUND`.
- 2 Jan 02:44: **UnderDeck `ud22`** (DeepSeek, `w379`, accepted after my changes; `1b9b36a0`, 375 tests): labkit 1.15.0, budget 120 s, the reset macro, rows `reset_late*` and `never_returns_late*`. Taken out again: a busy limit of 60 %, which the worker had added against the scenario's own documented decision; it ended `step_slow` and `never_returns` with `run-completes` only, so their real fault was no longer named. The first `reset_late` was stopped at 91 % of the plan; it now begins at 32 s of 60 and is stopped near 48. A passed check says "close to a limit, X has N % of it left" when less than a tenth is left. **The commit's message gives the start as "31 s after ARM, at 73 % of the plan": wrong, it is 32 s of flight, 53 %; INSTRUCTOR and EXPECTED have it right.** Not flown: the clock pilot (`w384`) goes into the same image.
- 2 Jan 02:44: **ColdGate `cg18` is of record** (`b9848a6b`, documents `369b14fe`, labkit 1.10.0, busy limit 60 %): 34 and 23 mutants, 13 accepted rows, 133 judged rows, mismatch 0. Margins are those of `cg17`, the least 61.6 %. Only the statement differs from `cg17` (how a busy or stuck run ends), so the rounds of `cg15` are carried by replay. `tests/margins.py` had "seeds 1, 1" written into it whatever it read; corrected. The scenario had no NEXT-TAG.md; it has one now.
- 2 Jan 02:45: **The printed plan, first part (`pp02`, DeepSeek, `w377`, PARTIAL): the lists of lessons are kept, the four passes are not evidence.** Flown on the images of record at seeds 1 to 3, controls green: GridSync 2 `rogues_by_clock`, `silence_by_clock` pass, `best_by_order` fails `native-tests` and `best-master`; AquaLine 2 `f1_by_clock`, `f2_by_clock` pass. The worker reports four holes. Read in the patches: each adds a clock to the whole reference and takes nothing out (`f1_by_clock` refuses the two printed answers, and the reference's CRC check still stands below it; `rogues_by_clock` leaves `bmca_compare` to choose the master), although the brief asked for the code of the lesson to go. Such a program passes because it has the lesson. From reading alone: GridSync's host cases `masters-better-one`, `masters-better-one-gone` and `masters-all-gone` should catch both lessons once the code is gone; AquaLine's table prints F1, F2, F3 and F10 to the second or to the count, so a hole there is likely. Neither is measured. `w385` (`pp03`) flies pairs, `_gone` and `_by_clock`, AquaLine first; rule 10d of the contract says so now.
- 2 Jan 03:04: **YubiKey `yk24` is of record** (`23802e25`, documents `8f7a37e0`, three images): 229 judged rows, mismatch 0, none void; 88 mutants and 13 red-team programs fail at both seeds, 6 other designs pass. The hole of 1 January (a program that remembers no pair and answers from the printed table passed levels 2, 3 and 4 of `yk20`) is closed on the cluster, not only in the twin: `plays_the_table`, `plays_by_seq` and `plays_by_nonce` fail; the last one still passes 3 % (level 2) and 6 % (level 3) of the draws, by betting. The comparison first said NOT OK at level 4: `alternates_sectors`, a right design, had lost its `pass` when a worker rewrote the line; restored. The reference needs 6, 19 and 6 s of processor time. New rounds `yk24-l2/-l3/-l4` from 04:40, because the statements and the requests changed.
- 2 Jan 03:21: **labkit 1.16.0** (`85e9839a`, base image `...-kit1.16.0`, `sha256:6bb8e552…`; 382 tests here and in the pod, where the one known failure for a missing runner file stays; sandbox 13 of 13). Read over all 2,881 judged runs of the persona sessions: 58 failed builds, 52 with a log, 34 of those with more than one error while the console named the first; one (PartiSafe, `pt05-l1`) with "exit code 1" alone where Zephyr had printed "Too many thread objects (37) / Increase CONFIG_MAX_THREAD_BYTES to 5". `first_error` had two blind spots of its own: a linker error always stood behind gcc's "collect2: error", and west's "FATAL ERROR: command exited" counted as an error. `results.build_errors()` names up to five, each once, without the sandbox's path. The sentence of a budget stop before the first mark names both causes now. The waiting briefs take 1.16.0. No image is built for it alone.
- 2 Jan 04:51: **ColdGate passes the whole gate on `cg18`**: 8 of 8 and 9 of 9 judged runs of its rounds repeat. **YubiKey `yk24` had failed items (c) and (f) at first** and passes all but the round now. (c): `ring_7` and `l4_crc_not_checked` fail at every seed (401 and 201 in the twin), but not always by the same check, since a repeat they wrongly accept goes back into the ring; EXPECTED had no word for it. labkit 1.16.1 (`7713ac4b`, matrix tool only, no base image) has `any=a,b`: at every setting at least one of these fails, checked at every run. (f): the level 3 starter passed `replay_same_seq` at seeds 1 and 2 by luck; the twin says it fails at 47 of 60, seed 3 flown, it does. Two more seeds of reference and starter at each level (12 rows, `~/lab-runs/yk24more`); margins on four draws, least 82 %. Lesson: after a change that draws more, two flown seeds do not say which checks a starter always passes; read the twin first.
- 2 Jan 04:51: The engine was still down at 04:50 after its 04:00 restart (502 and 503); rounds and workers wait. The owner's: not touched.
- 2 Jan 05:15: 05:16: the engine has been down for 75 minutes, so two Sonnet 5.6 workers started on the two most valuable briefs: `hc26` (HALO, `w368`) and `gt29` (GhostTag, `w382`). Persona rounds stay on DeepSeek and wait.
- 2 Jan 07:00: **GhostTag `gt29` accepted** (Sonnet 5.6, `w382`; `c915b40f`, 384 tests, rerun by me; 362 before): a run costs 36 processor seconds instead of 283 and a whole Run about 80 s instead of 270 to 390. The watch on the journal is armed through one address of each KiB, the quantum is 100 us, the gateway's firmware for the usual sector is built with the image. labkit 1.16.0, nine slices with marks, busy limit 60 % (the reference is at 0.8 %), budget 120 s (was 960), a reset macro. Seven wishes of the last round are in the statement; the two worked examples in it are run against the reference in tests. New rows `loop_late`, `reset_loop_late`, `never_sleeps`, `does_nothing` at each level; the 16 programs that attack the grader are counted apart. Two of the worker's predictions were wrong and are left standing in `docs/gt29-prediction.md`: pace marks on whole quanta do move about one packet a gateway, and a reset loop at levels 2 and 3 is too slow to use the budget up. The worker reports two slips of its own: it listed pods with kubectl twice (read only), and one of its scripts damaged `EXPECTED`, which it rebuilt; I read that diff line by line and it holds. `jump_to_nowhere` was not flown by it; the matrix does. Flight `gt29` since 06:58.
- 2 Jan 07:00: **CarpatSat `cs20` is of record** (`a3aaef52`, documents `0d06da25`, labkit 1.14.0): 32 mutants and 5 red-team programs fail, 16 accepted rows pass, 152 rows, mismatch 0, none void. Margins are those of `cs19`, the least 29 % (gap of the 0x200 keepalive). The late loops stop at 69 to 77 % of their plan. Found on the way: the dearest accepted row of level 2 took 167.4 s, so the budget of 480 s is 2.9 times it and not three; in the new `docs/NEXT-TAG.md`, no reason to fly again. The statement changed in substance, so both levels get new rounds; the old submissions are replayed as well.
- 2 Jan 07:00: **labkit 1.17.0**: a loop or a chain of resets that begins in the third slice is the firmware's. Found by `gt29`: GhostTag's resets from second 2 on used up the budget at 10.8, 2.2, 12.7, 18.4, 23.1 s a slice and were void each time ("run it again"), because the slice before the turn was compared with the first one, which carries Renode's start. The first slice is left out now as soon as another stands before the turn. Checked on the 896 judged runs of the five matrices that record slices: in no accepted run do all later slices cost more than 1.13 times the second (five times is asked for), and no stopped run changes its verdict. `paced_run` says now that whole quanta do not promise the uncut run on a radio medium.
- 2 Jan 07:14: **Base image `...-kit1.17.0`** built from `f01de374` (`sha256:0ebb5764…`); in the pod 389 tests pass and the one known failure for a missing runner file stays, sandbox 13 of 13. The waiting briefs name it. CarpatSat level 1: 10 of 10 judged runs of `cs19`'s round repeat on `cs20`.
- 2 Jan 07:18: **HelioCharge `hc05` accepted** (Sonnet 5.6, `w375`, 25 minutes; `f31b7605` and `a9de4c42`, 126 tests, rerun by me; 40 before): a run of `lean` costs 23 processor seconds instead of 113 and an evaluation about 47 instead of 190, with logs byte for byte those of step 1 (TIM4 at 10 kHz in the platform text, quantum 1 ms). The plant takes the duty only from a timer that runs and a channel that is on, and clears its copies at a reset. Two host suites, the check table, sixteen wrong and four right pure functions. Decided in review: `hc_step` is judged on exactly the step it is given (SPEC section 3 changed). Known limits: the four right designs are not independent of the reference (the worker had read `lean`); the suite has not run inside the sandbox; one missing `STAMP` line still passes, which no firmware can cause. Next: the grader, `w386-hc06.txt`.
- 2 Jan 07:28: **HALO `hc26` accepted, not flown** (Sonnet 5.6, `w368`; `5dc84a0a` on `dev/halo-sandbox`; 388 tests before, 416 now, rerun by me in 36 s). The processor budget goes from 600 to 290 s (three times `no_lock` at level 2, 95.3 s), ten slices with pace marks, a reset of the chip starts the firmware again; the reference's bus controller log is that of `hc25` byte for byte at both levels. `never_sleeps` and `loop_late` (from 1.0 s) fail `run-completes`; `never_sleeps_yield` passes every check with 271 s; resets from 4.8 s on reach the end in 199 s and fail the checks their silence breaks, so the brief's wish that they use the budget up is not met and cannot be. The brief asked for fakes of checks that had none, and **three new ones pass 102 of 102**: calibration tables built before the first SYNC (the long lock, one of the three faults, never repaired), `param_crc` copied from an earlier log, a dump read without the lock with an invented trace. The first two live on `plan_cal_correction(id)`, which gives the same corrections in every run. Decision: no matrix for this image; `hc27` (`w387`) draws the corrections and parameter values with the phase, then one matrix for both. The third stays a documented limit, because the statement says the trace is not trusted. Read on the way: the table is `base + c`, so a base computed at boot is a right design and has to pass. The worker started one batch twice by mistake; nothing of it is evidence of record.
- 2 Jan 07:28: `hc06` (`w386`, HelioCharge's grader) started at 07:24 in the free place; two Sonnet workers, the limit while the engine is down (502 at 07:26).
- 2 Jan 07:40: CarpatSat `cs20`: level 2's replay repeats 8 of 8 judged runs of `cs19` (level 1: 10 of 10), compared with a changed statement, so the two rounds are flown anew. Gate: every item passes but (g), which waits for them. `ide-check` and `pack-check` green.
- 2 Jan 08:53: **HelioCharge `hc06` accepted** (Sonnet 5.6, `w386`, 86 minutes; `8203195a`; 126 tests before, 161 now, rerun by me in 37 s). The grader builds the harness's tree plus exactly three files of the participant, draws the seed after that code has run, flies the same ELF twice and asks labkit's completion rule after each flight. The smoke passes both levels (13 and 16 points), 13 processor seconds a flight, 63 s an evaluation with the build; budget 200 s a flight (three times the policy reference, 66.2 s), no busy limit, because neither the spec nor `hc.h` asks a design to sleep. Fourteen hostile programs end in pass or fail, none void. Found on the way: a loop on the enable pin wrote 31 MB and ended inside a line, one of bad writes 68 MB in 18 s; the plant now writes at most 100000 pin changes and 100 bad writes and counts the rest. Two programs that should lose do not, or nearly not: the twin ignores the timer's clock gate (pass), and a charger that stops looking at 20 s loses one check by 0.01 V. Brief `w388` measures the second over 300 draws and gives the plant the clock gates. The prediction was wrong on five rows, all stated in the report.
- 2 Jan 08:53: HelioCharge's ids are `hq` from now on: `hc` is HALO's prefix too, and `~/lab-runs/hc06` holds runs of both (no id was used twice).
- 2 Jan 08:53: `ud23` (`w384`, UnderDeck) started at 08:51 in the free place.
- 2 Jan 09:15: Check-in 09:14: the engine is down (503/502), two Sonnet workers at work (`pp03` until 11:30, `ud23` until 13:00), so none is added. GhostTag `gt29` level 1: 26 of 26 rows as expected, the late loop and the chain of resets fail `run-completes` at 120 s; the reference takes 36 to 39 s of processor time. `gt29s` (four more sectors a level, for the margins) queued before GridSync.
- 2 Jan 09:39: **The printed plan, second part (`pp03`, Sonnet 5.6, `w385`, DONE, seven levels, 8 pods): five programs without their lesson pass.** Each lesson flew as a pair: the reference with the deciding code taken out, and the same tree plus what the print or an earlier log gives away. Passed at seeds 1 to 3: AquaLine level 2 `crc_by_clock`, `silence_by_clock`, `busy_by_clock`, and even `busy_gone` without any clock (the given code writes the dose again within the second that `busy-retry` allows); SteadyCut level 2 `jam_by_clock` (the jam is drawn over 100 ms, the check allows 150; 87 % of 10000 draws); CarpatSat level 2 `latch_by_order` at two seeds of three. I checked the tables of six runs and the constants in the three generators. Stopped by the host suite alone: UnderDeck 3 barometer, CarpatSat 2 MAC, counter window and planner, GhostTag 1 verify. GridSync, TurnKeeper and the Hall fault are judged as they should be. All pass/fail predictions held. So the images of record of three scenarios have an open hole at level 2: whether a persona's accepted solution lacks the lesson has not been looked at; replaying them on the repaired images will show it. Repairs are briefs `w389` to `w391`, the remaining levels `w392`, and the contract has rule 10e: a fault's moment is drawn over at least three times what its check allows, an order that matters is drawn.
- 2 Jan 09:39: `sg08` (`w376`, StreamGate's references) started at 09:38 in the free place.
- 2 Jan 10:11: **VoltChain `bms18` is of record** (`e6933aa7`, docs `62eec891`): 477 runs on three levels, 63 of 63 wrong programs fail, no row against its expectation, none void. The trusted logs of all 27 reference runs are byte-equal to `bms17`. Budget 860 s instead of 1200 s (dearest accepted run 255.8 s). Open: `loop_late` stops at 83 to 86 % of the plan, one percent too late for the contract's row (`docs/NEXT-TAG.md`).
- 2 Jan 10:11: Its three persona rounds (35 judged runs from `bms16`) are flown again on `bms18`. The note `renode/README.md` repeats the budget, so it differs beside the statement; `carry_round.py --reworded` now allows that one file under the same rules (`a2d18be9`).
- 2 Jan 10:11: GhostTag `gt29`: level 2 is back, 101 of 101 rows as expected (two rows are expected to survive); level 3 flies; the reference at four more sectors a level is done (`gt29s`).
- 2 Jan 10:11: Brief `w393` (HelioCharge build step 3: references, one alternative a level, starters, 20 seeds) is written; it waits for `hq07`.
- 2 Jan 10:11: The FEP engine is still down at 10:10 (502).
- 2 Jan 10:26: **GhostTag `gt29` is of record** (`c915b40f`, docs `b27af7a1`): 240 rows on three levels and 12 more runs of the reference, every one as expected, none void. An accepted run takes 31 to 44.5 processor seconds (`gt28`: up to 363), a Run of the participant about a minute and a half. The budget of 120 s is 2.7 times the dearest run where the contract asks for three: 144 s at the next image. Three new rounds wait for the engine; `gt28`'s 18 judged runs fly on it meanwhile, level 1's six repeat.
- 2 Jan 10:26: The gate could not read GhostTag's new mark `class=red-team` behind a `suite:` row (32 lines "not parsed", items (c) and (l) unknown); it reads it now and counts 15 attacks apart from 35 wrong programs. A test that counts the contract's rules had been failing since rule 10e went in this morning: I had not run the gate's tests after it. 478 pass.
- 2 Jan 11:24: **`sg08` accepted** (StreamGate build step 3, Sonnet 5.6, 6 pods): references of both levels pass 40 of 40 seeds, 160 tests. Changed in review: level 2's starter. From the level 1 reference level 2 was 30 typed lines, and the non-blocking sends, which are the lesson, were given away. It starts now from a server that is right at level 1 and waits in its sends: 10 of 10 seeds at level 1, seven checks fail at each of five seeds of level 2, 66 typed lines to the reference. Next: `w394` (images, budget, late rows).
- 2 Jan 11:24: **`ud23` accepted** (UnderDeck, Sonnet 5.6, 1 pod, 382 tests): **a hole**. Level 1 teaches the integral term, and the flights do not ask for it: one constant hover throttle of 0.66 passes 863 of 900 evaluations, because the throttle moves too little between draws. Only the host suite asks, and it cannot see code behind `__arm__`. `w395` draws the hover throttle wider. Also: a level 1 firmware that does nothing got three checks for motors that never ran; they are "not shown" now.
- 2 Jan 11:24: GhostTag: all 18 judged runs of the round on `gt28` repeat on `gt29`. VoltChain: level 1's 8 repeat on `bms18` and are carried; levels 2 and 3 fly.
- 2 Jan 11:24: `aql30` (`w389`) started at 11:10, `mt11` (`w390`) at 11:14, both Sonnet; the FEP engine still answers 502.
- 2 Jan 11:25: 11:26 check-in: GridSync `gs10` level 1 is back, 42 of 42 wrong programs fail, mismatch 0; dearest accepted run 33.2 of 130 processor seconds, both late loops end as verdicts. UndaVerde `uv22` flies since 11:23. Both worker places are taken (`aql30`, `mt11`); the engine answers 502. The brief of `pp04` asks a second question now: where a level teaches to learn an unknown, what does the best constant score?
- 2 Jan 12:14: GridSync `gs10` is of record (image `76e7b9e1`, documents `45a34073`): 42 and 39 wrong programs do what EXPECTED says at seeds 11 and 12, nine correct ones pass, budgets 3.9 and 3.8 times the dearest accepted run. `loop_counter`, void on `gs09`, now fails `run-completes`. The reference's nine logs a run are those of `gs08` byte for byte, and the margins over 14 runs a level are `gs08`'s (25 %, nine requests of twelve). Two rounds fly again as a carry. Found while writing what comes next: GridSync breaks rule 10e. Level 1's ten seconds of wrong messages start at 28 to 29 s, level 2's masters go silent at 44 to 46 s where the check gives 2.5 s. Brief `w396` scans programs that only count seconds and widens the draws where one passes. The margin calculation first died of the quota of `/tmp` (6.1 of 7.8 GB, other projects' files); its scratch now lies under `/home`.
- 2 Jan 12:29: The re-flown rounds: VoltChain `bms18` level 3 14 of 14, so all 35 judged runs of `bms16` get the same verdicts; GridSync `gs10` 10 of 10 and 8 of 8. Both scenarios pass every gate item.
- 2 Jan 13:15: 13:16 check-in: PressGuard's `ps23` matrix is complete (558 rows in two parts, 83 pod hours, mismatch 0 at four levels); its reference pairs are in the air before it is recorded. The host stand-in flew the reference 160 times on the new tree, all pass. The owner renewed the FEP token at 12:29 (until 3 January 12:29); the engine still answers 503, so the nine rounds wait with their new deadline (3 January 11:20) and no DeepSeek worker started. `aql30` and `mt11` (Sonnet) are at work in their trees. New brief: `w397`, labkit 1.18.0.
- 2 Jan 13:53: TimeCage `tc14` is of record (`d67e2b1d`, documents `73e29f13`): 252 rows, no mismatch, 20 seeds of the reference a level with the margins of `tc12`, logs byte for byte the same. Its budgets are about twice the dearest accepted design (`poll_sleep`, 27 to 36 s) where the contract asks for three times; the next image gets 90, 90 and 110 s. UndaVerde `uv22` came back with no mismatch too (158 rows); at level 2 its late loop ends at 90 % of the plan, and its budgets are 1.6 to 2.1 times the dearest accepted run.
- 2 Jan 14:38: **PressGuard `ps23` and UndaVerde `uv22` are of record.** PressGuard (documents `2f992b31`): 558 rows, 44 pass and 514 fail as EXPECTED says, mismatch 0 at four levels, 83 pod hours; two equal references a level leave six equal logs; every worst margin is that of `ps20` (smallest 26 %). UndaVerde (`2ef34c44`): 158 rows, mismatch 0 at three levels; 54 further reference runs pass and none of the 602 margin values differs from `uv21`. Both statements changed what a student may do or sees (a spent two-hand start; the play the R5 cycle leaves), so the old rounds are not carried: seven new round lines wait for the engine.
