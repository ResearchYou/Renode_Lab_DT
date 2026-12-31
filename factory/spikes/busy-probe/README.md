# Busy probe (kt19)

Question: does a python line in the Renode monitor, between two `RunFor` slices, read
`ExecutedInstructions` and `PerformanceInMips` of the `cpu` of a **named** machine exactly and
repeatably?

**Answer: yes.** The line works, the two reference runs give the same integers at every mark
and every machine, and the trusted logs are byte-identical with and without the reading lines.

## Probe

- Image `renode-lab/undaverde:uv18-l1` (digest `sha256:55e5c2e55fcc2bed092c79a42be8d0739fdd053fc952907a6f10be731f3412fd`), one pod `kt19-probe2` (10:58:22 to 11:05:02, 402.1 s wall, `--cpu 1 --mem 1400Mi`, peak 963874816 B, exit 0).
- `~/lab-runs/uv18k/pack/l1/{reference,spin}` built in the pod (`west build -p always -b stm32f4_disco`); both built, 26.6 s and 27.1 s.
- Plan: `corridor.write_plan(..., seed=1, level=1)`; script from `gen_resc.write_from_plan(..., base_plan=True)`. It was cut into 10 slices of 3 s (30 virtual seconds, 400 us quantum) with `paced_run` (the time window was short; the default plan is 60 s). A reading line for c0..c3 followed every `RunFor` slice, including the last one.
- First a 2 virtual second reference run verified the reading line (40 readings, `smoke`); then reference, reference again, reference without the reading lines, and spin with a 140 s processor budget (exit 152, stopped after the mark at 12 s).
- `PerformanceInMips` is 100 on all four cpus. `busy = ExecutedInstructions / (PerformanceInMips * 1e6 * virtual seconds)`.

Outputs: `~/lab-runs/kt19/probe2/output/output/` (`summary.json`, `reading_line.txt`, `runs/{smoke,ref1,ref2,ref_noread,spin}/` with `busy.log`, `run.resc`, `renode.log` and all trusted logs). The first pod `kt19-probe` (10:56, 75 s) was only the diagnostic smoke: it showed the API (`ToString()` is the machine name, `SystemBus.GetCPUs()` returns the cpu, `ExecutedInstructions` and `PerformanceInMips` are readable and 100) and caught that IronPython needs `f.close()`: without it most buffered writes were lost at process exit.

## Exact monitor line that works

For machine c0 (c1, c2, c3 likewise; replace the two `c0`s and the output path):

```text
python "from Antmicro.Renode.Core import EmulationManager; e=EmulationManager.Instance.CurrentEmulation; t=e.MasterTimeSource.ElapsedVirtualTime.TotalSeconds; m=[x for x in e.Machines if x.ToString()=='c0'][0]; c=list(m.SystemBus.GetCPUs())[0]; f=open('/workspace/output/runs/ref1/busy.log','a'); f.write('c0 '+str(t)+' '+str(int(c.ExecutedInstructions))+' '+str(c.PerformanceInMips)+chr(10)); f.close()"
```

`m.GetLocalName()` without an argument raises `TypeError: GetLocalName() takes exactly 1 argument (0 given)`; `m.ToString()` is `c0`..`c3`. `str(m)` is the same. `m.SystemBus.GetCPUs()` and the two properties worked directly, no reflection needed (reflection also lists both properties). The `f.close()` is required.

## Results

### (a) Reference and its repeat: same integers at every mark — YES

`ref1` and `ref2` have 40 readings each (10 marks x 4 machines) and are equal at every (mark, machine) pair for both instructions and mips (`summary.json`: `answer_a.equal = true`, 10 marks). Example: at 3.0 s c0 = 3938814 / 100, at 30.0 s c3 = 38636617 / 100 in both.

### (b) Busy of reference and spin at the first mark and at the end

Reference (`ref1`, mips 100):

| t | c0 | c1 | c2 | c3 |
|---|---|---|---|---|
| first mark 3.0 s | 3938814 instr, busy 0.013129 | 3940136, 0.013134 | 3940126, 0.013134 | 3940279, 0.013134 |
| end 30.0 s | 38498355, 0.012833 | 38582259, 0.012861 | 38657207, 0.012886 | 38636617, 0.012879 |

Spin (`spin`, stopped by the 140 s cpu budget after the 12 s mark; mips 100):

| t | c0 | c1 | c2 | c3 |
|---|---|---|---|---|
| first mark 3.0 s | 300000000 instr, busy 1.000000 | 300000000, 1.000000 | 300000000, 1.000000 | 300000000, 1.000000 |
| last mark reached 12.0 s | 1200000000, 1.000000 | 1200000000, 1.000000 | 1200000000, 1.000000 | 1200000000, 1.000000 |

### (c) Trusted logs with vs without the reading lines: byte-for-byte equal — YES

`ref1` (with reading lines) against `ref_noread` (same script cut in 10 with marks, reading lines
removed): all groups equal — lamps (4 files), io (4), tick (4), bus (1), console (4). Examples:
`lamps0.log` 2688 B sha256 `93fb5d63fb90b625e0ac51d8e9c4956d9be2cb28a0381f9666434f5b178d9798` in both;
`bus.log` 13 B `30000000 END` sha256 `f74bde37bf0f1fd54fd46e01683f3bbabd6777c113ca2ff89d12360570f21ab8` in both;
`tick0.log` 47 B sha256 `969fc94469ac7cc77212e337d1639a9538e14460afb09122d2da222c13c90b7b` in both.

## Full table (instructions / busy so far per machine at every mark)

### ref1

