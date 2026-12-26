# TimeCage probe (sk03): GPIO pin-log timing on Zephyr 4.4.1 + Renode 1.16.1, `stm32f4_disco`

Feasibility spike for a trusted pin log: the trusted C# model `PinLog.cs` receives `gpioPortB`
pins 0..3 through `IGPIOReceiver` and writes every edge as `<virtual_us> PIN <n> <0|1>` after
calling the CPU `SyncTime` by reflection (as `undaverde/trusted/renode/SignalHead.cs` does), so
edges inside a quantum carry the executed-cycle time. One Zephyr application (`fw/`, build
switches `TC_MODE`, `TC_ITERS_1MS`, `TC_OVERRUN`, `TC_SAME_PRIO`, `TC_VSEC`) drives the pins;
one pod runs the build switches and Renode scripts; `analyze.py` reads the pin logs. All runs
used `--cpu 1 --mem 1500Mi --timeout 1800` and the image
`renode-lab/base:zephyr4.4.1-renode1.16.1`.

Prediction committed alone before the first run: `docs/prediction.md`, commit
`2724f55d499c8750dd8f9d6048ad8122919cad27` (2026-12-27 01:34:56 +0200). First run
`sk03-pod1` started 2026-12-27 01:37:56 (+0200; pod1 was queued at 01:37:34) and failed before
Renode loaded the model (E21: PinLog was not a sysbus peripheral); `sk03-pod1b` started
01:39:55 and gave Q1/Q2; `sk03-pod2` started 01:49:18 and gave Q2 cross-pod and Q3/Q4/Q5.

## Answers

