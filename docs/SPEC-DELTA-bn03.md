# What step 1 measured against the SPEC

Nothing in the hub was changed and no limit was tuned. Runs are under `~/lab-runs/bn03/`; numbers
come from `trusted/tools/measure.py`. No difference was found between the check sets of the twin
and of `bus.py` (first risk, section 9): `q1a`, `q1b`, `q1c`, 35 runs, and the stub firmware (`stub`, 3 runs, the
same frame sequence as `bus.py`'s `dead`, the model masters' own lost-token path included).

## Proposed changes

| Section | Old sentence | New sentence | Measurement |
|---|---|---|---|
| 5, budget | "Budget: 60 processor s at level 1, 135 at level 2 (three times the estimate of the reference's most ...)" | "Budget: about 50 processor s at level 1 and 110 at level 2, three times the smoke firmware's most; step 4 measures the reference." | most of 11 runs a level 16.5 and 35.8 (`q5`) |
| 5, never-sleeping | "at 25 processor s a virtual second (assumed, the contract's figure) it reaches 2.4 of 8 s and 5.4 of 26 s" | "at 34 processor s a virtual second (a loop on the receive register; 75 for a `k_yield` loop on `tk_bus_get`) it reaches 1.5 of 8 s and 3.2 of 26 s with budgets 50 and 110." | `q5`: 33.8, 34.6; 76.9, 74.2 |
| 8, memory | "Renode 0.8 to 1.0 GB, pod peak about 1.1 GB" | add: "a firmware that never sleeps takes 1.8 GB." | `q5`: `maxrss` 735404..889444 kB plain, 1756316..1845720 kB spinning |
| 9, hand-over | "time to hand over a 21-byte frame: 1 us a byte" | "5 us for 21 bytes." | `q2` outbox: 5 us first to last byte, n=100 |
| 9, outbox | "the outbox register read at each token: no cost" | "22 instructions with nothing due, 33 with a report." | `q2` outbox, n=100 each |

## Every assumed constant

| What | Model | Measured (n, least, median, most) |
|---|---|---|
| a model byte, us | 260 | 7000: 260, 260, 260 |
| last model byte to first firmware byte, blocking, us | 16 | 1000: 5, 14, 17 |
| through a 1 ms poll, us | 1016 | 1000: 11, 766, 1499 |
| 21-byte hand-over, us | 20 | 100: 5, 5, 5 (firmware's clock: 7, 7, 9) |
| slow point, request to `READ`, ms | 300.0 | 100: 300.496, 300.497, 300.497 |
| 300-byte frame with a token inside | counted through | one long frame counted and nothing from inside; good frames taken = sent on 10 runs (967..3083) |
| tokens received a second | (no number) | L1 40.9..46.8, L2 60.0..74.6 (whole run); twin = model within 0.2 % |

## Margins touched by a difference of more than a quarter

- **1 ms poll** (median 25 % under, most 48 % over 1016): R3 and R5, 1 - 1499/15000 = **90.0 %** (model 93.2 %);
  R6 and R14, 1 - 1499/250000 = **99.4 %**.
- **Hand-over** (a quarter of the model): R3 and R5 judge the first byte, not the last: unchanged.
- **Outbox read** (cost against none): under 1 us of R3's 15000.
- **Spinning** (36 % and 3 times over 25): `never_sleeps` must stay under half the run:
  50/34 = 1.5 of 8 s (**19 %**), 110/34 = 3.2 of 26 s (**12 %**). `bus.py`'s `SPIN_SECONDS = 25` cuts its
  log at 2.4 and 5.4 s, so its shares for that row (`reply`, `retry`, `new-master` ...) are of a longer
  run than the twin's; step 4 should set 34 and run the study again.

## Where the two rings part

The check sets are equal in all 35 runs, but the frame sequences are not always: the twin's waits
end on a tick up to 0.5 ms early and the model's react in 16 us plus 1 us a byte, so after many
tokens the two differ by up to 2 ms (9 ms at the end of a run). The first difference is then always
a planned instant that falls between the two tokens, for example `bn03-q1a` `l1s2-plain`: planned
request at 924783; twin's master 13 had its token just after and asked (`928189 13 type=5`), the
model's just before and passed it on (`926848 13 type=0`). Neither side differs from section 2.
