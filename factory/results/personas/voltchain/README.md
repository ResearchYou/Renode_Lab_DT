# VoltChain persona rounds

## Round 1, 24 Dec 2026, image `renode-lab/bms:bms09k` (branch `bms/recovered` 88d5483)

Six sessions of 240 persona minutes in 30-minute blocks, hints from `docs/hints.md`, check
command `cd /workspace/firmware/tests && make && ./test_bms`. Run one or two at a time between
06:45 and 10:00 while five workers used the cluster. Session folders
`bms09k--<persona>--<time>` beside this file.

| Persona | End | Runs (checks of 15) | Lines changed per block | Minutes charged | Hints | SUS |
|---|---|---|---|---|---|---|
| Andrei Ionescu | passed (run 6) | 13, 10, 10, 10, 10, 15 | 148, 215, 259, 53 | 208 | 1 | 77.5 |
| Ana Georgescu | passed (run 7) | 14, 14, 14, 14, 10, 10, 15 | 574, 21, 40 | 204 | 1 | 67.5 |
| Cristian Neagu | out of time | 10, 14, 14 | 614 | 246 | 1 | 30.0 |
| Ioana Popescu | out of time | 5, 8 | 99, 34, 410 | 432 | 0 | 32.5 |
| Darius Stan | out of time | none | 188, 91 | 279 | 0 | 30.0 |
| Sofia Martins | out of time | none | 588 | 392 | 0 | 45.0 |

2 of 6 passed; mean SUS 47.1. It is the first scenario besides UnderDeck in which Andrei
does not pass early: he needed six runs and a hint.

### Findings about the lab

1. **The replay gate fails correct firmware and does not say why.** Every persona who ran
   the twin met `replay differs from the logged TRUTH` (five checks fail with the same text,
   for example `n4 TRUTH tick 220 ... [256,251] != [255,250]`): an extra `GET_BUS` in the
   control step, or a repeated `SET_BALANCE` with an unchanged mask, moves a command across a
   physics tick and the validator's replay of the pack differs from the logged truth by
   0.1 degC. Andrei lost three runs to it (10, 10, 10), Ana two, Cristian one. Extra bus
   traffic is not forbidden by the statement, so the validator rejects firmware that meets
   every requirement. Task bms10: the replay must follow the logged commands at their
   logged times whatever the firmware sends, or the gate is a defect; and its message must
   name the first differing tick, the time and the command before it.
2. **`balance 0x0 during discharge`** names the cancel frame, not the mask that was active,
   and gives no interval. The statement does not say whether a mask-0 cancel is allowed
   while current flows, nor whether a repeated mask restarts the bleed timer. Three personas
   needed hint 11 here.
3. **Units of the balance duration**: "0.1 pack minutes", "virtual second" and "pack second"
   are used for the same thing (all six list it under confusing terms).
4. **Precharge timeout at 1.0 s**: the pack voltage is first known at the measurement slot
   at which the 400 ms F6 timeout expires; Ana and Ioana lost time to the race, and the
   report does not say that precharge is waiting for the first measurement.
5. **`bms.c` is one large piece of glue.** The host tests cover `proto.c` only, so the three
   novices saw 95 host checks pass and then had the start-up, the precharge state machine,
   the 100 ms slot and the fault handling to write without a checkpoint. Darius and Sofia
   never reached a twin run. Asked for: smaller TODO steps with a twin run between them, the
   first screen of the statement showing how to run and what a report looks like, the
   F1..F9 labels and abbreviations defined where they are used, a worked CRC example.
6. Report: per-node logs are shown only as truncated tails (Andrei); a failing check should
   carry the lines around its event.

### Findings about the harness and the cluster

