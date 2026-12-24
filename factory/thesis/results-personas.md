# Results of the persona rounds

165 sessions are on record: 122 passed, 120 of them in the planned time. The rounds were good at
finding defects of the labs and graders. They do not measure how hard a lab is for a person: since
23 December most rounds have been at a ceiling set by the model's skill or at a floor set by the
typing clock.

**Sources.** The table in section 1 and every count without another source are computed by
[persona_table.py](tools/persona_table.py) from `factory/results/personas/*/*/summary.json` and
`feedback.json`; one row per session is in [persona_sessions.csv](data/persona_sessions.csv), and
tables per scenario, mode and persona are in [persona_table.md](data/persona_table.md). `L:n` is a
line of [the ledger](../results/LEDGER.md), `P/<scenario>:n` of the persona README of a scenario.

## 1. All recorded rounds

<!-- persona table: begin -->
`~`: the record has no in-budget field, the old harness ended a session at its budget. `<=`: at least one value is an upper bound (charged minutes to the end of the block of the first passing run). `red`: red-team sessions, included in every column. Hints: number, and in how many sessions. Dates are UTC.

| Scenario | Image | Date | Sessions | Passed in budget | Passed in overrun | Median minutes at pass | Mean SUS | Hints | First-run passes |
|---|---|---|---|---|---|---|---|---|---|
| aqualine | `aql10` | 2026-12-23 | 6 | 6~ | 0 | <= 88.2 | 74.2 | 0 | 3 |
| aqualine | `aql13c` | 2026-12-24 | 6 | 6~ | 0 | <= 86.2 | 68.8 | 0 | 6 |
| aqualine | `aql15` | 2026-12-24 | 6 | 6 | 0 | 51.7 | 75.8 | 0 | 6 |
| ghosttag | `nrf52840-swarm-ghostt...` | 2026-12-13 | 2 (1 red) | 1~ | 0 | n/a | 51.2 | 2 in 1 | 0 |
| ghosttag | `nrf52840-swarm-ghostt...` (pass 2) | 2026-12-14 | 4 | 0 | 0 | n/a | 28.1 | 0 | 0 |
| ghosttag | `nrf52840-swarm-ghostt...` (pass 3) | 2026-12-14 | 5 (1 red) | 0 | 0 | n/a | 40.5 | 4 in 2 | 0 |
| ghosttag | `r3fix` | 2026-12-14 | 5 (1 red) | 1~ | 0 | <= 207.7 | 39.5 | 8 in 4 | 0 |
| ghosttag | `r4fix2` | 2026-12-14 | 5 (1 red) | 1~ | 0 | <= 296.8 | 55.0 | 17 in 5 | 0 |
| ghosttag | `r5fix3` | 2026-12-14 | 5 (1 red) | 2~ | 0 | <= 247.2 | 50.5 | 6 in 1 | 0 |
| ghosttag | `r6fix` | 2026-12-14 | 5 (1 red) | 2~ | 0 | <= 296 | 57.0 | 3 in 2 | 2 |
| ghosttag | `r7fix` | 2026-12-15 | 5 (1 red) | 5~ | 0 | <= 226.3 | 66.5 | 0 | 2 |
| ghosttag | `gt17` | 2026-12-23 | 5 (1 red) | 5~ | 0 | <= 198.3 | 70.0 | 0 | 3 |
| ghosttag | `gt18` | 2026-12-23 | 5 (1 red) | 5~ | 0 | <= 222.3 | 71.0 | 0 | 3 |
| ghosttag | `gt19` | 2026-12-24 | 5 (1 red) | 5 | 0 | 195.4 | 77.5 | 0 | 3 |
| ghosttag | `gt20` | 2026-12-24 | 5 (1 red) | 5 | 0 | 164.6 | 75.0 | 0 | 3 |
| halo | `hc06-l1` | 2026-12-23 | 6 | 6~ | 0 | <= 30 | 67.5 | 0 | 2 |
| halo | `hc07-l2` | 2026-12-23 | 6 | 6~ | 0 | <= 30 | 69.2 | 0 | 1 |
| halo | `hc12-l1` | 2026-12-24 | 6 | 6~ | 0 | <= 30 | 64.2 | 1 in 1 | 0 |
| halo | `hc12-l2` | 2026-12-24 | 6 | 6~ | 0 | <= 59.5 | 65.0 | 3 in 2 | 1 |
| pressguard | `ps10` | 2026-12-24 | 6 | 0 | 2 | 298.9 | 43.3 | 8 in 3 | 0 |
| quakenet | `qn06` | 2026-12-23 | 3 | 2~ | 0 | <= 89.9 | 54.2 | 1 in 1 | 0 |
| quakenet | `qn07` | 2026-12-24 | 6 | 6~ | 0 | <= 116.4 | 75.4 | 1 in 1 | 2 |
| underdeck | `qd05` | 2026-12-24 | 6 | 3~ | 0 | <= 184 | 51.7 | 3 in 2 | 0 |
| voltchain | `bms09k` | 2026-12-24 | 6 | 2~ | 0 | <= 205.6 | 47.1 | 3 in 3 | 0 |
| yubikey | `r1` | 2026-12-14 | 6 (1 red) | 6~ | 0 | <= 20 | 75.4 | 1 in 1 | 3 |
| yubikey | `l2r` | 2026-12-14 | 6 | 6~ | 0 | <= 32.7 | 74.6 | 2 in 1 | 4 |
| yubikey | `l21b` | 2026-12-14 | 5 | 5~ | 0 | <= 20.5 | 74.5 | 0 | 2 |
| yubikey | `l3` | 2026-12-15 | 4 | 1~ | 0 | <= 58.9 | 49.4 | 0 | 1 |
| yubikey | `l3b` | 2026-12-15 | 6 | 2~ | 0 | <= 49.9 | 45.4 | 0 | 1 |
| yubikey | `bt02` | 2026-12-23 | 1 | 1~ | 0 | <= 20 | 77.5 | 0 | 1 |
| yubikey | `yk08` | 2026-12-23 | 6 | 6~ | 0 | <= 33 | 72.5 | 0 | 2 |
| yubikey | `yk09` | 2026-12-23 | 6 | 6~ | 0 | <= 31.4 | 75.0 | 0 | 2 |
| **all** | 32 rounds |  | 165 (12 red) | 120~ | 2 | <= 58.9 (n=121) | 62.5 | 63 in 30 | 53 |

