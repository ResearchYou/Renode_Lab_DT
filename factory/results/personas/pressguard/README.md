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