| Q | Answer | Evidence (run, file, quoted line) |
|---|---|---|
| Q1 | No fixed width in quanta, but a fixed width in executed time: 60/601/6013 us for 1000/10 000/100 000 iterations (~60 ns a iteration), identical at the 100 us, 10 us and 1 ms quanta; the 100 widths of a length take two adjacent values (60/61, 601/602, 6012/6013), not a multiple of the 100 us quantum or 500 us tick. The 100 us and 1 ms pin logs are byte-identical; the 10 us log differs only in absolute time (+50..51 us). | `sk03-pod1b`, `output/output/analysis_q1.txt`: `Q1 /workspace/output/pin_q1_q100a.log pin0 pulses=300` / `L=1000 n=100 min=60 median=60 max=61 distinct=2 values=[60, 61]` / `L=100000 n=100 min=6012 median=6013 max=6013 distinct=2 values=[6012, 6013]`; the `pin_q1_q10a.log` and `pin_q1_q1000a.log` lines are identical (`sk03-pod1b` log: `CMP q1 a b: identical`, and `cmp pin_q1_q100a.log pin_q1_q1000a.log` is empty). |
| Q2 | Yes: the two Q1 runs in one pod are byte-identical and the run in the second pod is byte-identical to them. | `sk03-pod1b`, `log.txt`: `CMP q1 a b: identical`; `sk03-pod2`, `log.txt`: `CMP q1 pod1 pod2: identical` (comparing `/work/p/pod1_ref_pin_q1_q100a.log` with `pin_q1_q100p2.log`). |
| Q3 | Threads sleep with `k_sleep(K_TIMEOUT_ABS_TICKS(next))` on the 2 kHz (500 us) tick; starts are on each job's period grid with the lower-priority jobs delayed by the higher-priority work released at the same tick: 10 ms within 97 us of the grid, 20 ms ~0.96 ms, 50 ms ~1.96 ms, 100 ms ~7.97 ms, counts 1000/500/200/100. All four pulses' widths are about a tenth of the period (1001, 2000, 5002, 11009 us; the 100 ms pulse includes a preemption). | `sk03-pod2`, `output/output/analysis_q3_10.txt`: `pin=0 period=10000 starts=1000 grid_us: n=1000 min=-97 median=-46 max=6 distinct=104`, `pin=1 period=20000 starts=500 grid_us: n=500 min=908 median=959 max=1011 distinct=104`, `pin=2 period=50000 starts=200 grid_us: n=200 min=908 median=1961.5 max=3015 distinct=200`, `pin=3 period=100000 starts=100 grid_us: n=100 min=7921 median=7970.5 max=8020 distinct=100` (signed distance to the nearest multiple of the period from t=0; `analysis_q3_30.txt` gives the same at 30 v s with 3000/1500/600/300 starts). |
| Q4 | Preempting priorities (1,2,3,4; 10>20>50>100 ms): inside the 50 ms job's long pulse (24 024 us, widened by the preempting work) are two 10 ms pulses and one 20 ms pulse on their own grid, and the 100 ms job starts at 1 127 033 us, 27.033 ms after its 1.1 s grid (its usual coincident-release delay is ~7.95 ms; the overrun adds ~19.1 ms). Same priority (all 2): the 100 ms job runs first at 1 099 996 us (-4 us from grid), the 50 ms long pulse is 20 004 us with no edge inside it, and the 20/10 ms jobs run after it. | `sk03-pod2`, `output/output/pin_q4_pre_10.log`: `1103005 PIN 2 1`, `1109993 PIN 0 1`, `1110993 PIN 0 0`, `1119994 PIN 0 1`, `1120994 PIN 0 0`, `1120998 PIN 1 1`, `1122999 PIN 1 0`, `1127029 PIN 2 0`, `1127033 PIN 3 1`; `pin_q4_same_10.log`: `1099996 PIN 3 1`, `1109999 PIN 3 0`, `1110003 PIN 2 1`, `1130007 PIN 2 0`, `1130011 PIN 1 1`, `1132016 PIN 0 1`; `output/output/analysis_q4_pair.txt`: preempt `nested0=2 nested1=1 pin3_grid=[27033]`, same-prio `nested0=0 nested1=0 pin3_grid=[]`. |
| Q5 | Q3 10 v s: Renode 14.69 wall s, 725 688 kB max RSS (708.7 MiB), pin log 3600 lines / 57 310 bytes; the whole `sk03-pod2` pod was 226.96 wall s and 970 510 336 bytes peak (925.6 MiB, five builds and five Renode runs). Q3 30 v s: Renode 29.66 wall s, 825 580 kB max RSS (806.2 MiB), pin log 10 800 lines / 179 710 bytes. | `sk03-pod2`, `output/output/time_q3_10.txt`: `Elapsed (wall clock) time (h:mm:ss or m:ss): 0:14.69`, `Maximum resident set size (kbytes): 725688`; `output/output/sizes_10.txt`: `3600 57310 /workspace/output/pin_q3_10.log`; `output/output/time_q3_30.txt`: `0:29.66`, `Maximum resident set size (kbytes): 825580`; `output/output/sizes_30.txt`: `10800 179710`; pod `sk03-pod2` `metrics`: `"wall_seconds": 226.96, "memory_peak_bytes": 970510336`. |

Differences from `docs/prediction.md`:
- Q1: widths repeat and are proportional and not whole quanta as predicted, but there are 2
  distinct values per length (adjacent microseconds), not 1; the quanta do not change widths at
  all (10 us only shifts absolute timestamps +50..51 us).
- Q3: counts and the small constant offset per job were expected, but the grid distances differ
  by priority (20/50/100 ms jobs are late by 0.96/1.96/7.97 ms because their releases coincide
  with higher-priority work at the same tick), not min ~ median ~ max per job.
- Q4: preemption nested as predicted, but the 50 ms long pulse's width is 24 024 us (its loop is
  20 ms plus 4 ms of preempting work) and the 100 ms job is 27.033 ms late from the absolute
  grid (~19.1 ms beyond its usual ~7.95 ms coincident-release delay). At one priority the 50 ms
  pulse has no nested edges as predicted, but the 100 ms job runs first at that tick and is not
  late by the overrun.
