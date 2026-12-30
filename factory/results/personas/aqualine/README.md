# AquaLine persona rounds

Usability tests of the AquaLine water-plant PLC (`stm32f4-multi/aqualine`) with DeepSeek
personas; method in `../../../personas/README.md`. Rounds 1 and 2 (2026-12-15 and 12-16,
seven personas each, all passed) were lost in the wipe; their run counts are in
`../RECOVERED-ROUNDS.md`.

## Round 3: full level on `aql10` (2026-12-23 11:38Z)

Image `renode-lab/aqualine:aql10` (aqualine 4f26b51). Six personas, 150-minute sessions in
30-minute blocks, the scenario's eight hints, native check `firmware/tests/run.sh`, FEP
DeepSeek V4.1 Flash from relay. Directories `aql10--*`. A pass is 22 of 22 checks.

| Persona | Clock minutes | Lines | Blocks | Runs (checks of 22) | Hints | Difficulty | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|---|
| Ana Georgescu | 40 | 161 | 1 | 22 | 0 | 3 | 75.0 | 8 | passed, run 1 |
| Andrei Ionescu | 45 | 156 | 1 | 22 | 0 | 2 | 72.5 | 7 | passed, run 1 |
| Cristian Neagu (novice) | 66 | 164 | 1 | 22 | 0 | 2 | 75.0 | 8 | passed, run 1 |
| Darius Stan (novice) | 148 | 148 | 1 | 21, 22 | 0 | 2 | 67.5 | 8 | passed, run 2 |
| Ioana Popescu (novice) | 129 | 147 | 3 | 18, 18, 21, 22 | 0 | 3 | 77.5 | 8 | passed, run 4 |
| Sofia Martins | 111 | 151 | 3 | 18, 18, 21, 22 | 0 | 3 | 77.5 | 7 | passed, run 4 |

Six of six passed without a hint, mean SUS 74.2, about 150 changed lines each: the four
control functions of `control.c`. Only one persona used the native check, and only once: it
tests CRC and frames, which the starter already has, so it tells a participant nothing about
their own code.

