# FINDINGS: PressGuard spike, n3 forwarding and the cost table

Renode 1.16.1, Zephyr 4.4.1, `stm32f4_disco`, one ELF on up to five machines (n0 channel A, n1
channel B, n2 plant, n3 network, n4 HMI), serial execution on the cluster through `./.lab`
(base image `renode-lab/base:zephyr4.4.1-renode1.16.1`). Status: wiring fixed in review
(`ps-sp4c`), the receive layer is one path per line (`ps-sp6`), and every line receives after
the review's two firmware fixes (2b, cz-ps-rx3).

## 1. The earlier bugs and fixes (kept, from ps-sp4)

1. **Every role word overwritten.** `gen_resc.py:94` tested `if role_words is not None:`, true for
   `False`, so with `--role-words` off every machine got 0xFFFFFFFF and every node printed
   `FATAL net uart`. Fixed: `if role_words:`.
2. **Connection ids used as array indices.** `frame_conn()` returned wire ids (0x51A00001 …), the
   injection table used 1..4 and `inject_poll()` looped `for (conn = CONN_B_IO; …)`, about 1.37
   billion `held[conn]` reads inside the 1 ms network timer (the `non existing peripheral at
   0x5AA07C38` warnings). Fixed: the four slots are indices 0..3 (`main.c:32-35`), `frame_conn()`
   returns them (`main.c:172-184`), `inject_poll()` loops `for (conn = CONNS; conn > 0u; conn--)`
   (`main.c:237`), and the ids only reach logs and CRC through `conn_ids[]` (`main.c:155`).
3. **50 us timer on every machine** (20,000 interrupts/s). Fixed to 1 ms (`main.c:55`), the frame
   goes out whole from the work thread with `uart_poll_out` (`frames.c:227-240`).

## 2. n3 forwarding (step 1)

### 2a. The receive layer, one path per line (ps-sp6, run `ps-sp6-trial-1`)

`frames.c` now has a `struct line` per receiving line (own line index 0, the network node's
second line index 1): each has its own 16 KiB ring, its own assembler state, its own
`first_us`, and counters `bytes`, `frames_ok`, `frames_bad`, `overflows`. Every line the
role uses gets `uart_irq_callback_user_data_set(dev, line_isr, &line)` + `uart_irq_rx_enable`
(`frames.c:309-321`), and the ISR only stores (`frames.c:61-95`). `line_poll`,
`frames_drain_own`, `frames_drain_other`, `frames_line_due_us` and the global
`first_byte_us`/`rx_cut` are gone. `frames_pending()` now tests the real `tail != head` of
each line (`frames.c:297-307`), which it never did before (`head != (tail + ring_len - 1)`).

Counters are on a new once-a-second `RXSTAT line=<i> bytes= ok= bad= ovf= calls=` line
(`frames_stats_log`, `frames.c:96-104`, started by an `rxstat_timer` in `main.c:915`).

### 2b. From bytes to frames: two firmware bugs (review, runs cz-ps-rx1..3)

ps-sp6 ended with "bytes arrive at n0/n1, no frame completes, n3 never reaches the plant".
Neither was Renode or the assembler:

1. **The channels and the plant stopped themselves one period after the start.** `channel_due`
   called `stop_at(start_us + CH_SCAN_US)` on scan 1 and `plant_step` called
   `stop_at(start_us + PLANT_STEP_US)` on step 1; `stop_at` keeps the *earlier* stop, so
   `stop_tick` fired after one period, set `stopping`, and the work thread did its last
   `frames_drain` and returned. Timers and the work queue kept scanning and sending, so the
   node looked alive. Run cz-ps-rx1 (drain counters added): n0/n1/n2 `drains=2` in 1 virtual
   s, `head=4218 tail=0` (nothing ever read), n3 `drains=879`. Both calls removed; the run's
   stop is the 2 h default or the explicit stop of the run script.
2. **The network node never launched its forwards.** `net_bytes` queued a forward on
   `tx_cell`/`tx_plant` but nothing scheduled `launch_work`, and `tx_step` re-armed only for a
   crossed frame; the queues drained only when something else woke the send engine, so the
   plant line carried almost nothing. `net_bytes` now schedules the launch
   (`k_work_schedule`, `TX_LAUNCH_US`), and `tx_step` re-arms while either queue is non-empty.

