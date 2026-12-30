# PressGuard persona rounds

Usability tests of PressGuard (`ps/recovered`) with DeepSeek personas; method in
`../../../personas/README.md`. One directory per session (`summary.json`, `feedback.json`,
`journal.md`, one `rNN.txt` per twin run). Print the table and the progress curves with
`python factory/personas/round_table.py factory/results/personas/pressguard`.

## Round 1: `ps10` (2026-12-24 15:16 to 19:32 local)

Image `renode-lab/pressguard:ps10` (ps 1e0a184). 240-minute sessions in 30-minute blocks,
continued past the plan up to 480 minutes (the overrun rule of 24 Dec), the scenario's hint
ladder, local check `cd /workspace/firmware/tests && make && ./test_sample`, FEP DeepSeek
V4.1 Flash from relay. A pass is 15 of 15 checks. Directories `ps10--*`.

| Persona | End | Minutes at pass | Twin runs (checks of 15) | Changed lines per block | Hints | SUS |
|---|---|---|---|---|---|---|
| Ana Georgescu | passed, after the plan | 293.5 | 2, 10, 13, 13, 13, 13, 13, 14, 14, 15 (5 more lost to the platform) | 247, 807, 68, 0 | 2 | 60.0 |
| Andrei Ionescu | passed, after the plan | 304.3 | 7, 12, 9, 10, 10, 14, 15 (1 lost) | 231, 144, 113, 200, 139, 189, 49 | 1 | 60.0 |
| Cristian Neagu (novice) | out of overrun at 14 of 15 | - | 7, 9, 12, 12, 11, 10, 12, 10, 14, 14, 14, 14, 14, 14, 12, 14 | 210, 79, 93, 74, 198, 234, 56, 45, 13, 4, 0 | 5 | 27.5 |
| Darius Stan (novice) | out of overrun, no run of their own | - | automatic final run 0 | 1021 | 0 | 30.0 |
| Ioana Popescu | out of overrun, one run | - | 3, automatic final run 8 | 1013 | 0 | 37.5 |
| Sofia Martins | out of overrun, one run | - | 3, automatic final run 9 | 233, 77, 105, 446 | 0 | 45.0 |

Nobody passed inside the 240 minutes. Two of six passed inside the overrun. Mean SUS 43.3,
the lowest of any round so far.

### Findings

1. **The task does not fit a lab session.** From starter to reference a participant changes
   1,087 lines in eight files. At the personas' typing paces (20 to 80 changed lines per 20
   minutes) the typing alone takes 4.5 to 18 hours. The two who passed are the two fastest
   and needed about five hours; the first twin run of every persona who worked in steps came
   after minute 240. Decision: two levels (task ps11). Level 1 is the safety logic (two-hand
   control, valve monitor, cross-monitoring: about 220 lines) with the other five modules
   given; level 2 is today's task.
2. **The dwell check and the statement disagree.** All three personas who reached the
   check lost time on it: Ana 70 minutes, Andrei 45, Cristian 120. The check accepts 350 to
   500 ms from the mute zone to the up-stroke; the statement says 0.6 s on the slow-down cam
   and then a 200 ms dwell at bottom dead centre. They passed by leaving MUTED early or by
   keeping the down valve on in DWELL, neither of which the statement describes. ps11 item 1
   decides from the requirement which of check, plant and statement is wrong.
3. **Three sessions measured nothing about the statement.** Darius, Ioana and (in the last
   block) Sofia wrote most of the solution in one block. The typing clock charged 300 to
   800 minutes for it, `run-twin` refused to start, and the session ended after 3 to 23
   minutes of wall time. The harness now limits a block to twice the pace: over it the runs
   refuse, and a block still over it at its end is undone (ph02, merged 24 Dec 19:40). These
   three sessions are kept as records of that defect, not as data about PressGuard.
4. **Runs lost to the platform.** Ana lost 5 of 15 twin runs and 2 of 6 local checks,
   Andrei one run, to "platform problem (code 255)". Cause: the `lab` client's shared ssh
   connection takes 10 sessions and the sandbox could not open another; fixed 24 Dec 19:17
   (ledger). Lost runs were not counted against the run budget, but they cost wall time and
   the personas' trust (three of six name it in their feedback).
5. **Fault O9 collides with a production stroke.** Cristian lost 70 minutes: the two-hand
   event at 29.2 s lands inside an earlier stroke unless the firmware's cycle timing matches
   the reference's; Andrei reports the same shift by about 200 ms. A fault plan whose events
   depend on the participant's cycle time judges timing the requirement does not state.