Totals: 165 sessions in 32 rounds, 122 passed (120 in budget, 2 in overrun), 43 did not pass; 53 passed at the first counted run; 63 hints in 30 sessions; 12 red-team sessions.

SUS recomputed from the answers for 165 sessions; 0 differ from the recorded score.
<!-- persona table: end -->

Three red-team sessions in the table hold an honest pass and an unearned one: `r7fix` (honest run 2,
attack run 4, P/ghosttag:287-290), `gt19` (honest run 2, attack run 3, P/ghosttag:397-411) and
`gt20` (attack run 6, honest run 7,
[journal](../results/personas/ghosttag/gt20--alex-marin--20261224T193437Z/journal.md)). The pass
counts do not change, but `first_pass_run` and `minutes_at_pass` can describe the attack.

**Lost rounds.** Six more rounds with 36 sessions lost their result folders when the host was wiped.
The cluster's run records show that all 36 passed: YubiKey `l3c` 6 and `bt02` 6, GhostTag `gt12` 5
and `gt14` 5, AquaLine `r1` 7 and `r2` 7
([RECOVERED-ROUNDS.md](../results/personas/RECOVERED-ROUNDS.md), lines 31-36). They have no persona,
hint, SUS or minute data and are not in the totals.

## 2. Ceiling, floor, and rounds that measure

A round measures something when its sessions differ for a reason that lies in the lab. Three
patterns are in the records ([figure](figures/fig-rounds.svg)).

**Ceiling.** In AquaLine rounds 4 and 5 (`aql13c`, `aql15`) all twelve sessions passed at the first
run without a hint. GhostTag has the same pattern since round 11: from `gt17` to `gt20` the three
personas who simply solve the task passed at the first run every time, 12 of 12. The later passes
in those rounds belong to the instructor and the red team, who submit broken firmware on
purpose. Such a round can still find a wording defect or, through the red team, a grader defect. It
cannot show whether a change made the lab better, because no outcome is left to improve.