With both (cz-ps-rx3, 1 virtual s, five machines): n0 and n1 assemble 1532 frames/s each,
the plant 498/s (it received 0 before), n3 1018/s on `cellnet` and 498/s on `plantnet`,
**0 bad frames** on every line, no overflow, no `non existing peripheral` warning. The ISR,
ring and assembler of 2a are unchanged. The `CH_DEBUG` switch (`node/Kconfig`,
`KCONFIG_ROOT`, `debug_ch.sh`) is removed.

Lesson for the scenario: every receive path needs a liveness counter in its evidence (frames
per line per second); "the node logs scans and TX" does not show that it still receives.

## 3. Cost table (step 2)

### With every line receiving (review run cz-ps-cost1, the tree of 2b)

Same six cells, 5 virtual s each, 4 CPU, `bash run_spike.sh` after a `TRIAL=1` check (every
line assembles, 0 bad frames, no `non existing peripheral` warning). Wall seconds, peak RSS,
wall seconds per virtual second, `RX` lines on n0/n1, `FWD` lines on n3:

| machines | quantum | wall s | peak GiB | s per virtual s | RX n0 / n1 | FWD n3 |
|---|---|---|---|---|---|---|
| n0, n1 | 100 us | 22.23 | 0.82 | 4.45 | 1498 / 1499 | – (no n3) |
| n0, n1 | 1000 us | 18.78 | 0.80 | 3.76 | 1498 / 1223 | – |
| n0..n3 | 100 us | 83.35 | 1.61 | 16.67 | 5994 / 5993 | 8992 |
| n0..n3 | 1000 us | 58.24 | 1.31 | 11.65 | 4642 / 4642 | 7078 |
| all five | 100 us | 104.55 | 1.92 | 20.91 | 5994 / 5994 | 9110 |
| all five | 1000 us | 77.05 | 1.62 | 15.41 | 4639 / 4639 | 7196 |

The traffic is the cost: with the network forwarding (2b) the four- and five-machine rows cost
1.5-1.7 times the old ones. At 1000 us the channels lose 23% of their frames (4639 of 5994).

### The table of ps-sp6 (run `ps-sp6-cost-3`): not valid

Measured while the channels and the plant had stopped receiving one period after their start
and the network launched almost none of its forwards (2b): it shows the cost of a nearly
silent network (all five at 100 us: 63.28 s, 12.66 s per virtual s). Kept as a run id only.

### Before the wiring fix, run `ps-sp5-cost2-1214124110`

