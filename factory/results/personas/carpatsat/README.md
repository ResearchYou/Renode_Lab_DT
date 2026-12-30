# CarpatSat persona rounds

## Round 1 (first reading), 26 Dec 2026, image `renode-lab/carpatsat:cs13-l1`

Commit `1396b4bd` (`carpatsat/scenario`), digest `3e48d66fa357`. Six sessions, 180 persona
minutes, two at a time, hints from `factory/personas/hints/carpatsat-cs13.md`, **no quick
check** (the level has no `firmware/tests`; the host suite of 66 cases runs inside the
judged run, before the bench). Ran 16:31 to 17:46. Table:
`round_table.py . --tag cs13-l1`; session folders `cs13-l1--<persona>--<time>` beside this
file.

| Level | Passed in budget | First judged run | Minutes at pass (of 180) | Hints | Typed lines | SUS |
|---|---|---|---|---|---|---|
| 1 | 6 of 6 | 5 (all but Ioana: 2 of 3, 2 of 3, then 11 of 11) | 31, 33, 35, 66, 74, 99 | 0 | 78 to 139 | 67.5 to 85 |

This is a reading, not the gate's round: level 2 of `cs13` has a grader defect (the host
suite refuses an accepted planner, see LEDGER 26 Dec), so the scenario is promoted on a
later image and item (g) is judged on a round on that image.

### What the round says

1. **Level 1 is at the easy edge, and this time without a quick check.** Five sessions
   wrote the whole stack (CCSDS header, telecommand checks, mode machine, housekeeping) and
   passed all 11 checks on the first judged run; nobody asked for a hint; the slowest used
   99 of 180 minutes. The gate's rule (not every session on its first run) holds by one
   session, as for ColdGate level 2.
2. **Why the first run passes.** The level is a protocol written out in tables: byte
   layouts, the order of the telecommand checks, the mode rules with their numbers. The
   starter comments repeat the layouts next to the functions (Darius read those instead of
   the statement). There is nothing to find out by running: a reader who follows the text
   line by line is done. The one session that failed twice (Ioana) failed on a detail that
   only a starter comment states (the output fields are filled for every packet of 12 bytes
   or more, before any check returns), not on the bench.
3. **Decision: level 1 is not made harder.** It is the entry level and its statement is
   meant to be complete; the difficulty of the scenario is level 2 (planner, record, fault).
   What is watched in the gate round: the first-run count again, and the minutes (a budget
   of 120 would have held all six). If the round on the promoted image gives 6 of 6 on the
   first run, the budget is cut before the level is changed.
4. **The bench was never the obstacle.** No session failed a bench check; 8 of 11 checks
   did not run at all in the two failed runs (host suite first). So this round says nothing
   about how readable the bench checks' messages are.

### Findings about the text (for the text pass after `cs14`)

