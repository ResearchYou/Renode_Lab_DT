# PinVault: persona rounds

## 30 Dec 01:17: `pv10-l1`, `pv10-l2` are the first images of record; no round yet

Gate item (g) reads UNKNOWN: no persona session has run on PinVault. Every other item passes on `pv10`
(`../../GATE.md`): 40 and 33 mutant rows as EXPECTED with no void row in 191, the reference pair leaves the
same `front.log`, margins measured on the two images. The images are of record so that the first round can
start (the preflight refuses a candidate tag); the round follows once the surfaces are extracted and a hint
ladder is written against them. Until then nothing is known about how hard the scenario is for a student.

## 30 Dec 01:39: hint ladders written and checked; the round is queued

`../../../personas/hints/pinvault-pv10-l1.md` (8 hints) and `-l2.md` (15 hints) are tied to the pv10 surface.
Every claim was checked by the worker against the statement, the given sources and flown rows (45 and 77
rows, all true), and hint 1 of each level again by the orchestrator against the starter rows of the flight.
The round (chain i: level 1 with 150 persona minutes, level 2 with 180, local check `firmware/tests/run.sh`)
starts after the AquaLine round and before the token's cut-off of 30 Dec 13:00.

## 30 Dec 07:24 to 07:44: the first round on `pv10-l1`, 150 persona minutes

| Persona | End | Persona minute of the pass | Judged runs | Hints | Typed lines |
|---|---|---:|---:|---:|---:|
| ana-georgescu | passed | 14 | 1 | 0 | 57 |
| andrei-ionescu | passed | 15 | 1 | 0 | 52 |
| cristian-neagu | passed | 22 | 1 | 0 | 56 |
| sofia-martins | passed | 50 | 1 | 0 | 58 |
| darius-stan | passed | 51 | 2 | 1 | 51 |
| ioana-popescu | passed | 54 | 1 | 0 | 54 |

**6 of 6 passed (17 of 17), five on the first judged run**, in 14 to 54 of 150 persona minutes. Gate
item (g) reads PASS on `pv10-l1`. The one session with a failed run (bolt and battery-pull red, then
hint 4 for reading the digits out of `HUB_PIN(slot)`) is the only floor. The budget of 150 is close to
three times the slowest pass; a smaller one is to be proposed with level 2's numbers.

From the feedback, to be checked against the tree before any change:
- "Ready 500 ms after the power comes on": two personas could not tell whether the firmware must wait
  or the grader waits.
- The `wrong` field of a journal record (three personas): a value the firmware chooses, or a count the
  journal keeps? And the order of the journal write and `HUB_RESULT` for a cut at the instant of the
  answer (three personas reread it; all got it right).
- Terms named as not defined: nibble (three personas), "bits can only be cleared" for `HUB_NV_PROG`
  (three), the packing of `HUB_PIN(slot)`, `HUB_PIN_EMPTY`.
- The shifts and the journal order in `lock.c` cannot be tried with the local check (one persona).

## 30 Dec 07:44 to 10:22: the round on `pv10-l2` is void as a result

| Persona | End | Persona minute | Judged runs | Hints | Runs lost to the grader |
|---|---|---:|---:|---:|---:|
| cristian-neagu | passed | 54 | 4 | 0 | 0 |
| andrei-ionescu | passed | 92 | 3 | 0 | 2 |
| darius-stan | passed after the budget of 180 | 229 | 9 | 6 | 3 |
| ana-georgescu | out of runs | | 10 | 2 | 10 |
| ioana-popescu | stopped by hand | | 5 | | 5 |
| sofia-martins | engine outage | | 2 | 0 | 1 |

**The grader was wrong, not the firmware.** Every submission of the round was judged again with the corrected
suite of `58aae2f4`: of 24 red host suites 21 were on a correct journal, all ten of ana-georgescu's among them. Two cases were at fault:

- `cut-9-after-N` and `cut-10-after-N` took for granted that an append needs at most eight store operations. A
  journal that copies all sixteen PINs at a page change needs 65 and is right.
- PINs were drawn with the nibbles A to F, which the keypad cannot send; a journal that stores the PIN as a decimal
  number is right too.

Five of six personas met one of the two, and the runs they spent on it say nothing about the task's difficulty. The
images `pv11-l1` and `pv11-l2` (`58aae2f4`) have the corrected suite and a third accepted journal; the round is
flown again on `pv11-l2`.

Two sessions (ioana-popescu, sofia-martins) also lost blocks to an outage of the engine between 09:52 and 09:57.
The harness now waits an outage out and does not charge it (`0c58a9bb`). They were not completed, because the image
was already known to be wrong.

From the feedback, kept for the statement: the lid times are not visible in the log (the tamper message of
`pv11-l2` now names them); "turnover" and "torn record" are not explained; a worked example of a turnover is asked
for.
