# UnderDeck persona rounds

## Round 1, 24 Dec 2026, image `renode-lab/underdeck:qd05` (branch `stm32f4/quad-altitude-hold` bb97c4a)

Six sessions of 180 persona minutes in 30-minute blocks, hints from `docs/hints.md` (23), fresh
seed per run, check command `cd /workspace/firmware/tests && make && ./test_sample`. Engine
quiet (first token 0.2 to 0.5 s). Session folders `qd05--<persona>--<time>` beside this file.

| Persona | End | Runs (checks of 14) | Lines changed | Minutes | Hints | SUS |
|---|---|---|---|---|---|---|
| Andrei Ionescu | passed | 10, 13, 13, 14 | 287 | 127 | 0 | 77.5 |
| Ana Georgescu | passed | 5, 10, 10, 12, 11, 13, 12, 14, 14 | 449 | 184 | 2 | 75.0 |
| Cristian Neagu | passed | 10, 10, 12, 12, 12, 11, 11, 13, 14 | 391 | 202 | 0 | 55.0 |
| Sofia Martins | out of time | 5, 5, 5 | 281 | 187 | 0 | 32.5 |
| Ioana Popescu | out of time | none | 224 | 190 | 0 | 40.0 |
| Darius Stan | out of time | none | 245 | 245 | 1 | 30.0 |

3 of 6 passed; mean SUS 51.7. This is the first round of any scenario in which half the
personas did not finish (the five rounds of 23 Dec had every persona passing without hints).

### Findings

1. **The lab is larger than its time.** The reference adds about 390 lines to the starter in
   three modules; the three who passed changed 287 to 449 lines. The novice personas write 60
   to 90 lines an hour, so the writing alone is longer than the 180 minutes of
   `estimated_minutes.novice`. Darius and Ioana never reached a twin run; Sofia made three
   runs with fusion unfinished. All three asked for a worked example of the two-state
   predict and update, and for a sample test that touches `fusion_predict` and
   `fusion_update_baro`. Task qd07: either two levels (level 1 with fusion given, level 2
   with fusion to write) or a starter that gives the predict step as the worked example, a
   line count per TODO in the statement, and an honest time estimate.
2. **Host-suite failures carry no numbers.** All three who passed, and Sofia, lost 20 to 55
   minutes on "barometer-only altitude RMS below 10 cm" and the anti-windup check: the report
   gives the name and `passed=30 failed=1`. Cristian found one process-noise setting that
   passes by trial and error. Task qd06 item P1 (measured value and limit in the detail) and
   P3c (how wide the passing band is).
3. **Numbers missing from the interface comments** (Sofia, Ana): how long "the rangefinder
   has been valid recently" is, the limits of an "impossible specific-force sample", the
   spike rejection threshold, whether `baro_offset` may be learned before the first valid
   rangefinder sample. Task qd07.
4. **A stale file in the participant's tree**: the notes under `renode/` describe an RP2040
   Pico script (Ana). Task qd07.
5. **Margins that depend on the seed** (Andrei: brownout recovery at 31.031 s against 31.0 s;
   Ana: touchdown impulse flips the fused vertical speed so LANDED is missed on some seeds).
   The seed is drawn per run and the report does not say how to replay it. Task qd06 items
   P2 (seed and replay line) and P3a, P3b (the reference's margins per seed).
6. **Report**: wanted next to the plots: the hover throttle or battery voltage (Andrei), the
   fused altitude beside the plant truth at more than one point a second (Cristian), the
   measured value in every failed check. Task qd07.

### About the harness, not the lab

- A block's typing is charged after it is written: Darius wrote 245 lines in his first block
  and the session was over before `run-twin` was allowed. A student would press Run before
  leaving. Backlog: tell the persona at the start of each block how many lines the
  remaining minutes pay for, and allow one last run when typing has used up the session.
- `check` is limited to six uses a block (Sofia); kept, but the limit is now in the brief.