- Q5: wall and line counts matched the estimate (14.69 s and 29.66 s for 10/30 v s; 3600 and
  10 800 lines); bytes a line are ~16, not ~25 (57 310 B and 179 710 B).

## What a scenario could grade from the pin log

- A fixed workload's execution time: one thread's pin pulse width is fixed to adjacent
  microseconds across 100 repeats, two runs in a pod and two pods (60/601/6013 us for
  1000/10 000/100 000 iterations; `sk03-pod1b`, `sk03-pod2`).
- Release edges against the period grid and deadline table: 1000/500/200/100 starts in 10 v s,
  grid distances measured per job (`sk03-pod2`, `analysis_q3_10.txt`, `analysis_q3_30.txt`).
- Preemption order and overrun containment: nested 10/20 ms pulses inside the 50 ms job's long
  pulse (2 and 1) and the 100 ms job's 27.033 ms grid distance (`sk03-pod2`,
  `pin_q4_pre_10.log`).
- The absence of preemption at one priority: zero edges between the 50 ms pulse's rise and fall
  and the 10/20 ms starts after it (`sk03-pod2`, `pin_q4_same_10.log`).
- Pulse widths as elapsed spans include preemption (100 ms job 11 009 us in Q3; 50 ms long
  pulse 24 024 us in Q4), so a width is not pure execution time when a job can be preempted.

## What it could not

- A pulse width alone as "execution time below budget" when preemption occurs: the width
  includes the preempting higher-priority work (100 ms pulse 11 009 us for a 10 ms loop; 50 ms
  long pulse 24 024 us for a 20 ms loop; `sk03-pod2`).
- Distinguishing a job's execution time from its release delay from the width alone: the
  high-priority jobs fit the grid (10 ms -97..6 us) while lower ones are delayed by the
  coincident higher-priority work (`sk03-pod2`, `analysis_q3_10.txt`).
- A phase-exact absolute grid without a measured per-job offset: the 10 ms job sits -97..+6 us
  and the 100 ms job +7921..+8020 us around multiples of its period (`sk03-pod2`).
- Byte-identical absolute timestamps across quanta: the 10 us quantum log is shifted +50 us
  from the 100 us log although its widths are the same (`sk03-pod1b` pin logs).
- Same-priority run order as a priority property: at one priority the 100 ms job ran before
  the 50 ms long pulse at the overrun tick (`sk03-pod2`, `pin_q4_same_10.log`).

## Reproduce

From `factory/spikes/timecage-probe` (the pod's output is collected under `output/output/`):

```bash
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
export TMPDIR=$HOME/lab-scratch/sk03/tmp PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR"
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 \
  --firmware . --firmware-path /work/p --cpu 1 --mem 1500Mi --timeout 1800 \
  --collect /workspace/output --id sk03-pod1b --out ~/lab-runs/sk03/pod1b \
  --cmd 'bash /work/p/run.sh pod1'
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 \
  --firmware . --firmware-path /work/p --cpu 1 --mem 1500Mi --timeout 1800 \
  --collect /workspace/output --id sk03-pod2 --out ~/lab-runs/sk03/pod2 \
  --cmd 'bash /work/p/run.sh pod2'
```

`pod1` builds `TC_MODE=1` and runs `q1_q100a/b.resc`, `q1_q10a.resc`, `q1_q1000a.resc`
(`emulation SetGlobalQuantum` 100 us / 10 us / 1 ms), then `q3_10.resc`, `q4_pre_10.resc`
and `q4_same_10.resc` with `-DTC_OVERRUN=1` and `-DTC_SAME_PRIO=0/1`. `pod2` repeats Q1 with
`q1_q100p2.resc`, compares it with the committed `pod1_ref_pin_q1_q100a.log`,
then runs Q3 10 v s, Q4 preempt/same and Q3 30 v s (`q3_30.resc`). `analyze.py q1|calib|q3|q4`
recomputes every table above from the pin logs; `run.sh` prints the `CMP`, `CALIB` and
`RENODE` lines quoted in the table.