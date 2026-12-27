# TokenBus spike (bn01): a master node on a token-passing RS-485 bus (MS/TP style)

**Verdict: go, narrowed** to frame order and millisecond deadlines; no rule in bit or byte times.
One machine (STM32F4, Zephyr 4.4.1, Renode 1.16.1, 2000 ticks/s, quantum 100 us) with one model,
`BusPeer.cs`, on USART2 that plays all other masters and the requester.

Files: [MSTP-FACTS.md](MSTP-FACTS.md) (protocol facts with file:line), `frames.py` (check values),
`BusPeer.cs`, `fw/` (probe firmware, not a reference solution), `gen_plan.py`, `judge.py`
(validator sketch), `q1.py`, `measure.py`, `run.sh` (in the pod: `bash run.sh name:kind:seed:method:wrong`),
[PREDICTION.md](PREDICTION.md). Runs: `~/lab-runs/bn01/<run>/output/output/`.

```bash
python3 -B judge.py <row>.bus.log <row>.plan            # findings and SUMMARY
python3 -B measure.py lost q2a/output/output/q2l0.bus.log
python3 -B q1.py q1a/output/output/q1a.bus.log
python3 -B frames.py --ref-crc <reference crc.c>
```

## Answers

| Q | Answer | Run | Quoted log line |
|---|---|---|---|
| Q0 | Facts table: 7 frame facts, 10 timing and 5 count rows, 23 state rows. No test vector in the files: check values computed from the polynomials; both listed tables equal (256 of 256) | none | `token 3->5: 55 ff 00 05 03 00 00 fa  header residue 55` |
| Q1 (i) | No baud time. 8 bytes by `uart_poll_out` arrive within 2 us, by the interrupt API within 8 us | bn01-q1a | `100004 RX a0` ... `100005 RX a2` |
| Q1 (ii) | A byte sent by the model reaches the ISR 2 us later: least, median and most of 200 are 2 us. The cycle counter reads 4.4 to 5.6 us ahead of the send time (offset from boot) | bn01-q1a | `300260 TX 0 00` / `300262 MARK b=00 cyc=50444421` |
| Q1 (iii) | Full duplex: 100 bytes each way, none lost or reordered; 86 firmware bytes fell inside a model frame and are marked | bn01-q1a | `600300 RX b0 busy` |
| Q2 | Poll answer 16/16/20 us, token use 17/17/21 us, regeneration 549.73 ms (k_sleep, k_timer) or 550.00 ms (cycle compare) against 550 nominal | bn01-q2a | `654003 654005 fw type=1 dst=6 src=5` (`--frames`, 549843 us after the last byte at 104160) |
| Q3 | 3 seeds, each twice in one pod: logs byte-equal per seed; the probe passes on all 3 | bn01-q3a | `SUMMARY pass frames=5556 fw=1591 findings=none` |
| Q4 | 5 of 5 wrong firmwares caught on both seeds (one only after a judge fix); the `k_msleep(1)` poller passes every check | bn01-q4a, q4b, q4c | `FINDING regen-early t=21911790 after 499941 us of silence, slot opens at 550000` |
| Q5 | 30 virtual s: 18.7/20.7/23.0 wall s, 35.5/39.4/43.8 processor s, Renode 0.86 to 0.95 GiB | bn01-q3a, q4c | `== r2a:ring:2:0:0 rc=0 wall=22.97s user=38.84s sys=4.97s maxrss=950796kB` |
| Q6 | Receive path, wait method, immediate or postponed reply, poll order: none is pinned (first two flown) | bn01-q4c, q2a | `w6s1 ... SUMMARY pass frames=5451 fw=1562 findings=none` |
| Q7 | Go, narrowed. Level 1 about 140 typed lines, level 2 about 95 | all | |

## Q2: distributions and rules

Microseconds from the model's last byte to the firmware's first byte, 50 or more events.

