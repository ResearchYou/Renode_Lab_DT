# Tickless probe (sk01): sleeping, waking and polling on `stm32f4_disco`

Feasibility spike for the candidate "Tickless" (`factory/plans/CANDIDATES-S3.md`, C1). Zephyr 4.4.1,
Renode 1.16.1, 2000 ticks/s, global quantum 100 us, serial execution. The trusted side is
`TicklessProbe.cs`: a peer on USART2, an IRQ line on NVIC 62, a status register at `0x50000000`, and
counters (USART2 bus accesses, `ExecutedInstructions`, SysTick wraps sampled every 100 us). The
firmware is `fw/src/main.c`, chosen with `-DAPP_MODE`. Prediction: `docs/prediction.md`, commit
`c1264d92` (2026-12-27 01:18:17 +0200); first run `sk01-inspect` 01:18:34.

Runs are under `~/lab-runs/sk01/` and `~/lab-runs/sk01b/`. All times are virtual unless "wall".

## Answers

| Q | Answer | Evidence (run, file, quoted line) |
|---|---|---|
| Q1 does the kernel stop ticking? | Yes. Over 10 s of `k_sleep(1 s)`: SysTick wraps **111** tickless against **20000** ticking; instructions **44116** against **3074729** (70x). Not 10 wakes: SysTick has 24 bits at 168 MHz, so tickless still wakes about every 100 ms. Wall time barely differs (9.1 against 10.9 s). | `sk01b-q14c`, `log.txt`: `10000000 CKPT t=10000000 instr=44116 wraps=111 loadw=131 ...` (tickless) and `... instr=3074729 wraps=20000 loadw=1 ...` (ticking); `RENODE q1_y rc=0 wall=9.13`, `RENODE q1_n rc=0 wall=10.92`. |
| Q2 wake by UART | On time in both builds: request to first answer byte 7.66 us (ticking: one of twenty 8.90). No lost request, no tick of delay. | `sk01-rest`, `output/output/model_q2_y.log`: `500000 TX req=0 i=3 b=FF`, `500007 RX raw=500005.55 sync=500007.66 b=00`; `analyze.py q2`: `n=20 min=7.66 median=7.66 max=7.66 requests=20 wrong_or_missing=0`. |
| Q3 wake by an edge | On time in both builds: raise to status read 4.45 us, all twenty. Every raise gave a second read with status 0 (the level line stays pending in the NVIC while the ISR masks it, by our reading), so one edge costs two work items with this firmware. | `sk01-rest`, `output/output/model_q3_y.log`: `700000 RAISE seq=0`, `700004 READ raw=700002.66 sync=700004.45 latency_us=4.449... status=01`, `700008 READ ... status=00`; `analyze.py q3`: `n=20 min=4.45 median=4.45 max=4.45 extra_reads_status0=20` (both builds). |
| Q4 wake by its own timer | **Late by one tick every period, both builds.** `k_sleep(K_MSEC(1000))` period: tickless median 1000505.04 us, ticking 1000489.99 us; twenty periods take 10 ms more than 20 s. The kernel adds a tick to a relative timeout (`timeout.ticks + 1`). | `sk01b-q14c`, `output/output/model_q4_y.log`: `1000571 RX raw=1000569.41 sync=1000571.29 b=54`, `2001076 RX ... b=54`; `analyze.py q4`: y `n=20 min=1000499.21 median=1000505.04 max=1000505.06 sum=20010095.05`, n `min=1000484.30 median=1000489.99 max=1000490.00 sum=20009794.20`. `sk01b-q5b`, `log.txt`: `111: to->dticks = timeout.ticks + 1 + ticks_elapsed;`. |
| Q5 sleeping or polling? | Yes, from the model's counters, not from the answers. Instructions per virtual second: sleeping ~3.5 k, `k_msleep(1)` poller ~877 k, `k_yield` poller 100 M (the CPU never stops). USART2 reads: ~31, ~1.3 k, ~897 k per second. Table below. Two runs give the same counts. | `sk01b-q5b`, `log.txt`: `== Q5a r1` `2000000 CKPT t=2000000 instr=18015 wraps=20 loadw=0 ur=109 ...`; `== Q5c r1` `... instr=1761322 wraps=1332 ... ur=2710 ...`; `== Q5b r3` `... instr=200000000 wraps=99 ... ur=1793158 ...`; `CMP q5c r1 r2: identical`, `CMP q5b r1 r2: identical`. |
| Q6 repeatability and cost | Byte-identical peer logs of two runs in one pod. 30 s asleep with ten requests: 18.27 and 17.42 s wall, Renode max RSS 757228 kB (739 MiB); pod peak 952496128 B (908 MiB, builds included). | `sk01-rest`, `log.txt`: `RENODE q6_a rc=0 wall=18.28`, `CMP q6 a b: identical`, `Maximum resident set size (kbytes): 757228`, `"memory_peak_bytes": 952496128`. |

### Q5 numbers (`sk01b-q5b`, all builds tickless, the same twenty-request plan)

| at virtual time 2 s | (a) semaphore | (c) `k_msleep(1)` | (b) `k_yield` | c / a | b / a |
|---|---|---|---|---|---|
| instructions | 18015 | 1761322 | 200000000 | 98 | 11102 |
| USART2 reads | 109 | 2710 | 1793158 | 25 | 16451 |
| SysTick wraps | 20 | 1332 | 99 | 67 | 5 |
| wall s / max RSS of the whole Renode run | (20 s run) 12.3 / 712 MiB | (20 s run) 23.5 / 800 MiB | (2.2 s run) 170.3 / 1891 MiB | | |