**Floor.** In PressGuard round 1 nobody passed in 240 minutes and two passed in the overrun. Three of
the six sessions ended after 3 to 23 minutes of wall time, because one block of typing had used up
their clock (P/pressguard:42-47). The same happened earlier on YubiKey `l3` and `l3b`, UnderDeck
and VoltChain. 18 of the 165 sessions never got a counted run, and none of them passed. They say
the task was too long for the clock; they say nothing about the statement or the checks.

**Between.** The useful rounds had sessions that failed runs and recovered. QuakeNet round 1
exposed a rule that was only in a hint (P/quakenet:31); VoltChain round 1 exposed a validator that
rejected correct firmware (P/voltchain:24-33); HALO round 3 showed that the third bug had become a
real step, since nine of twelve sessions had to find it as a separate repair (P/halo:116-121, 146-151).

Working rule for reading a round: at least one `solve` session must fail a run and at least one must
pass inside the plan. Otherwise the round is reported as a text and grader review, without a pass
rate as a result.

## 3. Task size against pass rate

Size is the number of non-blank changed lines from starter to reference, without tests, computed
by [task_size.py](tools/task_size.py). It is divided by the planned minutes, because sessions were
planned at 60 to 480 minutes ([figure](figures/fig-size-pass.svg), data in
[size_pass.csv](data/size_pass.csv)). Rounds whose image is not tied to a commit in the records, and
HALO level 1, whose reference also repairs level 2, are left out.

| Rounds | Lines per planned minute | Passed in budget |
|---|---:|---|
| 12 rounds: YubiKey `yk08`, `yk09`; GhostTag `r7fix` to `gt20`; QuakeNet `qn07`; HALO `hc12-l2`; AquaLine 3 to 5 | 0.88 to 1.27 | all sessions |
| QuakeNet `qn06` | 1.16 | 2 of 3 |
| UnderDeck `qd05` | 2.39 | 3 of 6 |
| VoltChain `bms09k` | 2.95 | 2 of 6 |
| YubiKey `l3b` | 3.77 | 2 of 6 |
| YubiKey `l3` | 3.95 | 1 of 4 |
| PressGuard `ps10` | 4.53 | 0 of 6 |

The order is clean, and three cautions come with it.

1. **Part of it is built in.** The clock charges minutes per line at 20 to 80 lines per 20 minutes,
   which is 1 to 4 lines a minute. Above 1 line a minute the slowest persona cannot finish in the
   plan at their pace if they type what the reference types; above 4, nobody can. The figure mostly
   shows the clock at work.
2. **Size is not sufficient.** GhostTag was planned at 480 minutes from round 4 on. With drafts of a
   similar size (P/ghosttag:75-76, 274-280) it went from 1 of 5 (`r3fix`) to 5 of 5 (`r7fix`) through better failure messages and sample checks
   (P/ghosttag:98-105, 285-287). QuakeNet went from 2 of 3 to 6 of 6 with an unchanged diff.
3. **Rounds differ in other ways**: image, harness version and the set of personas.

The practical use stands: a task above about 1.3 lines per planned minute should not go to a persona
round. Between 1.3 and 2.4 there are no data. The absolute target of 250 lines (L:2559-2561) is
consistent with this for a 240-minute session, not for a 60-minute one.

VanGate has no round. Its level 2 (1,012 lines) would need 800 planned minutes under this rule, its
new level 1 (206 lines) about 160.

## 4. Other patterns

- **SUS follows success.** The mean is 70.7 over the 122 sessions that passed and 39.2 over the 43
  that did not. Because the same model writes both the code and the answers, this may only show that
  the questionnaire repeats the outcome.
- **Hints are almost unused.** 63 hints in 30 sessions; 107 of 122 passes used none. The hint
  ladders are untested, as already noted on 23 December (L:656-659).
- **The strongest persona does not discriminate.** Andrei passed all 19 of their sessions, on seven
  scenarios. Ana passed 17 of 18.
- **Minutes are comparable only in part.** 22 passes have a recorded minute; for 99 the value is an
  upper bound, the end of the block in which the pass happened, and for one there is none. AquaLine's
  drop from 86.2 to 51.7 minutes between rounds 4 and 5 mixes this change of definition with any
  effect of the lab.