| Rule | `k_sleep` to a tick | `k_timer` | tick sleep, then cycle compare | n |
|---|---|---|---|---|
| (a) answer a poll | 16/16/20 | (not used: event-driven) | 16/16/19 | 50 |
| (b) use the token | 17/17/20 | 17/17/21 | (not flown) | 517 |
| (c) make a token, nominal 550000 | 549734/549734/549843 | 549733/549734/549846 | 550000/550001/550001 | 52 |

| Graded rule | Limit in `judge.py` | Natural design | Margin | Nearest wrong design |
|---|---|---|---|---|
| Poll answered, token used | 15 ms | 16 us to 1.5 ms (polling) | 90 % | a main loop that sleeps 20 ms |
| Token made in own slot | 545 to 555 ms | 549.7 to 551.0 ms | 4 ms or more, 40 % of a slot | a slot early 540, late 560, no slot 500 |
| Retry, then search | 19 to 37.5 ms | 24.7 to 25.5 ms (standard allows 20 to 35) | 5 ms or more at 25 ms; 0.5 ms at a 20 ms design | no retry; a 100 ms wait |
| Reply or Reply Postponed | 250 ms | under 1.5 ms | 99 % | replies only with the token (data then is late or unpostponed) |
| Frames per token | 1 data frame | 1 | a count | 3 |

A statement should say "wait 25 to 30 ms for the next station": a 20 ms design can expire one tick
early and sits near the lower limit. Turnaround (1.04 ms), frame gap and driver release are not graded.

## Q3: the whole run

Plan: three masters, one stops (about 6.5 s), a new one joins (9.5 s), the lowest takes the token,
sends one frame and dies (21.5 s); 4 requests (2 answerable at once, 2 after 300 ms), a frame with a
wrong header check, a poll for an absent station.

| Seed | md5 of both runs | Frames | Judge | Retry | Search | Regeneration | Reply now / Postponed / data later (us) | Poll answer |
|---|---|---|---|---|---|---|---|---|
| 1 | d549fa5d... equal | 5556 | pass | 24854 | 24998 | 549941 | 28 / 21 / 300386, 310389 | 16 |
| 2 | 3f18355e... equal | 7600 | pass | 24956 | 24998 | 549668 | 28 / 21 / 305601, 308620 | 16 |
| 3 | 992ffa6b... equal | 6221 | pass | 24722 | 24998 | 549905 | 28 / 21 / 309965, 310224 | 16 |

The bad frames drew no reaction. Run bn01-q4c row `r1c` repeated seed 1 in another pod: same md5.

## Q4: separation (seeds 1 and 2)

| Wrong firmware | Predicted | Flown | Both seeds |
|---|---|---|---|
| never makes a token | no-token finding | `no-regen:1` | yes |
| makes it at 500 ms, no slot | regen early | `regen-early:1` | yes |
| answers polls for others | out of turn | `out-of-turn:82/112`, `noise:1` | yes |
| sends 3 data frames | frames per token | `frames-per-token:64` | yes |
| does not watch its successor | no retry | first only `reply-missing:1`; with the added rule `no-retry:29`, `reply-missing:1` | yes |
| polls with `k_msleep(1)` | nothing in the log | pass (answers 0.01 to 1.5 ms) | not caught |

The fifth was hidden because a master with a lower address makes the token again after 520 ms and
the bus carries on. The judge now fails a token that nobody took and nobody resent (commit
112aed72); the rows were judged again from the same logs.

The poller costs 87684 instructions per 100 ms of silent bus against 30600 (2.9 times, bn01-q4c
`l0`, `w6l`). A ring run has only 4 or 5 such windows, and with traffic the poller executes fewer
instructions than the interrupt design (33 M against 56 M). **Do not grade it.**

## Q5: cost

