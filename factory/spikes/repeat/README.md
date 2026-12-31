# Why a SkyPatch run sometimes does not repeat (rep1, rep2)

**Answer: every `emulation RunFor` that ends is a small chance that one machine's clock slips by most of a quantum.**
Two bare STM32F4 on a UART hub, nothing of ours in the emulation, 0.5 virtual seconds, one Renode beside a load:
cut into 500 commands of 1 ms, 8 of 150 runs leave the usual course; as one command, 0 of 150 (Fisher, one-sided,
p = 0.0036). With `rep1`'s 24 runs an arm it is 11 of 174 against 0 of 174. The usual course is the same in both
arms, byte for byte, so the cuts do nothing at all except when they go wrong. The rate is about 1.3 in 10,000 a
boundary for two machines: ten pace marks cost about one run in 800, SkyPatch's thousand steps cost most of its pairs
(seven of eleven in `factory/results/REPEAT.md`). A run of several machines is therefore one `RunFor`, or a handful,
and what has to happen at a moment comes from inside the emulation, not from a script that stops the clock to do it.

Question: one seed of SkyPatch sometimes leaves the usual course. Is the cause a RunFor
boundary, a Python hook that reads another machine (H2), `ReadBytes`/reset in a hook (H3),
the UART hub (H4), or host preemption (H5)? Predictions written before the first run are in
`PREDICTION.md` (15:52); the first pod started at 16:40.

## Method

The winter tree is built in the pod by the image's own `grade.py` / `gen_resc.py` from
`ref/ota_agent.c` (sp21-l1). `bench.py` copies that tree per run and hashes `driver.log`,
`n0..n4.log`, `flash.txt`; a run differs when any hash differs from the majority.
`analyze.py` reports the rate with a Clopper-Pearson 95 % interval and the first differing lines.
All runs are one Renode + `yes` under `--cpu 1`, `--mem 950–1000Mi` (one Renode peaks ~900 MB;
concurrency 1 instead of two Renodes because the cluster memory quota was full; `--gc-limit 300m`).
The earlier 100 ms and 1 s arms ran at 1000Mi, `--gc-limit 300m`, W5.

**Shortened prefix.** The full winter (93.7 virtual s) was too slow in the crowded cluster; runs
use a prefix of the same generated tree (`TOTAL_US` = W5 5 s, W10 10 s, W1.05 1.05 s, W0.2 0.2 s),
so absolute rates are lower than the frozen W20/W40 predictions and are compared per boundary.
All hooks are unchanged unless noted; cuts in W5/W10 do not fire before 22 s, so cuts off/on
is the same at these prefixes. `exp4.py` builds `fw/` with west in the pod: two bare STM32F4
machines exchanging 8-byte bursts over one USART3 hub, console on USART2, no Python at all.

## Results

| experiment / arm | prefix | boundaries/run | runs | differ | rate [95 % CI] | result dir |
|---|---:|---:|---:|---:|---|---|
| exp1 W10, cuts on, hooks all | 10 s | ~100+ | 24 | 0 | 0.000 [0, 0.142] | `p-rep1-e1a/b/c` |
| exp2 100 ms, cuts off, hooks all | 5 s | 50 | 24 | 1 | 0.042 [0.001, 0.211] | `p-rep1-e2-100ms-a` |
| exp2 1 s, cuts off, hooks all | 5 s | 5 | 24 | 0 | 0.000 [0, 0.142] | `p-rep1-e2-1s-a` |
| exp2 5 ms, cuts off, hooks all | 1.05 s | 210 | 24 | — | timed out, no collected output | `p-rep1-j3`, `p-rep1-j6` |
| exp2 1 ms, cuts off, hooks all | 0.2 s | 200 | 24 | — | timed out, no collected output | `p-rep1-k1` |
| exp3 no hooks, 5 ms, cuts off | 1.05 s | 210 | 24 | — | timed out, no collected output | `p-rep1-k2` |
| exp4 bare machines, 1 ms steps | 0.5 s | 500 | 24 | 3 | 0.125 [0.027, 0.324] | `p-rep1-j4` |
| exp4 bare machines, one RunFor | 0.5 s | 1 | 24 | 0 | 0.000 [0, 0.142] | `p-rep1-j5` |
| remedy: one RunFor, hooks all | 1.05 s | 1 | 40 | — | timed out, no collected output | `p-rep1-k2` |