Claims checked against the code (aqualine 4f26b51):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| "The Modbus layer is already done for you; you write four C functions" | Andrei, Cristian, Darius | **Real, and it contradicts the manifest**: the only open TODOs are the four in `firmware/src/control.c` (the three `TODO` marks in `modbus.c` label finished code), the starter fails only the four control checks, yet three of the seven learning goals in `scenario.yaml` are about implementing Modbus framing, poll scheduling and bus fault recovery | aql-11: make the manifest say what this level teaches (control on top of a given bus layer; reading bus evidence). A bus level with `modbus.c` and the scheduler stubbed is a separate level to specify |
| No native test covers the control functions; every try costs a two-minute twin run with no progress output | Cristian, Andrei, Ioana | Real: `firmware/tests` holds `test_modbus.c` only | aql-11: host tests for the four control functions (sample cases from the statement, not the grader's), run by `firmware/tests/run.sh` |
| Fixed-point `_x100` units and where the 190 mL/h base dose enters the PI formula | Darius, Ioana | Real: both lost a run or ten minutes on units | aql-11: one worked PI step with numbers in the statement and the units next to the constants |
| What `control_level` must output when `level_valid` is false is not stated | Sofia | Real: lines 83 and 153 use the flag, no line says what to do without it | aql-11: one sentence (and it must match what the validator accepts) |
| "The analyzer is not valid" for plant state 3: `!cl_valid` or analyzer offline? | Sofia | Real ambiguity in the wording | aql-11: name the field |
| Anti-windup is described only as "stop the integrator from winding up" | Sofia, Ana | Real | aql-11: the condition as one line |
| `poll-coverage` detail `u1 69/17` does not say which number is which; `failsafe-dose` `4/15 samples off 180` | Ana | Real: details of `plc_report.py` | aql-11: label them, print the first failing sample with time and both values |
| A check passes while its detail shows a failing sample (`scada-mirror`) | Cristian | Real by design (a tolerance on the count); the report does not say so | aql-11: put the allowance in the detail |
| PLC, RS-485, coil, holding register, clearwell are not in the glossary | Sofia | Real | aql-11: glossary lines |
| `renode/README.md` talks about RP2040 legacy scripts | reviewer, from the extracted surface | Real: line 35; the scripts are gone | aql-11: remove the sentence |
| "Does not teach Zephyr" | Andrei | The persona's own goal, as in YubiKey | none |

What this says about the lab: usable and well liked (NPS 7-8), but the level the image ships
is a control exercise, not the Modbus exercise its manifest describes. That is the thesis-relevant
finding of this round: the checks cover the bus behaviour (22 checks, 18 of which the starter
already passes), so the score says little about what the participant did.

## Round 4: `aql13c` (2026-12-24 06:28 to 06:44 relay time; branch `aqualine/recovered` 65f28b2)

Six sessions of 150 persona minutes, 30-minute blocks, check command `cd
/workspace/firmware/tests && bash run.sh`, engine first token 0.2 to 2 s. Folders
`aql13c--<persona>--<time>`.

| Persona | End | Twin runs | Lines changed | Minutes | Hints | SUS |
|---|---|---|---|---|---|---|
| Andrei Ionescu | passed | 1 (22 of 22) | 166 | 47 | 0 | 52.5 |
| Ana Georgescu | passed | 1 | 174 | 44 | 0 | 75.0 |
| Cristian Neagu | passed | 1 | 159 | 64 | 0 | 75.0 |
| Darius Stan | passed | 1 | 119 | 119 | 0 | 77.5 |
| Ioana Popescu | passed | 1 | 147 | 146 | 0 | 67.5 |
| Sofia Martins | passed | 1 | 163 | 109 | 0 | 65.0 |

6 of 6 passed with their first twin run and no hint; mean SUS 68.8 (round 3: 74.2).
Everyone worked from the sample host tests and pressed Run once: the sample suite is close
enough to the graded behaviour that the twin confirms and does not teach. Difficulty rated
2 or 3 of 5 by all. Next to UnderDeck round 1 of the same morning (3 of 6, 390 reference
lines against 160 here) this gives the two ends of the scale for the same personas.

| Finding | Who | Reading | Task |
|---|---|---|---|
| The analyzer settles at about 0.61 mg/L while the PI target is 0.80 | Ana | Real, and the same defect the reviewer found in `chlorine-band` (limit taken from the reference's trajectory) | aql14 item 3 |
| Dose-response margin "23 against 20 mL/h is thin" | Ana | To measure: the margin of the reference per phase | aql14 addition |
| The anti-windup rule is one long sentence | Sofia, Ioana, Andrei | Real (third round in which it is named) | aql14 addition: formula or four lines of pseudocode |
| Alarm bit 5 is described in `registers.h` and in the statement in two different ways | Sofia | Real | aql14 addition: one place, says the two sources are ORed |
| Statement too long; wants a one-screen checklist of the four functions first | Cristian, Darius | Real: 6 of 6 passed, so the text can lose weight | aql14 addition |
| The statement does not say that the sample tests are the fast loop and cost no twin run | Sofia | Real | aql14 addition |
| `control_cycle` rate and `dt` from `now_us` not stated | Ana | Real | aql14 addition |
| Which check belongs to which fault window in the report timeline | Andrei | Real | aql14 addition |
| Zephyr project files against STM32CubeIDE/Keil; Python-like pseudocode | Andrei, Darius | The persona's background; the pseudocode request is covered by the anti-windup item | none |

## Round 5: `aql15` (2026-12-24 19:39 to 19:56 relay time; branch `aqualine/recovered` e217f1d)

Image `renode-lab/aqualine:aql15` (mirror judged by allowed age, start phase drawn per run).
150-minute sessions in 30-minute blocks, first round with the block allowance (a block holds
at most twice the persona's pace in changed lines). Directories `aql15--*`.

| Persona | Minutes at pass | Twin runs | Changed lines per block | Hints | Difficulty | SUS |
|---|---|---|---|---|---|---|
| Ana Georgescu | 43.8 | 1 (27/27) | 175 | 0 | 2 | 87.5 |
| Andrei Ionescu | 49.4 | 1 (27/27) | 173 | 0 | 2 | 67.5 |
| Cristian Neagu (novice) | 55.2 | 1 (27/27) | 138 | 0 | 3 | 75.0 |
| Darius Stan (novice) | 54.0 | 1 (27/27) | 54 | 0 | 2 | 70.0 |
| Ioana Popescu | 105.8 | 1 (27/27) | 76, 58 | 0 | 3 | 77.5 |
| Sofia Martins | 46.7 | 1 (27/27) | 70, 0 | 0 | 3 | 77.5 |

Six of six passed on the first twin run, without a hint, as in round 4. Mean SUS 75.8.

### Findings

1. **The level is at its ceiling for these personas.** Two rounds in a row every persona
   passes on the first run; the novices rate the difficulty 2 and 3 of 5. The participant
   writes four control functions (189 changed lines in the reference, 54 in Darius's dense
   version) and the statement gives the laws as pseudocode ("the pseudocode made it easy").
   The Modbus master, which the scenario is named for, is given. The round separates the
   personas only by clock time (44 to 106 minutes). For a course this is a first lab; as a
   measuring instrument it cannot show a statement defect that costs less than one run.
   Follow-up: a level 2 in which the participant writes the master's polling and error
   handling (sized in aql16, report only).
2. **The block allowance was the personas' main obstacle, and partly for a wrong reason.**
   Five of six name it as a stuck point (10 to 30 minutes): the clock counted added plus
   removed lines, so replacing the starter's stubs charged for the stubs. They put the
   starter's comments back to get under the limit. The allowance did what it is for
   (nobody ended without a run; Ioana split her work over two blocks), but deleting must be
   free and moving code must not be typing (ph03).
3. Statement: PI gains are per virtual second, not per plant minute (Ana); "latch" is not in
   the glossary and the anti-windup sentence with the parenthesis is hard to parse (Sofia);
   level 0 doubles as "invalid" (Ana).
4. A twin run takes about three minutes, which Andrei compares unfavourably with flashing a
   board.

## Round on `aql21`, level 1 (2026-12-26 03:40Z to 03:52Z): the first after the gate

Tree `audit/aqualine` 8536983, image `aql21` (promoted to record; the preflight passed with the
warning that the last round was FAIL-EASY). Six personas, 150 minutes, 30-minute blocks, `check` =
`firmware/tests/run.sh`. Table: `round_table.py factory/results/personas/aqualine --tag aql21`.

**6 of 6 passed at the first run**, 25.8 to 79 minutes of 150, 47 to 120 typed lines, no hint, SUS
62.5 to 82.5. Gate item (g): FAIL-EASY, as on `aql15`. Like YubiKey's rounds of the same morning
this shows a ceiling and no floor: the model does not keep a persona's ignorance.

**Level 2 (`aql21-l2`) was not played**: the preflight refuses it. The starter run on disk at
phase 211 differs from the declared baseline in `busy-retry` and `interlock-invalid`, while gate
item (f) says PASS. One of the two is wrong; open, together with `busy-retry` at phase 149.

To be checked against the tree before any change:
- Three of six ran into the typing allowance of a 30-minute block (90 lines) with a first version
  of `control.c` of 108 to 119 lines; Darius "squashed everything into one-liners" to get under
  it. The meter counts lines, so it can be met by writing longer lines: an artefact of the
  instrument, not of the lab.
- Terms named: "twin" is used and not defined in the statement; RTU, PDU, SCADA only in the
  glossary; the wording of the anti-windup rule (two clamp conditions) took a second reading; the
  first line of the `failsafe-dose` detail ("4/15 samples off 180, 0 after 10.0 s").

## 29 Dec 23:44: `aql24`, `aql24-l2` are the images of record; a round is owed at level 1

Gate item (g) reads UNKNOWN for `aql24`: no persona session ran on these tags yet
(`~/lab-sessions/logs/prep-marks.txt`, surfaces from `session.py extract`):

- Level 1 against `aql22` (the last round): 4 paths differ. `problem/problem.md` (123 changed lines),
  `firmware/tests/test_control.c` (the sample tests grew from one case a function to the statement's cases),
  `firmware/src/sched.c` and `main.c` (one clock reading for all items). A round on `aql24` is owed; its hint
  ladder is checked against the new surface first (worker ah01).
- Level 2 against `aql21-l2`: one path differs, `firmware/src/main.c`, where one given line moved up
  (`sched_due()` is read before the frame is taken). Nothing the participant writes or reads in the statement
  changed. The round on `aql21-l2` is taken to speak for `aql24-l2`; this is a judgement, not an equality.

## 30 Dec 06:54 to 07:23: the round on `aql24` (level 1), 150 persona minutes

| Persona | End | Persona minute of the pass | Judged runs | Hints | Typed lines |
|---|---|---:|---:|---:|---:|
| ana-georgescu | passed | 28 | 1 | 0 | 113 |
| andrei-ionescu | passed | 32 | 1 | 0 | 111 |
| cristian-neagu | passed | 37 | 1 | 0 | 93 |
| ioana-popescu | passed | 36 | 1 | 0 | 45 |
| sofia-martins | passed | 53 | 1 | 0 | 73 |
| darius-stan | passed | 81 | 1 | 0 | 81 |

**6 of 6 passed, all on the first judged run (47 of 47), no hint.** Gate item (g) reads PASS on `aql24`,
because three of the six failed the local check (`firmware/tests/run.sh`) before their first judged run:
the richer sample tests of `aql24` catch the mistakes that the judged run caught on `aql22`. The picture
is the same as on `aql15` and `aql22`: a ceiling, and a floor only in the local check.

From the feedback, to be checked against the tree before any change:
- The anti-windup rule took a second reading for four of the six (the comparison before the clamp is not
  the order of a textbook).
- Terms named as not defined: `clt` and `ds` in the check descriptions, "calm timer" (a sample test's
  name), "retry chain", T3.5, PDU, holding register, clearwell.
- Four of the six ran into the instrument's typing allowance and deleted or squeezed code to get under
  it. This is the persona harness, not the lab (backlog item: the allowance and the 40-line block).
- One persona (the practising engineer) asks for a harder task, or for part of the Modbus layer to write.

## 31 Dec 00:46 to 01:01: the round on `aql26-l1`, 150 persona minutes

| Persona | End | Persona minute of the pass | Judged runs | Hints | Typed lines | SUS |
|---|---|---:|---:|---:|---:|---:|
| ana-georgescu | passed | 31 | 1 | 0 | 124 | 82.5 |
| andrei-ionescu | passed | 31 | 1 | 0 | 109 | 82.5 |
| cristian-neagu | passed | 29 | 1 | 0 | 73 | 70 |
| darius-stan | passed | 40 | 1 | 0 | 40 | 70 |
| ioana-popescu | passed | 34 | 1 | 0 | 42 | 70 |
| sofia-martins | passed | 53 | 1 | 0 | 80 | 70 |

**6 of 6 on the first judged run (30 of 30), no hint; one session failed the local check before it.** That one session is all that keeps
gate item (g) from FAIL-EASY; on `aql24` it was three. The slowest pass has fallen from minute 81 to 53. The statement writes every formula and
every edge down, so level 1 checks that a reader can turn a text into C and nothing else. The rounds on `aql15`, `aql22` and `aql24` gave the same picture. It stays as the entry level, with
two consequences: its results are never quoted as a measure of the lab's difficulty, and a course that starts with experienced participants starts at level 2.

From the feedback:
- **"above 4.00 NTU", "below 2.00 NTU"** do not say whether equality counts; Sofia found it out from the sample tests. For the next image: "strictly above", "strictly below".
- Not explained where they are used: anti-windup, PDU, coil, hysteresis, latch, T3.5 (four of six name at least one). PDU and T3.5 were on the list of `aql24` already.
- The typing allowance again, five of six. It belongs to the instrument (it models a person's typing speed); a session reads its size in the first message but sees the count only when it asks.