6. **Native failures are shown by name only.** Cristian spent 90 minutes on one hidden
   assertion ("supervision after timeout re-sync waits for reset") without the expected
   values; the report cuts the list after 10 lines.
7. Wording: the rule for clearing a latched antivalent two-hand fault contradicts a header
   comment ("both open"); NO/NC and "antivalent" are not in the glossary; Sofia asks for the
   connection id's byte order to be shown in the worked example's first line.

### What the personas liked

The worked CRC example with exact bytes (Darius, Sofia), the report's replay of timing
numbers for a failed check (Andrei, Cristian), the state table of the stroke.

### Next

ps11 (two levels, the dwell rule, O9, report detail, per-level mutants), then round 2 on its
level 1 image with the block allowance in force.

## 30 Dec 03:17: round on `ps20` (four levels, six personas), 23 of 24 sessions finished

Hints: `pressguard-ps20-l1..l4.md`. Local check `cd /workspace/firmware/tests && make && ./test_sample`.
Budgets 90, 80, 100 and 90 persona minutes. All 23 finished sessions passed.

| Level | Finished | Passed | In budget | Passed at (minutes) | Hints taken |
|---|---:|---:|---:|---|---:|
| 1 | 6 | 6 | 3 | 30, 34, 36, 91, 97, 101 | 0 |
| 2 | 6 | 6 | 5 | 29, 32, 46, 59, 59, 94 | 0 |
| 3 | 5 | 5 | 5 | 37, 37, 57, 72, 100 | 2 (darius-stan) |
| 4 | 6 | 6 | 6 | 26, 27, 37, 38, 40, 41 | 0 |

- **Level 1 has two groups, not a spread.** Three personas passed in 30 to 36 minutes, three in 91 to 101, each of
  the slow three after three or four failed local checks. The time goes into the local check, not the twin run.
  Whether 90 minutes is right for level 1 is open: the slow group passes just beyond it, on the first judged run.
- **Level 4 is the easiest by time** (all in 26 to 41 minutes) although it comes last. A level that follows three
  others on the same code base is not a harder level for the same person; the numbers say nothing against it.
- **The unfinished session is the only one that had not passed**: sofia-martins on level 3, minute 83 of 100, nine
  judged runs at 15 or 16 of 17 checks, all six hints taken. Still failing: `input-discrepancy` (E3 at 9.558 s) and
  `channel-loss` (X1 at 15.174 s), both with "the ram was not closing, so the stop is not shown". It was stopped
  by the orchestrator at 03:15: its context had grown to 310,000 tokens, a model step took 5 to 9 minutes, and it
  could not end before the engine restart at 04:00. `resume-sofia-l3.sh` continues it after 05:00 (the harness
  charges the cut block for what it typed and ran). Gate item (g) reads PASS without it; if it ends without a pass
  it is the round's one floor case and the two check details are what to read first.
- A session's context grows over its blocks (one model session for all blocks). At 310,000 tokens the wall time of
  a session is the engine's, not the persona's: a harness matter, not a PressGuard one.

### 30 Dec 06:11: the 24th session ended without a pass (the round's floor case)

sofia-martins, level 3, resumed at 05:00 and ended `out_of_runs` at persona minute 140 of a 100-minute budget:
16 judged runs, 15 or 16 of 17 checks on every one, all six hints taken. Level 3 is therefore 5 of 6 passed in
budget, and the round 23 of 24. Gate item (g) reads PASS with a floor case in it.

What the session says about the scenario, in its own words:

- **A two-hand start pressed during LOCKOUT or SAFE.** "I could not tell when the start should be ignored, when
  it should be remembered, and whether a fresh release is required after RESET" (70 persona minutes, the E1 to E3
  and X1 failures). The statement has to say it in one sentence.
- **The detail "the ram was not closing, so channel A's reaction is not shown"** was read as a fault of the plant,
  not as a missed recovery start. The detail should name the stroke state at the injection time (idle, stopped
  or return).
- **The report shows only the tail of a node's log**, so the operator events before X1 were not in it.
- Terms: "type IIIC" is used and not defined; "OSSD" is used before its explanation; the released state of the
  antivalent pair differs between the plant (NC = 0) and the sample test (NC = 1).

These are four statement and report items for PressGuard's next tag; none of them moves a limit.