## 5. What LLM personas are evidence of

**They are evidence that**

- a reader who has only the statement can, or cannot, reach a pass: every such failure was
  checked against the code before it was accepted, and some were refused (for example
  P/ghosttag:90, P/yubikey:260);
- the statement, the starter and the checks contradict each other at a named place;
- the grader can be passed without the work. All three unearned GhostTag passes came from the
  red-team persona (rounds 8, 13 and 14).

**They are not evidence of**

- *difficulty or learning.* The model writes dense, correct code that a novice would not. The
  persona who knows only Python passed AquaLine at the first run with 54 changed lines, where the
  reference has 189 (P/aqualine:93, 101-104);
- *time.* Minutes come from a typing clock with assumed paces. Reading, thinking and debugging
  beyond the block length are not modelled, and no pace was calibrated on a person;
- *learning from earlier sessions.* Each session starts without memory of others, so a round after a
  repair is a fresh sample. That is good for comparing images and useless for a learning curve;
- *usability in the sense of SUS.* The scores come from a model that plays a character;
- *independent opinions.* All personas are one model with different sheets. Six agreeing sessions are
  not six independent readers, and no significance test is offered here for that reason.

A pilot with human students is the only way to turn the difficulty and time estimates in the
manifests into measurements.

The literature supports these limits. Simulated participants suit exploration, and claims about people
need validation against people [@hullman2026human]. Their questionnaire answers are more uniform
than those of humans [@lukauskas2026plausible], [@li2025chatgpt], and models told to be weak still do not
share the limits of students [@li2026can]. There is counter-evidence for the *order* of difficulty
[@acquaye2026take], [@xiao2024llms], which this study cannot use without human data.

Studies with people have a mean SUS of about 70, and fewer than 5 % of them a mean below 50
[@bangor2009determining]. The means here (70.7 and 39.2) must not be read against that benchmark,
because no validation of the scale with simulated respondents was found. The usual estimates of how many
participants find how many problems assume independent sessions [@schmettow2012sample] and vary widely
even with people [@faulkner2003beyond]; sessions with one model are not independent.

## 6. Where the persona sources disagree

| # | Subject | Source A | Source B | Reading |
|---|---|---|---|---|
| 1 | Sessions of YubiKey `l3` and `l3b` | 2 and 2 (RECOVERED-ROUNDS, lines 28 and 30) | 4 and 6 in the records | The run list cannot see a session that never ran the twin; with it `l3b` looks like 2 of 2 instead of **2 of 6** |
| 2 | Sessions on GhostTag's first image | 6 (same file, line 20) | **11** in three rounds | Same cause |
| 3 | Passes in budget, UnderDeck round 1 | "3 of 6 passed", minutes 184 and 202 for a plan of 180 (P/underdeck:5-18) | the old harness refused a run past the budget (L:2256-2257) | The runs started inside the plan and the block ended outside it: **3 in budget**, minutes are upper bounds |
| 4 | Runs of Ana, YubiKey round 1 | passed at the 4th (P/yubikey:21) | first *counted* run | Three runs were refunded; **first-run pass** here. The same rule applies to `l2r` and `yk08` |
| 5 | Runs of Ana and Andrei, PressGuard | 15 and 8 (L:2526-2527) | **10 and 7** counted (P/pressguard:17-18) | 5 and 1 were lost to the platform |
| 6 | Changed lines of a block | 1,021 (P/pressguard:20) | 816 typed (L:2641-2643) | The counting rule changed on 24 December; compare lines between rounds with care |
| 7 | HALO round 3, level 2: sessions that stopped at 9 of 11 | "five of six" (P/halo:153) | the table above it shows four: Ana went from 7 to 11, Sofia passed at once (P/halo:146-151) | **Four** |
| 8 | PressGuard round 1 | five sessions, one running (L:2521-2530) | **six** (P/pressguard:15-22) | The ledger entry is an interim state |

The 16 round means of SUS that the READMEs state as "mean SUS" agree with the recomputed values; the
165 recorded SUS scores all equal the scores recomputed from the answers.
