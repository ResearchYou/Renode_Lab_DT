# Predictions for w325 / rep1 — written before the first run

Written 2026-12-31 15:52 local (before any pod of rep1 was started).
Tree `dev/renode-repeat`, report `~/lab-reports/20261226/rep1.md`.

## Question and hypotheses

Why does one seed not always repeat a run of SkyPatch (reference sp21-l1: 6 of 22 winters differ
from sp19-l1, those 6 rerun equal to sp19-l1; first difference is a GET line shifted by one
quantum or a part of one, 0.15 to 25 s after the last cut or boot; once before any cut at 14.724 s,
seed 61016)? The hypotheses to split:

- **H1** a RunFor boundary between two `emulation RunFor` commands races the stop/start of the time
  source and shifts a machine by a quantum now and then, more often on a loaded host.
- **H2** Python hooks that read another machine's `ElapsedVirtualTime` or bus from the gateway's
  thread (`now_us`, `journal`, `blank` via `ReadDoubleWord`) disturb the order of the machines.
- **H3** `ReadBytes` in the `image_in` CPU hook or `machine Reset` from the `cut` hook (it pauses a
  machine; the pause depends on real time) disturbs the order.
- **H4** the UART hub hands a byte over at a moment that depends on real time.
- **H5 (added)** host preemption/throttling anywhere in the serial sync loop (not a logic error in
  a hook or hub) loses a quantum when a machine is descheduled at a sync point; then any loaded
  run with enough sync points shows it, hooks or not.

## Bench and cost (decided now, before running)

The full winter (seed 61016, reference `ota_agent.c`, image sp21-l1) runs 93.7 virtual s and costs
about 290 processor seconds. To fit 40 + 24 + 24 + 24 runs and the remedy inside the clock I use a
prefix of the same generated winter, `W40`: the identical run directory (`winter.resc`, elves,
images, witness, config) with `TOTAL_US = 40000000` (0-40 virtual s; it contains station and node
boots, the 100 ms RunFor steps, 260+ GETs and the first hooked cut at 22.065 s). I will also run
`W20` (TOTAL_US = 20000000, 0-20 s, before any cut) where a split needs no cut. Every variant is
generated from the image's own `grade.py` / `gen_resc.py`; each run uses its own copy of the run
directory with its own log paths. A run differs when the SHA-256 of any of `driver.log`,
`n0.log`..`n4.log`, `flash.txt` differs from the majority (usual course). Rate has a Clopper-Pearson
95 % interval.

## Experiment 1 — loaded bench, W40, 8 runs per pod (2 Renode + `yes`, `--cpu 1 --mem 3Gi`), until at least 40 runs

Predictions:
- H1: nonzero rate, higher under this load than the unloaded flights' 0.27; expected W40 rate
  0.10-0.45 (about 1-4 of 8 differ; over 40 runs 4-18). The usual first differing line is a GET or
  a station `TS`/`PROGRESS` line right after a witness `RunFor` boundary, shifted by a multiple of
  500 us (or a part of one when a cut-due boundary is fractional).
- H2: also nonzero at a similar or higher rate (hooks are present in W40); if H2 is the sole cause,
  every differing line is one where a GET/SESSION is in flight (journal/blank/now_us called), and
  the 0-20 s `W20` prefix also differs at a comparable per-second rate.
- H3: W40 nonzero because it includes boot ReadBytes and the 22 s cut Reset; W20 nonzero only if
  boot `image_in` ReadBytes (t=0.194 s) is enough; if H3 is the sole cause the rate is the same
  loaded and unloaded.
- H4: nonzero at a rate roughly independent of host load (hub delivery happens at the next quantum
  sync point, not at a real-time moment); a first difference can be anywhere a byte crosses.
- H5: nonzero, load-dependent, like H1 but also present with fewer boundaries and without hooks.
- W20 (if run): predicted rate 0.5-0.9 of W40 under the same condition for H1/H2/H5; lower for H4
  only if bytes before 20 s are needed.