The 100 ms diff: first differing line `driver.log` line 23 `GET st=1 id=3 off=928` at
`t=1727584` vs `1727500` (+84 us, a part of the 500 us quantum); later lines differ in order at
equal timestamps and in `n0..n4.log`. Every differing exp4 line is also a part of the 500 us
quantum: run 05 n0 `T 398608` vs `399000` (-392 us); run 08 n0 `377608` vs `378000` (-392 us),
n1 `373977` vs `373808` (+169 us); run 12 n0 `262108` vs `262500` (-392 us), n1 `262984` vs
`262708` (+276 us); run 12 n1 also sees `rx=200` where the majority has `rx=208`.

## The two arms again, with 150 runs each (rep2)

Prediction ([rep2/PREDICTION.md](rep2/PREDICTION.md)) written before the first run: about 19 of 150 (8 to 40) against 0
if the boundaries do it, no difference if it is the load. The runs are in [rep2/](rep2/), `evaluate.py` counts them.

| arm | boundaries | runs | differ | rate [95 % CI] |
|---|---:|---:|---:|---|
| 1 ms steps | 500 | 150 | 8 | 0.053 [0.023, 0.102] |
| one RunFor | 1 | 150 | 0 | 0.000 [0, 0.024] |

8 is the lowest number the prediction allowed. In all eight runs the first line of `n0` that differs is 392 or 393 us
early, and `n1`'s is 68 to 465 us late: a part of the 500 us quantum each time, at another moment each time (71 ms
three times, the others between 162 and 445 ms).

## Cause

**The boundary, in Renode's core.** `exp4` has no Python, no hook, no `ReadBytes`, no reset and no grader, so H2 and H3
are not needed for the effect. The hub and the load are the same in both arms, so neither of them does it alone (H4,
H5); the arm of one command still crosses about a thousand quanta and never slipped. Not shown: that a hub is needed at
all, that a load is needed, and how the rate grows with the number of machines. `rep1` had called this proven with 3 of
24 against 0 of 24, which chance gives in one case of nine.

Mechanism read in Renode 1.16.1 (`~/lab-scratch/renode-ext`): `MasterTimeSource.RunFor`
(`MasterTimeSource.cs:60-75`) wraps each `InnerExecute` in `ObtainStartedState()`/`Stop()`
(`TimeSourceBase.cs:536`, `587`), and `TimeSourceBase.InnerExecute` advances
`NearestSyncPoint` (`TimeSourceBase.cs:338`) and `SynchronizeVirtualTime` takes the minimum of
all handles' `TotalElapsedTime` (`TimeSourceBase.cs:626-635`); a stopping handle reports the
remaining granted interval (`TimeHandle.WaitUntilDone`, `TimeHandle.cs:478`, via
`UpdateElapsedTime` line 840). The hub stamps a byte with the sender's thread timestamp
(`UARTHub.cs:66/73`, `BaseCPU.cs:578` registers `TimeHandle.TotalElapsedTime`) and schedules it
with `Machine.HandleTimeDomainEvent` -> `ExecuteInSyncedState` (`Machine.cs:201-225`). A partial
report at a boundary therefore moves one machine's clock by a fraction of a quantum and the hub
delivers its bytes at the shifted stamp. This line is read and matches the measurements; it was
not patched.

## Remedy

Not in SkyPatch. The script-level change is to stop cutting a run into many `emulation RunFor`
commands: run one `RunFor` for the supported interval (or a handful of fixed marks) and put cuts
only on those marks. `bench.py --single-run` does that while keeping all witness hooks; the
40-run arm (W1.05, hooks all, one boundary) was queued behind exp3 but the pod timed out at the 2200 s pod limit with no collected output; no 40-run equality result was obtained. For the full winter cut moments
move to the chosen marks (with one RunFor there are no mid-run callbacks; cuts must be scheduled
at a mark or through a time-domain event). For comparison the exp1 bench spent 879.5 processor
seconds per 8 runs (~110 s/run, with `yes` beside Renode), so 40 runs of the 10 s prefix cost
about 4400 processor seconds; a one-RunFor arm removes only the boundary stop/start, the witness
reads and cut timing cost remain. With 11 slips in 174 runs of 500
boundaries (1.3e-4 a boundary, two machines) ten fixed marks risk about 0.13 % a run; no marks, or a fix in the
time source's stop and start, take it to zero.

## Limits

Cluster quota (22 GiB / 16 CPU saturated by other agents' pods) left only three 1-CPU pods and
several runs queued for ~2 h; the 1 ms/5 ms arms were shortened and split as shown. The
prediction file is unchanged; shortened prefixes and the later 950Mi/--gc-limit200m arms are
disclosed here. Stop rule: exp1 reached only 24 W10 runs before the 21:00 clock; the 0.5 CPU
and four-Renode probes were not run.