Seven runs of the probe: 18.7/20.7/23.0 wall s, 35.5/39.4/43.8 processor s, 879/895/971 MiB.
All 21 ring rows: 13.9/19.8/23.5 wall s, 26.0/37.5/44.6 processor s. Whole evaluation about 16 s
build + 23 s Renode + the validator: **about 45 s** (estimate). Processor budget, three times the
most: **135 s**. Six rows with a build took 145 s of pod command time (bn01-q3a).

## Q6: free design

1. Receive path: interrupt and queue, or polling (both pass; async API not flown).
2. Silence timer: absolute-tick sleep, `k_timer`, cycle compare (all flown, Q2).
3. A request that can be answered at once may be answered or postponed (judge accepts both).
4. Which station is polled and when, after the required search: the judge only requires that a
   joining master gets the token in the end (not flown with another order).
5. Wait before using the token (up to 15 ms) and the usage wait (20 to 35 ms).

## Q7: verdict and levels

**Go, narrowed.** Byte delivery is instant outward and 2 us inward, logs repeat byte for byte, a
30 s run costs 23 s, and five faults separate on two seeds. Narrowed because bit-time rules do not
exist on this twin.

- **Level 1, "take your turn":** frame parse and build with both check values, answer the poll,
  use and pass the token, answer a request. About 140 typed lines (receive interrupt given).
- **Level 2, "keep the bus alive":** make the lost token in your slot, watch and retry the next
  station, search for a successor and for new masters, Reply Postponed. About 95 typed lines.

The line figures are counts of the probe's functions: the whole `fw/src/main.c` is 389 non-blank
lines by `pace.py`, 382 without comments, of which the measurement mode, wrong switches and three
wait methods are not participant code. No starter exists yet.

| Check | Level | Evidence (model's log only) |
|---|---|---|
| frame-check: header, data check, source | 1 | firmware bytes |
| poll-answer, token-use, reply-time, reply-missing (with the drawn number) | 1 | request and answer times and bytes |
| out-of-turn, frames-per-token, noise (bad or foreign frames ignored), successor | 1 | order of frames |
| regen-early, regen-late, no-regen | 2 | silence before the first firmware byte |
| no-retry, retry-time, new-master, alive | 2 | times after a passed token |

**The twin cannot observe:** collisions (both sides' bytes simply arrive), byte time of the
firmware's own bytes (a frame takes 0 to 8 us), turnaround as a minimum, driver enable, noise
below a byte. Overlap is visible (the `busy` mark) and counts as out of turn.

**Three things that could still kill it.**
1. Size: level 1 at about 140 lines of protocol state may not fit one block; if a persona pilot
   shows that, give the frame codec in the starter and level 1 drops near 75.
2. The other masters repair the participant's mistakes (seen in Q4). Every level-2 check needs a
   plan in which the fault cannot be repaired before it is seen, and a wrong firmware that proves it.
3. The constants are a library's, not the standard's text (usage 35 against 20 in its own comment,
   reply 245/250 against 250/255). The statement must be the standard, "in the style of MS/TP".

Also open: Tframe_abort by gaps in the model's frames and the sole-master path were not flown; the
model's masters are simplified (no reply timeout subtleties, one data frame only when dying).

**Name:** `LandingTurn` (the stairwell landing, taking its turn) or `TurnKeeper`.

## Where the prediction was wrong (commit 5d0fdf2c, 01:24; first pod 01:28)

- Q1 (ii): guessed up to one quantum (100 us); it is 2 us every time.
- Q2: guessed `k_sleep` to an absolute tick 0 to 500 us late; it is 267 us early like `k_timer`.
  Poll and token answers guessed 30 and 40 us, measured 16 and 17.
- Q4: the unwatched pass was not caught by a retry rule until the judge was fixed.
- Q5: memory guessed 700 MB, is about 0.9 GiB; evaluation guessed 60 s, estimated 45.
- Q7: levels guessed 130 and 90 lines, counted about 140 and 95. Q3 and Q6 as guessed.

No line of the reference files is in this tree: every tracked line here was compared with every
reference line of 20 or more characters (1321 of them, `#include` left out): 0 matches.
