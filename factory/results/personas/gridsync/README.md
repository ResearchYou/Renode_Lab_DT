# GridSync: persona rounds

## Rounds 1 and 2: `gs05-l1`, `gs05-l2` (2026-12-26 07:26 to 08:31, `gridsync/scenario` 194de04)

The first rounds of GridSync (every other gate item PASS, promoted the same morning). Six personas
per level, DeepSeek V4.1 Flash, 100 session minutes, two sessions at a time. Tables:
`round_table.py factory/results/personas/gridsync --tag gs05-l1` (`gs05-l2`).

| Level | Image | Passed | In budget | First run | Minutes at pass | Typed lines | Hints | Mean SUS |
|---|---|---|---|---|---|---|---|---|
| 1 | `gs05-l1` | 6 of 6 | 5 | 2 | 35.6 to 114 | 89 to 206 | 0 | 72.5 |
| 2 | `gs05-l2` | 6 of 6 | 6 | 1 | 23.8 to 69 | 60 to 95 | 3 | 66 |

Gate item (g): PASS at both levels. A ceiling, not a floor (LEDGER, 26 Dec 05:35). Level 2 is the
first round of this model where most sessions needed a second run and two took hints: the servo
swings when the filter waits for 8 samples, and four of six ran into it (hints 12 and 13 name it).

**What the personas found**

| Finding | Who | Status |
|---|---|---|
| Host tests `offset-ahead`, `offset-behind` die with signal 11 when `exchange_offset` calls `gc_cable_asymmetry_ns()`: the function reads a register at 0x50000000, unmapped on the PC; the level 1 statement says the cable is symmetric | Andrei (level 1); the term confused three more | **defect**: a given function that kills the host suite without a message |
| Host-test failures do not show the expected value (`x_rx returned 0, 0, 0, 0`; `filter-00` to `-04`) | Darius (1), Ioana (2) | open |
| Level 2 statement points to section 5 for the comparison order and section 11 for the asymmetry; they are in sections 3 and 2. `bmca.c`'s starter comment cites the statement wrongly. | Sofia, Ana (2) | open |
| The statement sends the reader to `docs/hints.md` (line 126), which is not in the workspace | Ana (2) | open |
| `correctionField` in 1/65536 ns, HOLDOVER against UNSYNC, BMCA never expanded, ppb against ppm | most sessions | open: glossary |
| Which Follow_Up and Delay_Resp still belong to the running exchange (section 4) | Ana, Ioana (1) | read twice, then solved: the section is exact but dense |

## Rounds 3 and 4: `gs06-l1`, `gs06-l2` (2026-12-26 13:26 to 14:35, record `gridsync/scenario` 96cf79c0)

After the repairs of gs06 (host-suite crash, failure lines with expected and got, section
references, glossary). Six personas per level, 100 session minutes in 20-minute blocks, hints
from `factory/personas/hints/gridsync-gs06.md`. **Run without the quick check, by the
orchestrator's error:** the statement names `tests/run.sh` (line 156) and hint 1 recommends it;
the chain passed no check command (one session says so in its feedback). Every session had
the full run as its only feedback; a student has the sample tests too.

| Level | Image | Passed | In budget | First run | Minutes at pass | Typed lines | Hints | SUS |
|---|---|---|---|---|---|---|---|---|
| 1 | `gs06-l1` | 6 of 6 | 6 | 1 | 43 to 95 | 81 to 172 | 0 | 65 to 77.5 |
| 2 | `gs06-l2` | 6 of 6 | 6 | 0 | 29.7 to 56.7 | 40 to 121 | 5 (Darius 4, Sofia 1) | 47.5 to 75 |

Gate item (g): PASS at both levels; with it GridSync has all thirteen items PASS on its record.
Against gs05: level 1 now six of six in budget (five), nobody met the host-suite crash, and no
session names a wrong section reference. The condition was harder than gs05's or equal, so the
comparison does not flatter gs06.

**What the personas found**

| Finding | Who | For the next text pass |
|---|---|---|
| Level 1: five of six fail their first run at 2 of 3 on `parse-sync`: the host suite expects `time_ns` filled from the body of Sync and Announce, the statement calls that time "a time that means nothing" | Andrei, Darius (named), Cristian, Ioana, Sofia (2/3 first) | say that the parser fills the field for every message kind and that the exchange ignores it for Sync |
| Level 2: the level 1 servo gains swing by tens of microseconds once the median filter delays the offset; four of six needed a second or third run for it, as in gs05 | Ana, Andrei, Cristian, Ioana (Darius with a window of 9) | the statement gives neither the window nor a word on gains with a delayed input: one sentence on the delay a window of n adds; hints 12 and 13 already name it |
| `correctionField` in 1/65536 ns still asked for by eight of twelve, after the glossary entry with a worked number | most | move the worked number to the message layout, where it is used |
| `ms` and `sm` read as milliseconds | Ana, Cristian, Andrei, Darius | rename in the text or expand at first use in every section |
| "that Sync is not used up yet", "its source is, in all 10 bytes, your master" | Sofia, Ana | plain restatement beside each |
| "LOCKED: error below 1 us": true clock error or offset from the master | Sofia | say which |
| The typing allowance of a block refused finished work | Cristian, Ioana | the harness's model, not the lab |

## 31 Dec 00:46 to 01:05: the round on `gs08-l2`, 100 persona minutes

| Persona | End | Persona minute of the pass | Judged runs | Hints | Typed lines | SUS |
|---|---|---:|---:|---:|---:|---:|
| ana-georgescu | passed | 26 | 1 | 0 | 104 | 77.5 |
| andrei-ionescu | passed | 26 | 1 | 0 | 92 | 75 |
| cristian-neagu | passed | 44 | 1 | 0 | 110 | 72.5 |
| darius-stan | passed | 76 | 2 | 0 | 76 | 57.5 |
| ioana-popescu | passed | 65 | 1 | 0 | 81 | 70 |
| sofia-martins | passed | 63 | 1 | 0 | 95 | 62.5 |

**6 of 6 in budget, five on the first judged run (15 of 15), no hint; two failed the local check before it.** Gate item (g) passes at both levels (level 1 through the carried round). Level 2 has become easier
than on `gs06`, where no session passed at once and two took hints: there the servo swung behind the filter; the statement says now how late a median of n samples answers, and nobody met it. Ana saw 4.10 s of the 5 s
allowed for the recovery and raised the gain on her own for a second run.

Darius' first firmware was stopped by the host suite (`hold-rate`, `lost-after-lock`); flown past it, it fails five checks. No suspect.

What the personas found:

| Finding | Who | Status |
|---|---|---|
| **The statement says `servo_hold` and `quality_lost` are called "about ten times a second while there is none"; the given `pmu.c` calls them once, when the last master is lost** (`choose_master`, the branch `!found && have_master`) | Ana | **confirmed, wrong since the first image** (`ca47b11d` against `91ccbc9e`). No verdict depends on it: a function that returns the learned rate and HOLDOVER is right either way. But a design that lets the rate decay call by call would be written in good faith and never run. The text is to say "called once, when the last master is gone" on the next image |
| `ms` and `sm` read as milliseconds | Ana, Andrei, Cristian | open since `gs06`, third round: rename them |
| How many masters the table must hold, how long to wait for one | Sofia, Ioana | the wait is in the statement (2.3 s); the number of masters is not |
| `correctionField` in 1/65536 ns, HOLDOVER against UNSYNC, portIdentity | Darius, Ioana, Sofia | open: worked number where it is used |