| t (s) | c0 instr | c0 busy | c1 instr | c1 busy | c2 instr | c2 busy | c3 instr | c3 busy |
|---|---|---|---|---|---|---|---|---|
| 3.0 | 3938814 | 0.013129 | 3940136 | 0.013134 | 3940126 | 0.013134 | 3940279 | 0.013134 |
| 6.0 | 7744140 | 0.012907 | 7746750 | 0.012911 | 7848612 | 0.013081 | 7770125 | 0.012950 |
| 9.0 | 11645978 | 0.012940 | 11576026 | 0.012862 | 11687103 | 0.012986 | 11685019 | 0.012983 |
| 12.0 | 15459644 | 0.012883 | 15418172 | 0.012848 | 15502955 | 0.012919 | 15500871 | 0.012917 |
| 15.0 | 19264533 | 0.012843 | 19291736 | 0.012861 | 19392279 | 0.012928 | 19305973 | 0.012871 |
| 18.0 | 23092380 | 0.012829 | 23124034 | 0.012847 | 23362555 | 0.012979 | 23349083 | 0.012972 |
| 21.0 | 26927361 | 0.012823 | 26941398 | 0.012829 | 27179919 | 0.012943 | 27165489 | 0.012936 |
| 24.0 | 30805872 | 0.012836 | 30849528 | 0.012854 | 30983509 | 0.012910 | 30970037 | 0.012904 |
| 27.0 | 34680623 | 0.012845 | 34763383 | 0.012875 | 34812632 | 0.012894 | 34799313 | 0.012889 |
| 30.0 | 38498355 | 0.012833 | 38582259 | 0.012861 | 38657207 | 0.012886 | 38636617 | 0.012879 |

### ref2 (identical to ref1)

| t (s) | c0 instr | c0 busy | c1 instr | c1 busy | c2 instr | c2 busy | c3 instr | c3 busy |
|---|---|---|---|---|---|---|---|---|
| 3.0 | 3938814 | 0.013129 | 3940136 | 0.013134 | 3940126 | 0.013134 | 3940279 | 0.013134 |
| 6.0 | 7744140 | 0.012907 | 7746750 | 0.012911 | 7848612 | 0.013081 | 7770125 | 0.012950 |
| 9.0 | 11645978 | 0.012940 | 11576026 | 0.012862 | 11687103 | 0.012986 | 11685019 | 0.012983 |
| 12.0 | 15459644 | 0.012883 | 15418172 | 0.012848 | 15502955 | 0.012919 | 15500871 | 0.012917 |
| 15.0 | 19264533 | 0.012843 | 19291736 | 0.012861 | 19392279 | 0.012928 | 19305973 | 0.012871 |
| 18.0 | 23092380 | 0.012829 | 23124034 | 0.012847 | 23362555 | 0.012979 | 23349083 | 0.012972 |
| 21.0 | 26927361 | 0.012823 | 26941398 | 0.012829 | 27179919 | 0.012943 | 27165489 | 0.012936 |
| 24.0 | 30805872 | 0.012836 | 30849528 | 0.012854 | 30983509 | 0.012910 | 30970037 | 0.012904 |
| 27.0 | 34680623 | 0.012845 | 34763383 | 0.012875 | 34812632 | 0.012894 | 34799313 | 0.012889 |
| 30.0 | 38498355 | 0.012833 | 38582259 | 0.012861 | 38657207 | 0.012886 | 38636617 | 0.012879 |

### spin (stopped at 140 s cpu seconds during the fourth slice)

| t (s) | c0 instr | c0 busy | c1 instr | c1 busy | c2 instr | c2 busy | c3 instr | c3 busy |
|---|---|---|---|---|---|---|---|---|
| 3.0 | 300000000 | 1.000000 | 300000000 | 1.000000 | 300000000 | 1.000000 | 300000000 | 1.000000 |
| 6.0 | 600000000 | 1.000000 | 600000000 | 1.000000 | 600000000 | 1.000000 | 600000000 | 1.000000 |
| 9.0 | 900000000 | 1.000000 | 900000000 | 1.000000 | 900000000 | 1.000000 | 900000000 | 1.000000 |
| 12.0 | 1200000000 | 1.000000 | 1200000000 | 1.000000 | 1200000000 | 1.000000 | 1200000000 | 1.000000 |

## Files

- `probe.py` — the pod script: builds both trees, generates the plan and scripts, inserts the reading lines, runs the 2 s smoke, `ref1`, `ref2`, `ref_noread`, `spin`, writes `summary.json`.
- `README.md` — this file.

## The kit's limit on a scenario's own grader (part 3)

`proof.py` lays labkit 1.9.0 over `renode-lab/undaverde:uv18-l1` and calls the scenario's `grade.py` as it is, its run cut by
10 marks (`busy=("c0", "c1", "c2", "c3")`). Pod `kt19-proof2`, one processor, seed 1, 60 virtual seconds:

| Firmware | Limit | Verdict | Stopped | Renode, wall s | Processor s | Whole evaluation, wall s |
|---|---|---|---|---|---|---|
| reference | none | pass, 18 of 18 | - | 107.2 | 106.2 | 134.8 |
| reference | 0.6 | pass, 18 of 18 | - (busy 1.3 %) | 109.9 | 108.9 | 137.4 |
| spin | 0.6 | fail, `run-completes` | at the first mark, 6.0 s | 65.1 | 64.2 | 92.7 |
| spin | none | fail, `run-completes` | by the budget of 220 s, at 20.2 s | 222.5 | 220.1 | 253.1 |

The participant reads: "the simulation was stopped at 6.0 s of 60: until then this firmware kept the processor of c0 busy 100 % of the
time, the limit is 60 %. It has to sleep or wait for an event when there is nothing to do; a loop that polls never lets the processor
sleep."

**A machine reset sets the count to 0** (276811 before `machine Reset`, 0 after it, 158407 a second later). The kit adds what was
executed before, so a scenario that resets its board is measured from the start of the run as well.
