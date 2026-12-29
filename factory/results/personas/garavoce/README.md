# GaraVoce: persona rounds

## Rounds 1 and 2: `gv04-l1`, `gv04-l2` (2026-12-26 09:33 to 10:12, `garavoce/scenario` cefd4d2)

The first rounds on the images of record (every other gate item PASS). Six personas per level,
DeepSeek V4.1 Flash, 80 session minutes, two sessions at a time. Tables:
`round_table.py factory/results/personas/garavoce --tag gv04-l1` (`gv04-l2`).

| Level | Image | Passed | In budget | First run | Minutes at pass | Hints | Mean SUS |
|---|---|---|---|---|---|---|---|
| 1 | `gv04-l1` | 6 of 6 | 6 | 2 | 17.8 to 69 | 0 | 73.8 |
| 2 | `gv04-l2` | 6 of 6 | 6 | 3 | 17.8 to 76.8 | 1 | 69.2 |

Gate item (g): PASS at both. A ceiling from DeepSeek personas, not a floor.

**The trap that teaches.** At level 1 three of six sessions (Andrei, Darius, Sofia) kept too few
fractional bits in the notch coefficients (Q24) and failed the two host cases beyond 16 bits by
about 4 steps ("got 43117, exact 43121.09"); a fourth mixed two scales in one accumulator. Each
found the cause from the failure message within 8 to 25 minutes. This is the scenario's lesson
(near-cancellation at 50 Hz) and the failure line carried what was needed; nothing to repair.

**What the personas found:**

| Finding | Who | Status |
|---|---|---|
| Q15, Q30, dBFS and "guard bits" are used without a definition | four sessions over both levels | open: glossary |
| Level 2: "a ramp that runs one sample late is as ...", "what is in tx by then will be played", "bits you keep of outputs fed back": sentences the reader had to work out | Ana, Ioana, Sofia | open: rewrite the three sentences with one number each |
| Level 2: who writes `tx` last when the clock is lost while a half block is being computed (interrupt against thread) was a stuck point in five sessions (6 to 20 minutes where given) | Ana, Cristian, Darius, Ioana, Sofia | not a defect: it is the level's task; all five solved it, one with hint 21 |
| `renode/README.md` at level 1 speaks of level 2's parts | one session | open: small |
| "void" in the report's description is not explained | one session | open: one sentence |

One session tried a quick `check` command that this lab does not have and its statement does not
promise.

## 29 Dec 23:15: `gv06-l1`, `gv06-l2` are the images of record; no new round

Gate item (g) reads UNKNOWN for `gv06`: no persona session ran on these tags. The rounds above ran on
`gv04-l1` and `gv04-l2`. What a participant sees is the same: the surfaces extracted from `gv06-l1` and
`gv06-l2` (`session.py extract`, 18 and 19 files) have the same checksums, file by file, as those of `gv04`
(`~/lab-sessions/logs/prep-marks.txt`; the old directories hold one more file, an empty marker of the
extractor). The images differ in the grader only: the run is cut into 8 slices with a mark between them
(labkit 1.7.0), so that a stopped run says how far it came. Flown on `gv06`: 46 and 31 mutant rows as
EXPECTED, 52 reference runs passing, the reference pair equal in itself; against the unsliced run one log of
level 1 differs in 2 of 3001 lines by a fraction of a microsecond. The rounds on `gv04` are taken to speak
for `gv06`; the next change a participant can see gets a round of its own.
