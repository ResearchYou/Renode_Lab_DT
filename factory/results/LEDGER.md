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
| CAN hub, STM32F4 bxCAN | Stock Zephyr driver fails init on STMCAN (INAK handshake); the platform-side MCR write fixes it. Suspected leak: a standard-id frame reached an extended-id filter. Measurements in progress (10b). | canprobe1-3 |
| QuakeNet sensor spike (qn-sp: LIS2DW12 on I2C, interrupt line) | No answer: the worker hit its 2-hour limit without one working build. Zephyr set `CONFIG_LIS2DW12` to n because `ZEPHYR_HAL_ST_MODULE` was n: the base image fetched only the cmsis, nordic and stm32 HALs. Fixed by a `hal_st` layer (rebuild 12 s); a LIS2DW12 app now builds for `stm32f4_disco` (28 s at 4 CPU). Renode notes kept for the relaunch: attach with `LoadPlatformDescriptionFromString 'accel: Sensors.LIS2DW12 @ i2c1 0x19'`; `Interrupt1` is read-only. | qn-halst, base-halst-lis |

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