1. **R3, the ageing sentence** ("a silent unit's repeated last value is not aged past its
   report chain", "aged from the first report that differs from it"): second read for Ana
   and Andrei. One line of example (a silent unit, then a change of value) is asked.
2. **Level 2 code in the level 1 starter.** `main.c` already calls planner, record and
   fault; Ana and Andrei stopped to ask whether they are part of the task. One sentence in
   the statement ("already wired, empty until level 2") or leave them out of the build.
3. **Abbreviations before their glossary.** CCSDS, APID, MAC/HMAC are used in the packet
   tables and explained after them (Sofia, Darius, Ioana). Define at first use.
4. **Housekeeping switches byte:** say that it comes from the last EPS report, not from the
   mode table or the own 0x200 request (Ana).
5. **"Data field bytes minus one":** show the byte count in the ACK and HK tables (Sofia).
6. **`tc_check` contract:** the rule that the output fields are filled for every `n >= 12`
   before any check returns is only in a starter comment; it cost Ioana two runs. It belongs
   in the statement's telecommand paragraph.
7. **Statement length:** Darius found the byte layouts only after "a wall of text"; the
   packet tables can move up.

### Findings about the report

1. **Host suite lines show what the function returned, not what was expected**
   (`tc-bad-length-short: tc returned 1, 0, 0, 0, 55849`). Error messages got 2 of 5 from
   three sessions (Darius, Ioana, Sofia) and 3 from two. Expected values next to returned
   ones are asked by Ioana, Darius and Andrei.
2. A starter in which every bench check is "not run" until the whole host suite passes gives
   no partial view (Cristian: "a tiny failing sample"). Not changed: the host suite first is
   the scenario's design; the message fix above is the remedy.

### Findings about the kit and the cluster (not the scenario)

1. **Waits for the twin of 13 and 45 minutes** (Andrei, Ioana, Cristian said so). Cause:
   the cluster was filled to 13 of 16 CPUs by matrix packs when the round started, and a
   persona run asks 4 CPUs. Persona minutes do not count the wait, so the table is not
   changed by it, but the wall time of the round (75 minutes) is. Rule since then: 8 CPUs
   stay free for a round, or persona runs ask 2 CPUs after a measurement that the reference
   run is the same at 2 and 4.
2. **Typing allowance:** Sofia was 4 lines over her 60 and put one file back to its stub
   for the block, Darius squashed lines to stay under 40, Ioana removed blank lines to fit
   and found they do not count. Andrei asks that a burst of typing not cost a whole block.
   Known and by design (the pace model); the brief to the persona can say what counts as a
   typed line.
3. A block that only moves lines counts 0 typed lines (Ioana's third block), so its run is
   put at the minute of the block's start (74.4). By the rule of `pace.py` (typing is pro
   rata, deleting is free); noted so that the two runs at the same minute are not read as a
   repeat of the same code.

## 28 Dec 2026: the rounds on `cs15-l1` and `cs15-l2` (written up 30 Dec)

| Level | Passed | Persona minute of the pass | First judged run passes | Hints |
|---|---|---|---|---|
| 1 | 6 of 6 | 26 to 96 of 180 | 4 of 6 | 0 |
| 2 | 6 of 6 | 23 to 69 of 180 | 0 of 6 | 6 (two personas) |

**That nobody passed level 2 on the first run was the grader's doing.** Five of the six wrote a planner that
predicts the charge at the eclipse with the payload running; the case `planner-on-at-140-with-20-s-to-eclipse` failed
it although it keeps both limits (200 draws of the plant, 0 failures). Three also counted the record generation
from 1 again after both copies were lost, which `record-repair-store` failed. Flown past the host suite on `cs15-l2`
at seeds 1 to 3, the first submissions of ana-georgescu, andrei-ionescu and darius-stan pass every run check;
ioana-popescu's fails `latch-up` as well, and sofia-martins's was not flown to the end.

Corrected in `cs16` (`a86e039c`, `docs/cs16-forward-planners.md` in the scenario). The statement's sentence "a
predictive planner with a reserve from 8 to 24 points passes" was true for one kind of prediction only and is
now a list of three. The numbers of level 2 above say nothing about its difficulty; a round on `cs16-l2` follows.

## 31 Dec 01:01 to 01:16: the round on `cs17-l1`, 180 persona minutes

| Persona | End | Persona minute of the pass | Judged runs | Hints | Typed lines | SUS |
|---|---|---:|---:|---:|---:|---:|
| ana-georgescu | passed | 39 | 2 | 0 | 154 | 82.5 |
| andrei-ionescu | passed | 37 | 2 | 0 | 129 | 77.5 |
| cristian-neagu | passed | 46 | 2 | 0 | 115 | 75 |
| darius-stan | passed | 62 | 1 | 0 | 62 | 77.5 |
| ioana-popescu | passed | 87 | 3 | 0 | 109 | 75 |
| sofia-martins | passed | 85 | 3 | 0 | 128 | 55 |

**6 of 6 in budget, one on the first judged run** (`cs13-l1`: five, `cs15-l1`: four). Gate item (g) passes at level 1. All seven failed runs ended in the host suite, none on the bench.
The replay of the refused firmwares finds no suspect.

What failed first:
- **A command with an unknown opcode spends the counter too** (`tc-bad-opcode`, Ana and Andrei, the only two wrong of 66 cases). The statement says so in one sentence among the counter rules; both had read past it. A real
  mistake about replay protection, and the message shows it (`expected ... 90675, got ... 90674`).
- Cristian, Ioana and Sofia each ran once with `modes.c` still the starter (49 of 66 cases, the same 17 wrong): the typing allowance had made them write it in the next block. Not a finding about the lab.
- Ioana put 0x02 for 0x00 in the first header byte; `expected 002a..., got 022a...` told her where.

For the next text pass:
- **R3, the age of a repeated value**: read two or three times by Ana, Andrei and Sofia, as on `cs13` and `cs15`. Third round with the same finding, so it is the first thing to change: one sentence that says from which instant the
  300 ms count, then the example.
- MRAM is used from the first section on, described in the glossary only and never spelled out; `payload_ok` is in a header's comment and nowhere in the statement (Sofia).
- One packet written out byte by byte (Darius).
- The host suite's line names the first five wrong cases of 42; a count for each group (`ccsds`, `tc`, `modes`, `hk`) would say which file is to blame. Asked for by Andrei, Cristian and Sofia. This is the kit's
  `hostjudge` summary, so it would serve every scenario.

## 31 Dec 01:16 to 01:39: the round on `cs17-l2`, 180 persona minutes

| Persona | End | Persona minute of the pass | Judged runs | Hints | Typed lines | SUS |
|---|---|---:|---:|---:|---:|---:|
| ana-georgescu | passed | 25 | 1 | 0 | 99 | 80 |
| andrei-ionescu | passed | 23 | 1 | 0 | 79 | 67.5 |
| cristian-neagu | passed | 30 | 1 | 0 | 76 | 75 |
| darius-stan | passed | 66 | 2 | 0 | 66 | 35 |
| ioana-popescu | passed | 56 | 2 | 0 | 70 | 57.5 |
| sofia-martins | passed | 59 | 1 | 0 | 89 | 75 |

**6 of 6 in budget, four on the first judged run (16 of 16), no hint.** Gate item (g) passes at both levels, and with it every item of CarpatSat. No firmware was stopped by the host suite, so there was nothing to replay.

- **Level 2 takes less time than level 1** (23 to 66 minutes against 37 to 87): 66 to 99 lines instead of 62 to 154, and level 1's four modules are given. It asks for more thought a line (what a power cut between two copies does,
  which reserve holds), but this model does not stumble over that. As a step up for participants it is one of content, not of effort; the budget of 180 minutes is about three times what the slowest needed.
- Darius' first run failed `adcs-recovery` and `hk-truth`: his timer for the silent sensor was cleared by the change of the switch report it had caused, so the sensor was off for 50 ms. A fault only the bench shows, and the report named it.
- Ioana's first run flew with `fault.c` empty, left out for the typing allowance.

For the next text pass:
- **Which number a store takes after a restart** (Sofia): "counting up from 1 on every store" can be read as a counter in RAM. The host suite judged one reading as wrong on `cs15` and was repaired; the sentence was not. One more: "one above the higher
  of the two valid copies, 1 when there is none".
- Units in names (`_ds` 0.1 s, `_w10` 0.1 W) explained once, at the function table (Andrei, Cristian, Sofia); the three contracts and their limits in one table before the prose (Andrei, Darius).
- Against which capacity the reserve counts, 8.0 or 7.6 Wh (Ana).
