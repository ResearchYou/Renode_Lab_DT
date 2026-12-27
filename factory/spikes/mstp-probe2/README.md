# bn02 probes: the usage wait, gaps inside a frame, the sole master

Three points the bn01 spike left open ([../mstp-probe/README.md](../mstp-probe/README.md)). One pod,
`bn02-p1` (2 CPU, 3 Gi, 74 wall s, peak 1.07 GB), four rows. Prediction:
[PREDICTION.md](PREDICTION.md), commit `2487d68c`, 01:49:20 on 28 Dec; pod started 01:49:47.
Firmware: the spike's with the wait method, usage wait, frame-abort time and a P1 mode set by a
proprietary frame of the model (`fw/src/main.c`); `BusPeer.cs` is the spike's (only `#` plan lines
added); plans from `gen_plan.py`; logs in `~/lab-runs/bn02/p1/output/output/`.

```bash
python3 -B answers.py p1 p1.bus.log p1.plan     # likewise p2, p3 (rows p3a, p3b)
```

## Answers

| P | Question | Answer | Run, row | Quoted line |
|---|---|---|---|---|
| P1 | Where do retry and search land for W = 20..35 ms? | Sleep to an absolute tick and `k_timer`: W-0.49 to W+0.01 ms. A relative queue timeout: W+0.01 to W+0.51 ms. 30 events each, table below | bn02-p1 `p1` | `relative      25 ms retry  us n=30 least=25049 med=25288 most=25503` |
| P2 | Can "drop an unfinished frame after a silence of N ms" be judged? | **Yes**, from the next complete frame, both ways: without the rule a new frame after a cut one is swallowed; with it at 45 ms a frame with a 60 ms gap is not completed. 3 of 3 in every cell, no exception | bn02-p1 `p2` | `0 100 new pfm 0/3 3/3` and `95 100 new pfm 3/3 3/3` |
| P3 | The sole master | The token is made at 550.0 ms, 31 polls 25.0 ms apart end at 1.300 s, first data frame (alone) at 1.325 s, then one address every 270 ms. The new master was polled 7.31 s (seed 1, address 3) and 2.09 s (seed 2, address 14) after it appeared and got the token 7 ms later | bn02-p1 `p3a`, `p3b` | `polled 7314259 us after the join, token to it 7321057 us after` |

**P1, microseconds from the last byte of the firmware's frame to the first byte of the next.**
"retry" is the token sent again, "search" the first poll after the retry also went unused.

| W | Absolute tick: retry least/most, search | `k_timer`: retry, search | Relative timeout: retry, search |
|---|---|---|---|
| 20 ms | 19518/20002, 19998 | 19519/20003, 19998 | 20014/20512, 20498 |
| 25 ms | 24518/24997, 24998 | 24516/25002, 24998 | 25049/25503, 25498 |
| 30 ms | 29513/29997, 29998 | 29539/29988, 29998 | 30029/30503, 30498 |
| 35 ms | 34512/35006, 34998 | 34530/35014, 34998 | 35027/35500, 35498 |

So a statement can ask for "25 to 30 ms" and a validator window of 20 to 40 ms holds every method
with 5 ms or more. This carries decision D2.

**P2, what the parser does.** A gap shorter than the firmware's own limit: the rest completes the
frame and it is answered. A longer gap: the partial frame is gone and the rest is noise; a new
complete frame is answered. With no limit, the new frame's bytes fill the old one, the check value
fails, and the frame after that is answered again (the parser resynchronises). The two behaviours
differ on every case, so the rule is graded: gaps of up to 12 ms must be kept, a gap of 130 ms or
more must drop. No bit time is needed. This carries decision D3's frame list and bends nothing.

**P3, costs.** 22 virtual s: 9.5 and 10.6 wall s, 17.1 and 19.4 processor s, Renode 0.79 to 0.81 GiB.
A sole master is cheap on this twin (cheaper than the busy ring, 39 processor s for 30 virtual s).
The maintenance interval of the probe (50 tokens of 5 ms, one address each) makes a full round of
31 addresses take 8.4 s; a graded "found within" rule must be a time, and a smaller address range
keeps the run short. The spec takes master addresses 0..15.

## Against the prediction

P1: as predicted (sleep and timer W-0.5..W, relative W..W+0.5). P2: as predicted. P3: the sole
master is declared at 1.32 s (predicted 1.33) and found both joiners within 8 s; polls come every
270 ms, not 250 (the 5 ms waits round up to a tick). Cost as predicted (under 60 wall, 90
processor s).