## Experiment 2 — steps 1 ms, 5 ms, 100 ms and 1 s, W20 or W40, cuts moved off (hook cuts disabled, fixed times)

Prediction table (rate per run; H1 scales with RunFor boundary count N = T/step):

| arm | N in 40 s | H1 | H2 | H3 | H4 |
|---|---:|---|---|---|---|
| 1 ms | 40000 | very high, ~1-(1-p)^40000 (near 1 if p from flights) | = W40 rate | = W40 rate | = W40 rate |
| 5 ms | 8000 | high, less than 1 ms, more than 100 ms | same | same | same |
| 100 ms | 400 | around W40 rate | same | same | same |
| 1 s | 40 | low: ~1/10 of 100 ms rate, near 0 | same | same | same |

Ordering under H1: r(1ms) > r(5ms) > r(100ms) > r(1s) and approximately proportional to N.
Under H2, H3, H4: all four arms equal within their intervals (H4 is sync-point-driven every 500 us
quantum, so its rate is flat in RunFor step).

## Experiment 3 — no hooks (no AddLineHook, no watchpoints, no CPU hooks; cuts at fixed script times), 5 ms steps, 24 runs per arm

Predictions:
- H2: 0/24 differ (no hook reads another machine from a foreign thread).
- H3: 0/24 differ (no ReadBytes in a hook, no `machine Reset` from a hook; script cuts at boundaries).
- H1: nonzero, expected rate close to the 5 ms arm of experiment 2 (same number of boundaries).
- H4: nonzero, expected rate close to the 5 ms arm of experiment 2 and the same in a no-cut arm.
- H5: nonzero, same as H1 or higher.

## Experiment 4 — two bare STM32F4 machines sending bytes to each other over one UART hub, 1 ms steps, no Python

Predictions:
- H1: YES (rate high with ~20-40k boundaries; machines' UART logs shift).
- H2: NO if hooks are needed (no Python at all).
- H3: NO (no ReadBytes, no hook Reset).
- H4: YES if the hub delivery itself races; rate roughly equal to experiment 2's 1 ms/5 ms arm.
- H5: YES.
A "no" on exp 4 leaves H2/H3 (or something that needs the SkyPatch firmware); a "yes" leaves H1
and/or H4, split by the step dependence in experiment 2: proportional to N = H1, flat = H4.

## Experiment 5 — source reading

Before runs I expect `TimeSourceBase.InnerExecute` / `UpdateTime` (host stopwatch only for load),
`MasterTimeSource.RunFor`, `SlaveTimeSource.DispatchInner` (splits grants into quanta) and
`UARTHub.HandleCharReceived` -> `Machine.HandleTimeDomainEvent` -> `ExecuteInSyncedState` to be the
lines; I will quote file:line and say whether the experiment proved it or I only read it. If H1/H5
wins, the line is the `NearestSyncPoint`/`UpdateTime` or handle grant/residuum path; if H2 wins, the
`ExecuteInSyncedState` queue from a foreign thread; if H4 wins, `UARTHub.HandleCharReceived`.

## Remedy predictions

- If H1: fewer boundaries reduce the rate in proportion; a script with one RunFor (or ≤10 fixed
  marks) should give 40/40 equal if p per boundary is ~3e-4 (40*10*3e-4 = 0.12). `paced_run` with
  10 marks then risks about 10*p ≈ 0.3 % per run (95 % upper bound from the bench to be computed).
- If H2: removing cross-machine reads from the gateway thread (read the station's `ElapsedVirtualTime`
  after the run or from a safe hook; no `ReadDoubleWord` of another machine inside a line hook)
  should give 40/40 equal.
- If H3: replacing `ReadBytes` in `image_in` by words (or moving the read out of the CPU hook) and
  cuts at boundaries should give 40/40 equal.
- If H4: a hub option or a hub with delivery scheduled at a fixed offset (not the next sync point)
  should remove it; without a change the cost is nothing in CPU and cuts keep their moments.
- If H5: fewer sync points / less host contention is the only lever; kit cannot take it to zero
  except by not loading the host.