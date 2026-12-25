# cs01 Spike results: CAN after a power cut (Renode 1.16.1, LabSTMCAN)

Runs: `cs01-r06`, `cs01-r08` (both completed, exit 0, 124 virtual s, image
`renode-lab/base:zephyr4.4.1-renode1.16.1`, `--cpu 2 --mem 2Gi`).

## What the cut does

The radio USART2 line hook resets `obc` on `ANS n=5` and `ANS n=40`, halts its CPU
(`cpu IsHalted true`), and flips one MRAM bit at `0x60000020` (0 -> 1 -> 3). The radio
firmware prints `REL n=5/40` 300 ms after the answer and the hook sets
`cpu IsHalted false` on that line. The reset macro is:

```
sysbus LoadELF @<elf>; sysbus.nvic Frequency 168000000;
sysbus WriteDoubleWord 0x40006400 0x10000;
sysbus LoadBinary @ram_20000000.bin 0x20000000;   # 128 KiB of 0xA5
sysbus LoadBinary @ram_10000000.bin 0x10000000    # 64 KiB of 0xA5
```

So the cut destroys all STM32F407 RAM explicitly after `LoadELF` (fill value 0xA5, the
same as `labkit.resc.ram_fill()`), reloads the ELF, restores NVIC and re-applies the CAN
MCR workaround `0x10000` inside the reset macro. `labkit.resc.power_cut()` does the same
fill between `RunFor` segments; the hook form needs the fill inside the reset macro,
which is the form SkyPatch uses.

## Result (identical in cs01-r06 and cs01-r08)

| Check | cs01-r06 | cs01-r08 |
|---|---|---|
| cut 1 hold / release | 300 ms / t=5340 ms | 300 ms / t=5340 ms |
| cut 2 hold / release | 300 ms / t=40335 ms | 300 ms / t=40335 ms |
| report recovery after cut 1 / cut 2 | 60 ms / 65 ms | 60 ms / 65 ms |
| answer recovery after cut 1 / cut 2 | 695 ms / 705 ms | 695 ms / 705 ms |
| cut 1 MRAM before -> boot after | boots 1->2, commands 5->5, reports 92->92, bitflip 0->1 | same |
| cut 2 MRAM before -> boot after | boots 2->3, commands 40->40, reports 786->786, bitflip 1->3 | same |
| RAM counter before -> boot after | 2779096959 / 2779099747 -> 2779096485 (0xa5a5a5a5); ram_boots 2779096486 -> 2779096485 | same |
| bus counts | tx 1236+1236 frames, txerr=0, bad=0, rx300=123, rx301=492, rx310=123, rx311=492, rxother=0, state=0, tec=0, rec=0 | same |
| radio counts | cmds=123, answers=123, rx100=1226, rx110=1226, gap100=gap110=gap_ans=0, bad=0, txerr=0, tec=0, rec=0 | same |
| OBC counts | commands=123, reports=2446 (12 missed, 6 in each 300 ms hold), bad=0, txerr=0, tec=0, rec=0 | same |
| logs diff (bus/radio/obc/driver) | empty | same |
| Renode wall | 130.106 s | 160.142 s |
| memory_peak_bytes | 882,397,184 (841.5 MiB) | 878,821,376 (838.1 MiB) |

The recovery times are measured from the release of the hold; from the cut instant add
the 300 ms hold (report 360/365 ms, answer 995/1005 ms). Only the OBC loses reports, and
only while its CPU is halted; `bus` and `radio` see no gap, no bad frame and no error
state.

`renode.log` differs between runs only in wall-clock timestamps and temp SVD names; the
first differing line is `00:24:32.8491 [INFO] Loaded monitor commands...` against
`00:48:36.3141 [INFO] Loaded monitor commands...`.

## Notes and traps found

- **CAN comes back** after `machine Reset` when the reset macro reloads the ELF, sets
  `sysbus.nvic Frequency 168000000`, writes `0x40006400 = 0x10000` after `LoadELF`, and
  zero/fills RAM. The CPU-reset-only fallback was not needed.
- The 5-frame bursts must be paced in this spike (2 ms between frames): Renode's CAN
  hub has no bit timing, so 5 back-to-back `can_send` calls overrun the model's 3-deep
  RX FIFO at the receiver and drop the header (first attempt `cs01-r03` saw 3 of 5
  frames, OBC saw only 0x301 data frames and never answered).
- Do not run Renode `--console` with stdin on `/dev/null` for long runs: its
  `ConsoleIOSource` input thread busy-loops on EOF and grows a `BlockingCollection`
  until the 2 GiB pod limit OOM-kills it (~13 MB/s wall; `cs01-r01`..`cs01-r04` died
  this way, `cs01-r05` hit a GC hard limit with the same stack). Feed stdin from a
  sleeping pipe (`< <(sleep 400)`), as SkyPatch does; peak memory then stays ~840 MiB.
- The `cs01-r06`/`r07` run ids: `cs01-r07` failed to create a Kubernetes job (API
  connection refused before a pod existed); its rerun is `cs01-r08`.

## Commands

```bash
export PATH=$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 \
  --firmware /home/ultra/lab-wt/carpatsat/factory/plans/carpatsat/spike \
  --firmware-path /work/p --cpu 2 --mem 2Gi \
  --id cs01-r06 --out ~/lab-runs/cs01/r06 --collect /tmp/cs_out \
  --cmd 'cd /work/p && bash run.sh'
```

Second identical run: same command with `--id cs01-r08 --out ~/lab-runs/cs01/r08`.
Analysis: `python3 factory/plans/carpatsat/spike/analyze.py <run>/output/cs_out`.
Local tests: `pytest -q factory/plans/carpatsat/spike` (4 tests, no cluster).