At 20 s, (a) against (c): instructions 80423 against 17549360 (218x), reads 670 against 26904 (40x),
wraps 202 against 13327 (66x). (b) has no 20 s figure: it was OOMKilled at 20 s (`sk01-q5`, 2 GiB,
three times) and at 5 s (`sk01b-q5`, 3 GiB). Its max RSS was 1317 MiB after 1.2 s and 1891 MiB
after 2.2 s (96.6 and 170.3 s wall). The model does not cause this: without the sampler it was
1889 MiB and without the sampler and the USART2 hooks 1872 MiB over the same 2.2 s
(`sk01b-q5mem`: `Maximum resident set size (kbytes): 1934328` and `1917304`; `ur=0` in the second).

Answer latency: (a) 7.66 us, (b) 9.51 us (three requests in 2.2 s), (c) 4.6 to 6.0 ms (this
firmware reads one byte per poll). All answers right (`analyze.py q2` on the three logs).

Wall time and RSS of runs of different virtual length are not comparable as factors; (b) costs about
75 wall s per virtual s. `halted` in the CKPT lines was 0 in every run, also asleep: that property
does not show WFI.

## Where the runs differ from the prediction

- Q1: tickless has 111 SysTick wraps, not about 10 (24-bit counter). Wall time is about the same in
  both builds, not "much lower". The separator is the instruction or wrap count.
- Q2: 7.66 us, not 100 to 400 us. Q3: 4.45 us, not 101 us, and an extra read with status 0.
- Q4: tickless is **not** exact: 1000505 us, not about 1000100. Ticking is 1000490 us.
- Q5: (b) reads about as predicted; (b) costs ~75 wall s per virtual s, not 25, and its memory grows
  until the pod dies. SysTick wraps do not rank (b) above (c).
- Q6: as predicted.

## What a scenario could grade from the peer's log

- That every request is answered, with the right bytes, and the delay from its last byte (us).
- That an edge is followed by a status read, its delay, and extra reads.
- Each period of a self-timed wake and the drift over twenty of them (500 us per period here).
- From the model's own counters: USART2 bus accesses, instructions and SysTick wraps per second.

## What it could not

- Sleeping against polling from latency alone: 7.66 us (a) against 9.51 us (b).
- Sleep itself (WFI): no halted state was seen; only instruction and wrap counts stand for it.
- Current or battery use, the baud time of bytes (all four arrive at one instant), a wake from STOP
  (not tried). A poller of a RAM flag makes no bus access; only the instruction count would see it.

## How to repeat

From the worktree's root (`export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH`):

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/tickless-probe \
    --firmware-path /work/p --cpu 1 --mem 3Gi --timeout 1800 --collect /workspace/output \
    --id <tag>-<group> --out ~/lab-runs/<tag>/<group> --cmd 'bash /work/p/run.sh <group>'
```

| group | questions | takes (pod wall s) |
|---|---|---|
| `q14` | Q1, Q4 | 143 (`sk01b-q14c`) |
| `rest` | Q2, Q3, Q6 | 202 (`sk01-rest`, `--mem 2Gi`) |
| `q5short` | Q5 | 499 (`sk01b-q5b`, peak 2043 MiB; needs `--mem 3Gi`) |
| `q5mem` | Q5, memory of (b) | 372 (`sk01b-q5mem`, `--mem 3Gi`) |

Without `--collect` only `log.txt` comes back. Numbers from the collected logs:
`python3 factory/spikes/tickless-probe/analyze.py q2|q3|q4 <model log>...`.

The other groups of `run.sh` (`q5`, `q5run1`, `core`, `all`) give the `k_yield` build 20 s and run out
of memory. `inspect*.sh` and `Inspect*.cs` are the interface probes of `sk01-inspect` to `-inspect4`.

## The runs

| run | flew | completed? | holds |
|---|---|---|---|
| `sk01-inspect`, `2`, `3`, `4` | sources and Renode interfaces | yes | the SysTick driver, reflection dumps |
| `sk01-core`, `core2` | Q1 to Q4, Q6 | pod yes, model did not compile | no data |
| `sk01-core3` | Q1 to Q4, Q6 | yes | Q1 instructions (wraps counter broken), Q4 |
| `sk01-core4` | Q1, then Q2 | OOMKilled (event timer re-fired every 1 us) | Q1 lines in `log.txt` |
| `sk01-rest` | Q2, Q3, Q6 | yes | Q2, Q3, Q6 |
| `sk01-q5`, `q5b`, `q5c` | Q5 | OOMKilled in (b) | (a) up to 20 s |
| `sk01b-q14` | Q1, Q4 | yes, outputs not collected | Q1 lines in `log.txt` |
| `sk01b-q14c` | Q1, Q4 | yes | Q1, Q4 |
| `sk01b-q5` | Q5 (b at 5 s) | OOMKilled in (b) | (a), (c) at 5 to 20 s |
| `sk01b-q5b` | Q5 | yes | Q5 |
| `sk01b-q5mem` | Q5, (b) without sampler and hooks | yes | the memory growth is not the model's |