7. **A single block of typing ended four sessions.** The brief states the pace and each block
   start repeats how many lines fit, but the personas wrote the whole file in one block
   (574 to 614 lines); the block was then charged 246 to 392 minutes and `run-twin` refused to
   start. Cristian stood at 14 of 15 and could not test his last fix; Sofia and Darius never
   saw a report. The same happened to three sessions of UnderDeck round 1. So "out of time"
   in both rounds mixes two things: a lab too large for the persona, and a harness that
   ends the session on the first long block. The pass counts of the slow personas in these
   two rounds are a lower bound. Harness task ph01: let a session run past its budget
   (up to twice), record the minute at which it passed and whether that was inside the
   budget, and always allow a run of what exists; then the result is a time to pass per
   persona and not a cut-off.
8. **Twin runs waited for the cluster.** Ioana's second run took 896 s of wall for 232 s of
   work, Cristian's first 2,149 s for 232 s: the namespace quota was full with the workers'
   matrices. The persona saw a run that "hung for more than 10 minutes". Fixed for the
   future by the quota rule of 24 Dec (workers ask for 2 CPUs and their real memory); persona
   runs should also go first when the quota is short (backlog).

## Round 2, 26 Dec 2026, images `bms16-l1`, `bms16-l2`, `bms16-l3` (record `audit/bms` e9708ac)

Eighteen sessions, six personas per level, budgets of 180, 210 and 240 persona minutes in
20-minute blocks, hints from `factory/personas/hints/voltchain-bms16.md`, two sessions at a
time between 11:25 and 13:24. **Run without a quick check, by the orchestrator's error:** the
statement promises `cd firmware/tests && make && ./test_bms` and the files are in the
participant's tree, but the chain passed no check command. The sessions therefore had one way
to learn anything, the full run; a student has the host tests too. Session folders
`bms16-l<level>--<persona>--<time>`; tables from `round_table.py --tag bms16-l<level>`.

| Level | Passed in budget | On the first run | Minutes at pass | Hints | SUS | Typed lines |
|---|---|---|---|---|---|---|
| 1 | 6 of 6 | 4 | 20 to 63 of 180 | 0 | 65 to 77.5 | 34 to 125 |
| 2 | 6 of 6 | 0 | 35 to 122 of 210 | 0 | 45 to 77.5 | 58 to 153 |
| 3 | 6 of 6 | 2 | 38 to 120 of 240 | 0 | 30 to 87.5 | 100 to 172 |

Gate item (g): PASS at all three levels. Round 1 on `bms09k` (one level, 709 changed lines
from starter to reference) had 2 of 6. What changed between them: three levels of at most 180
typed lines, failure lines that name the frame and the reason, and a validator that no longer
fails correct firmware on replay.

### Findings

1. **No quick check (9 of 18 sessions name it).** The harness, not the lab: see above. The
   next round passes the command. What the finding does show: every level is passable from
   the run report alone.
2. **Level 2: the first run of all six failed on the CRC length** (the payload bytes left
   out of the CRC, or the length off by one); the run report resolved it in one block for
   five. The host tests would have caught it before a run. One sentence with the CRC's
   exact span, beside the worked frame, would too.
3. **Level 3: a 0/0 limits frame for a stale round is lost between the 10 ms and the 100 ms
   tick** (Andrei, Darius: 16 or 17 of 18 on the run before the last). The statement should
   say which tick sends the frame a check looks for.
4. **Terms asked for at two levels or more:** charge latch (arm and release), "0.1 pack
   minute" against the virtual second, the hop counter of PING (the statement says 1, the
   starter sends 0), stale round against missing round. At level 2 only: USART, PB10/PB11,
   "UART quantum".
5. **Precharge (level 2, two sessions):** the 400 ms timeout against the first measurement
   at 1.0 s: whether the timeout runs while the pack voltage is unknown.
6. **The typing allowance** (the harness's, level 3): three personas had a block refused for
   typing more than the block allows (Darius 43 lines against 40). It is the harness's model
   of typing speed; the SUS of 30 and 37.5 at level 3 come with complaints about it and not
   about the lab.
7. **Level 1 is near the easy edge:** four of six pass on the first run, in 20 to 36 minutes
   of 180, without the host tests. With them a round may read FAIL-EASY.
