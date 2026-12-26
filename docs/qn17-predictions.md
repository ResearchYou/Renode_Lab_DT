# qn17 predictions, written before the flights of each item. Never edited afterwards; measured numbers are added beside.

## P1: F7 is S1's, and the junk with the length that never comes is the first (written 26 December 03:15, before any flight)
Change: F7's lost acknowledgements and junk belong to S1 (slot 1, no station's frame between the beacon and it);
`7E 14 3B C4 91` stands in front of the first beacon that answers, which always asks for a copy. The dead station
of level 2 is S2, S3 or S6.
- parser-waits-for-length (level 2) fails beacon-resync at 60 of seeds 1 to 60 (before: passes every run check at
  8 of seeds 1 to 30).
- l2/reference and the four accepted trees: 60 of 60 each.
- margins.json: no margin moves by more than 2 points (the events of the seeds stay; dead station S1 becomes S3).
- tests/mutations_l2/EXPECTED: parser-waits-for-length gets always=beacon-resync,native-tests
  sometimes=retransmit and loses its note; s3-one-copy becomes s1-one-copy, same line. No other set changes.
  tests/mutations/EXPECTED: no line.

Measured (simulation, seeds 1 to 60, level 2, this commit's parent): parser-waits-for-length passes 0 of 60 and
fails beacon-resync at 60 of 60 (retransmit at 27); the reference and the four accepted trees 60 of 60 each. On
51c1f95a the tree passes beacon-resync at all six seeds of the new test (1, 3, 7, 10, 19, 20). The margins are
read from the Renode rows after the build.

## P2: the time mask (26 December: measured, hypothesis refuted, the draw is unchanged; no flight, so no prediction)
Tool: [gap_sweep.py](../tests/margins/gap_sweep.py), seeds 1 to 60 of the level's draw, one disturbance added to every
working station with its start the gap before that station's P; the specified detector replayed. A draw counts when
all five picks stay within 1 sample of the undisturbed ones. Level 2 (F8's knock, without its own F8):

| gap s | draws within 1 sample | stations within 1 sample | stations picked | shift in samples |
|---|---|---|---|---|
| 2 | 0 of 60 | 0 of 300 | 38 of 300 | 17 to 53 |
| 4 | 0 of 60 | 0 of 300 | 33 of 300 | 17 to 43 |
| 6 | 0 of 60 | 0 of 300 | 35 of 300 | 18 to 43 |
| 8 | 0 of 60 | 0 of 300 | 35 of 300 | 17 to 53 |
| 10 | 0 of 60 | 0 of 300 | 300 of 300 | 13 to 41 |
| 11 | 60 of 60 | 300 of 300 | 300 of 300 | -1 to 1 |
| 12 | 60 of 60 | 300 of 300 | 300 of 300 | 0 to 0 |

The knock holds the ratio 84 to 103 samples (median 96). **G = 11 s** by the rule of the brief: the 10 s LTA has to
have dropped the knock. Level 1 (a 0.1 s bump at 5 Hz, twice the station's noise; 30 draws, it reaches 4.0 at 28
of 150 stations) has not reached 30 of 30 at 12 s:

| gap s | draws within 1 sample |
|---|---|
| 2 | 9 of 30 |
| 4 | 10 of 30 |
| 6 | 10 of 30 |
| 8 | 11 of 30 |
| 10 | 23 of 30 |
| 11 | 28 of 30 |
| 12 | 29 of 30 |

(A bump of 5 times the noise holds a median of 54 samples and the reference picks the bump itself.)

Why this refutes the hypothesis. A tree with "no pick before sample T, then the first crossing" passes a run when
every working station's P is after T and no disturbance falls between T and its P. A disturbance has to start G
before the P, so **every run whose earliest P is in (T, T + G] passes**, wherever else disturbances fall, and one
after the pick is invisible to a tree that has picked. So its share is at least G divided by the span of P
arrivals. Under 2 % with G = 11 s takes a span of 550 s; the run has 45 s, the P can come from about 22 s (the
detector compares from about 11 s) to 40 s (LAST_P_S_L2), a span of 18 s: 11 / 18 = 61 %. Moving all P before
sample 2800 would fail the two trees as written and no tree with another T.

What a disturbance after the pick does (level 2, F8's knock, 20 draws, 100 stations; peak and Pd against the
undisturbed ones at the same pick):

| knock starts s after the P | stations with the peak off by more than 20 % | with Pd off by more than a factor 1.5 from the undisturbed one | with one more pick in the detector | with another first pick |
|---|---|---|---|---|
| 0.5 | 90 of 100 | 94 of 100 | 0 of 100 | 28 of 100 |
| 1.5 | 0 of 100 | 95 of 100 | 0 of 100 | 0 of 100 |
| 2.5 | 0 of 100 | 88 of 100 | 0 of 100 | 0 of 100 |
| 4 | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 100 |
| 8 | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 100 |
| 14 | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 100 |
| 20 | 0 of 100 | 0 of 100 | 0 of 100 | 0 of 100 |

Within the 3 s of the Pd window it spoils the reference's Pd (and at 0.5 s its peak, and 28 of 100 picks); from 4 s
on it changes nothing at all, so it tests nothing.

## Rows on Renode (written 26 December 03:58, before the first batch; simulation of the same seeds)
Pair per level (`reference@s1`, `reference@s1-again`): pass, the same `logs/n7.log`.

| Level | Row | Verdict | Failed checks |
|---|---|---|---|
| 1 | reference@s2, s7, s8 | pass | - |
| 1 | starter@s1 | fail | native-tests (the rest is not run) |
| 1 | mask-no-confirm@s1 | pass | - |
| 2 | reference@s2, s5, s7 | pass | - |
| 2 | starter@s1 | fail | native-tests (the rest is not run) |
| 2 | parser-waits-for-length@s1 (`QN_MATRIX=1`) | fail | native-tests, retransmit, beacon-resync |
| 2 | parser-waits-for-length@s3 (`QN_MATRIX=1`) | fail | native-tests, beacon-resync |
| 2 | mask-confirm-76@s1 | pass | - |
| 2 | pd-corner-0.7, -1.0, pd-leaky-0.7, -1.0 @s1 | pass | - |

Measured rows (images of 39cbb0d5, `qn17` sha256:2cfbd21e..., `qn17-l2` sha256:58f214c5...): every row as
predicted (runs `qn17-pair-l1-035904`, `qn17-pair-l2-035904`, `qn17-first-l1-040908`, `qn17-first-l2-040916`);
each pair has the same `logs/n7.log`.

Measured, the flights of the final draw (306 per level, seeds from 10001): both references and the four accepted
trees 306 of 306; `l2/copies-by-station` and `l2/level1-parser-copies` 0 of 306 (3 before P1, not predicted),
`l2/drift-table` 3, `l1/drift-table` 1, `l1/copies-by-station` 1; over 2 %: `l1/mask-no-confirm` 23 of 50,
`l2/mask-confirm-76` 50 of 50.

## P4: draw time (no draw changed by P2, so nothing to predict)
Seeds 1 to 20, two fly.py processes beside it: level 1 median 1.0 s, mean 1.1 s, worst 3.8 s (seed 19, 1564
candidates); level 2 median 6.2 s, mean 9.7 s, worst 28.6 s (seed 5, 6753 candidates); qn16 had 6.0, 7.5, 27.5 s.

Measured margins (`margins.json`, images of 39cbb0d5, seeds as qn16): level 1 unchanged to the last digit. Level 2,
NOT as P1 predicted ("no margin moves by more than 2 points"): pick against the P 36 -> 26 % and pick before the P
36 -> 26 % (worst 74.4 ms at seed 5, under the draw rule's 75 ms: the dead station of a seed changed, so another
station is judged). The other level 2 margins move by 2 points at most. None under 20 %.

## P3: 1000 draws (no prediction asked; no draw changed)
`l1/reference` 999 (seed 10821, `no-false-pick`: the station that dies later picks noise before it dies, which no
draw rule looks at; level 1's draws are those of qn16), `l2/reference` and the four accepted trees 1000,
`l1/drift-table` 2, `l1/copies-by-station` 2, `l2/drift-table` 5. No tree of these is over 2 %.