5 virtual s per cell, `run_spike.sh` (the first attempt, `ps-sp5-cost-1214121115`, was
discarded because `/usr/bin/time -v`'s clock reads 0.00 s here; the shell clock is used now).
Wall seconds, peak RSS, and wall seconds per virtual second:

| machines | quantum 100 us wall s / peak GiB / s per virtual s | quantum 1000 us wall s / peak GiB / s per virtual s |
|---|---|---|
| n0, n1 | 41.50 / 1.03 / 8.30 | 25.78 / 0.81 / 5.16 |
| n0..n3 | 50.82 / 1.20 / 10.16 | 20.87 / 0.86 / 4.17 |
| all five | 59.42 / 1.33 / 11.88 | 27.09 / 0.94 / 5.42 |

No `STEP_LATE` and no `non existing peripheral` warning in any cell. The channels are paced by
their own log traffic: at 1000 us they emit 981 lines instead of 3510 per 5 s, because the 1 ms
slice, the full UART and a ~7 ms wall time per scan starve the 2 ms slots.

## 4. Q1 identity

Run `ps-sp5-q1c-1214123944`: n1 boots with the **same** word as n0 (`role_word` 0x0A), then at
0.5 s the word `0x080FC000` is read (0x0000000A), the machine is reset in three variants
(`machine Reset` → n1.reset macro warning, `sysbus Reset`, and writing 0x0A again) and read back:
**0x0000000A every time**, n1 stays BOOTed as 0a. The firmware word survives a reset because the
reset does not touch that RAM address; nothing depends on the `.repl` initial value.

## 5. Q4 plant load

Run `ps-sp5-q4-1214123330`: the plant's `LOAD` is emitted per step (about 1 ms), not per second;
over 2.5 s after the boot second: busy 5702 us once (boot), then **p50 0 us, max 200 us per
second**, 8.9–14.6 ms of work per second; **0 `STEP_LATE`** in a 5 s run.

## 6. Q5 network hop

Same run: 33 `FWD` lines in 5 s, i.e. **6.6 frames per second** through n3. Every
`rx_last_byte_us` equals the `FWD` stamp, so the hop measures **0 us at 1 ms granularity**: the
forwarded frames arrive long before the receiver looks. The kernel has no scheduler ticks, but
the loop thread sits at the same PC (`0x800811a`) in all five samples of the breakpoint sample
(taken from the Q4 run, `LOOPPC 1..5`), so the wake is Zephyr's timer wake-up, not a tick.

## 7. Recommendation (review, from cz-ps-cost1)

**A five-machine run at the current traffic costs about 21 wall s per virtual s at 100 us**
(1.92 GiB): 8 virtual s take 2.8 minutes, 10 virtual s 3.5 minutes, before the build. The
contract's 5-minute harness budget leaves room for about 8-10 virtual s, not 15.

The cost follows the frame rate: every channel scans every 2 ms and the network carries
about 1800 frames per virtual s. Options, cheapest first:

1. **Lower the telegram rate** (a spec change): the spec has 4 ms telegrams per connection,
   a 2 ms crosslink and a 2 ms scan (`factory/plans/pressguard/SPEC.md` sections 3 and 6).
   Doubling all three periods roughly halves the frames, but the 20 ms watchdog and the
   stopping distance of section 5 must be recomputed with them. Measure the all-five row
   again with the slower rates before deciding.
2. **Shorter runs**: the scripted events live in the first 2 s; 6-8 virtual s per run.
3. **Quantum 1000 us**: only 26% cheaper here and it loses 23% of the channel frames: no.
4. Plant and network as C# peripherals: the two-channel row alone is 4.45 s per virtual s;
   it costs the scenario its trusted-firmware plant and black channel, so only if 1 and 2 are
   not enough.

Q2, Q3 and Q6 are still unmeasured; `analyze.py` can answer them now that frames arrive.

## 8. Rates probe (review, runs cz-ps-rates1, cz-ps-rates2)

[`rates.sh`](rates.sh) builds the node in variants and runs all five machines, quantum 100 us,
5 virtual s each, one Renode at a time in a 4-CPU job. The periods and a `LOG_FRAMES` /
`LOG_NET_FRAMES` switch are `EXTRA_CFLAGS` overrides in `node/src/main.c`. "Doubled" means
telegrams (`OUT`, `INPUT`) every 8 ms, crosslink `XSTATE` and the channel scan every 4 ms.
Wall seconds include Renode's start (about 3.5 s).

| Variant | Tick | Periods | Per-frame log lines | Wall s | Wall s per virtual s | Peak GiB | Frames ok at n0 |
|---|---|---|---|---|---|---|---|
| base | tickless 10 kHz | spec | all nodes | 105.0 | 21.0 | 2.01 | 7696 |
| tick2k | fixed 2 kHz | spec | all nodes | 93.5 | 18.7 | 1.90 | 7694 |
| nolog | fixed 2 kHz | spec | none | 68.4 | 13.7 | 1.58 | 7688 |
| slow | fixed 2 kHz | doubled | all nodes | 57.5 | 11.5 | 1.45 | 3946 |
| slownolog | fixed 2 kHz | doubled | none | 45.5 | 9.1 | 1.30 | 3944 |
| slowev | fixed 2 kHz | doubled | network node only (`FWD`) | 51.7 | 10.3 | 1.34 | 3944 |

- `base` reproduces cz-ps-cost1 (104.55 s), so the rows compare.
- Every variant: 0 bad frames, 0 overflows, the plant 5995 steps with 0 late steps.
- The fixed tick saves only 11% here: the traffic, not the kernel tick, sets the cost.
- A log line per frame costs about a quarter of the run.
- Halving the frame rate costs about half.

**Decision (review, 2026-12-14):**
- Fixed 2 kHz tick on every node, as the contract says.
- Doubled periods: 8 ms telegrams, 4 ms crosslink, 4 ms scan.
- Per-frame lines only on the trusted network node, whose `FWD` log is the evidence. The
  channels' consoles are not graded.

At about 10.3 wall s per virtual s, a 5-minute harness run holds about 25 virtual s. SPEC.md
must therefore:
- recompute the response-time and watchdog figures of sections 3, 5 and 6 for the doubled
  periods (the 20 ms partner-lost and the F8 "+24 ms" rules scale with the telegram period);
- compress the fault plan of section 6 (today F8 at 40-75 s and X1 at 90-98 s) into
  25 virtual s.

Keeping the spec rates would leave about 15 virtual s (18.7 wall s per virtual s with all
logs).
