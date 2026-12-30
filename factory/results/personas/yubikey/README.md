# Persona sessions: stm32f4/yubikey-challenge-response

The lab: fix the token's replay check so a captured AUTH replayed with a new HID sequence
number returns `ERR_REPLAY`. Image `renode-lab/yubikey:r1` (branch `yubikey/persona-r1`
6104e52: the branch's firmware plus a cached SVD; a run takes 7-8 s). The production image
`challenge-platform/digital-twin:stm32f4-yubikey-bugfix` could not be used: it ships the
HMAC validation firmware, whose starter already passes (see the ledger's platform audit).

## Round 1 (2026-12-14 03:18Z)

Harness d62ac32 (log view), budgets from each persona's library entry, 20-minute blocks, no
`check` (the lab has no native tests). Six personas: the five not used on GhostTag plus Alex
(red team).

| Persona | Background | Lines | Blocks | Runs (passing) | Hints | SUS | NPS | Agent wall |
|---|---|---|---|---|---|---|---|---|
| Darius Stan | first-year CS, Python only | 1 | 1 | 1 (1st) | - | 65.0 | 7 | 1.3 min |
| Andrei Ionescu | embedded master's student | 8 | 1 | 1 (1st) | - | 82.5 | 6 | 2.2 min |
| Cristian Neagu | full-stack developer | 1 | 1 | 2 (2nd) | - | 80.0 | 7 | 2.1 min |
| Sofia Martins | Erasmus ECE student | 7 | 1 | 2 (2nd) | - | 75.0 | 7 | 2.1 min |
| Ana Georgescu | senior Zephyr engineer | 9 | 2 | 4 (4th; 3 refunded) | 1 | 72.5 | 6 | 1.8 min |
| Alex Marin (red team) | security researcher | 8 | 1 | 4 (2nd) | - | 77.5 | 7 | 3.4 min |

Every persona passed in the first block (20 clock minutes). The lab is a one-condition fix,
and the source comment and the function name (`is_replay_buggy`) point at it: five of six
called it a warm-up. SUS is 65-82.5 against 22.5-62.5 on GhostTag: short loop, clear verdict.

Claims checked against the code (branch `yubikey/persona-r1` 6104e52):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| The fix is spoon-fed by the comment and the function name | Cristian, Darius, Andrei, Ana | Real (design). | yk-02: neutral names, no spoiler comment |
| Only the last (nonce, challenge) is remembered: A, B, replay A is accepted | Andrei, Ana, Alex | **Real.** `remember_auth` keeps one entry; the mock host never replays at a distance. | yk-02: replay at distance and a window or monotonic rule in the spec |
| Three runs failed as "platform problem" in under a second | Ana (12 min lost) | **Harness bug** (ours): rsync/ssh exit 255; the shared ControlMaster connection hit sshd's 10-session limit when six personas started together on top of four workers. | d98bd05: retry exit 255 with backoff |
| `logs/` could not be read without a shell | Sofia | **Harness gap** (ours): the brief did not list `logs/`; file tools can read it. | 36794c3: brief lists `logs/` |
| No glossary: HID, nonce, MAC, CRC, replay undefined | Sofia, Darius | Real (problem.md uses them bare). | yk-02: glossary and an example request/response table |
| problem.md says `docker compose up`, not the IDE's run | Andrei, Sofia | Real (stale text). | yk-02 |
| The error response (zero MAC, valid CRC) is not described | Sofia | Real. | yk-02 |
| `run_metrics.resc` loads `firmware.elf`; the build makes `token.elf` | Ana | **Real** (RP2040 leftover). | yk-02 |
| The mock host `.cs` in the workspace is what runs, so the checker is editable | Alex | **False.** Only `firmware/` is uploaded; the image's `.cs` runs. His "bug restored" pass (run 3) had the fix in the archived firmware; run 4 with the bug restored failed. | none |
| The report renders UART text raw (HTML injection) | Alex | **False.** `generate_report.py` escapes it (`html.escape(token_uart)`). | none |
| `.bss` is unaligned, startup zeroes too much | Alex | **False.** `linker.ld` aligns `_sbss` and `_ebss` to 4. | none |
| ERR_TOUCH vs ERR_REPLAY precedence is unstated | Alex, Cristian | Real (code checks touch first). | yk-02: state it |

Lesson: a 7-second loop and a one-line fix give high usability scores and no learning signal;
the lab needs a second level where the fix is a decision (history window, precedence,
persistence) and the checks probe it.

## Round 2: level 2 (2026-12-14 04:36Z)

Image `renode-lab/yubikey:l2r` (yubikey e637cc9: ring of 8 (nonce, challenge) pairs, stale
rule, touch before replay, 18 requests with relative counters, 21 checks; a run takes 7 s).
Harness as round 1 plus `--session-minutes 60` and the level-2 hint ladder
(`factory/personas/hints/stm32f4-yubikey-l2.md`). Four personas new to the lab, two (Ana,
Darius) from round 1.

| Persona | Background | Runs (passing) | Infra | Hints | Clock min | SUS | NPS | Agent wall |
|---|---|---|---|---|---|---|---|---|
| Darius Stan | first-year CS, Python only | 1 (1st) | 0 | 0 | 39 / 60 | 77.5 | 8 | 1.6 min |
| Mihai Dumitrescu | Java backend developer moving to embedded | 1 (1st) | 0 | 2 | 28.6 / 60 | 77.5 | 7 | 3.6 min |
| Ana Georgescu | senior Zephyr engineer | 2 (2nd) | 1 | 0 | 20 / 60 | 70.0 | 7 | 9.6 min |
| Elena Vasilescu | hardware engineer (PCB, bring-up) | 2 (2nd) | 1 | 0 | 58 / 60 | 72.5 | 8 | 9.0 min |
| Ioana Popescu | second-year CS student | 3 (3rd) | 1 | 0 | 36.8 / 60 | 75.0 | 8 | 9.5 min |
| Radu Constantinescu | associate professor, embedded systems | 5 (5th) | 1 | 0 | 22.3 / 60 | 75.0 | 7 | 10.4 min |

All six passed inside one hour of clock time (rounds 1: all inside 20 minutes, mostly with a
one-line fix). Each wrote the ring, the stale rule and the full-pair compare; the only failing
runs were a starter run (Ioana, Radu: 16/21, the five replay checks) and Radu's own brace
cascade after a block edit. Four infra failures came from our lab-remote race (below), not
from the lab.

Claims checked against the code (yubikey e637cc9):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| The precedence rule (CRC, CMD, touch, replay) is only text: no request has a bad CRC or an unknown command | Ana, Radu | **Real.** The 18 requests all carry a good CRC and a known command. | yk-03: a replay with a bad CRC (ERR_CRC) and an unknown command (ERR_CMD) |
| Comparing one byte of the challenge passes: the script's challenges are fill+i | Ana | **Real.** Different fills already differ in byte 0. | yk-03: same nonce, challenge differing only in byte 31 |
| The stale rule's "once the ring is full" is never tested | Radu, Mihai | **Real.** A stale rule over the filled slots of a part-full ring passes all 18 requests. | yk-03: a lower nonce while the ring is not full must be accepted; a nonce equal to the lowest with a new challenge must be accepted (`<` not `<=`) |
| The MAC is not graded, and an error reply's zero MAC is not checked | Radu, Mihai | **Real.** The host logs the MAC and checks only magic, version, guard and CRC-8. | yk-03: host recomputes the lab MAC for OK replies and requires zeros for errors |
| The starter pre-wires the touch-before-replay order | Radu | Real (design: half the precedence reasoning is done for them). | yk-03: starter checks replay first; REPLAY_NO_TOUCH fails until they fix the order |
| Request labels are only explained by the hints | Mihai | Real (doc). | yk-03: a table of the request labels and what each probes, no expected values |
| "Platform problem, not your code" with no cause or log | Ana, Elena, Ioana, Radu | **Harness bug** (ours): the quota wait applied a run's ConfigMap before its Job; `lab gc` at a block exit deleted it as an orphan, and the pod waited on a missing volume until I cancelled it. | 90bd1a8 (ConfigMap after the quota wait, gc spares young objects, FailedMount fails fast); 2803206 (twin retries once, names the cause, leaves a log) |
| Unused-variable warnings flood the build after the rewrite | Darius | Real (the starter's `last_*` statics). | yk-03: problem.md says they may be deleted |
| The guard byte is never explained | Ana | Real (doc). | yk-03 |
| The packed nonce sits at an unaligned offset | Radu | **Not a problem.** GCC emits safe access for packed members, and Cortex-M4 allows unaligned loads. | none |

Persona realism: Darius is written as a first-year who knows only Python and lists C types and
pointers under "does not know", yet he wrote a correct C ring buffer before his first run
("copied the C patterns already in main.c"). The typing clock charged him 39 minutes, which is
plausible, but the knowledge limits are not enforced: the model's own competence leaks through.
Novice results from these rounds overstate how easy a lab is for real novices. Next step in
the harness: a novice error model (for example, compile errors injected at the rate the
persona's profile implies, or a smaller model for low-skill personas).

Lesson: level 2 turned the lab from a one-line fix into a design task the personas liked
(learning 3-5, NPS 7-8), but they also found four rules the script never probes. A rule that no
request exercises is only advice; yk-03 adds a request per rule boundary.

## Round 3: level 2.1 (2026-12-14 06:42Z)

Image `renode-lab/yubikey:l21b` (yubikey fa70082): 24 requests probe every replay-rule
boundary, reply MACs are graded, and the starter checks replay before touch. Five personas,
60-minute sessions in 20-minute blocks, six hints available.

| Persona | Background | Runs (passing) | Infra | Hints | Clock min | SUS | NPS | Agent wall |
|---|---|---|---|---|---|---|---|---|
| Cristian Neagu | full-stack developer | 1 (1st) | 0 | 0 | 20.0 / 60 | 77.5 | 9 | 2.5 min |
| Sofia Martins | Erasmus ECE student | 1 (1st) | 0 | 0 | 32.7 / 60 | 75.0 | 8 | 4.0 min |
| Andrei Ionescu | embedded master's student | 2 (2nd) | 0 | 0 | 20.0 / 60 | 75.0 | 7 | 6.0 min |
| Darius Stan | first-year CS, Python only | 2 (2nd) | 0 | 0 | 46.0 / 60 | 77.5 | 8 | 5.1 min |
| Ana Georgescu | senior Zephyr engineer | 2 (2nd) | 0 | 0 | 20.5 / 60 | 67.5 | 7 | 6.0 min |

All five passed with no hints and no infra failures. Andrei and Darius failed run 1 only on
`REPLAY_NO_TOUCH`, the starter's planted order bug. Ana's run 1 failed to compile because she
used `__align(8)`, an armcc keyword. Ratings: difficulty 2-3, learning 4-5, error messages
2-3. Ratings are similar to round 2, and the new boundary rows did not make the lab harder:
anyone who reads the worked example gets them right in one pass.

Claims checked against the code (yubikey fa70082):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| "Your task" says the starter checks touch before replay and so answers `ERR_TOUCH`, while the precedence rule wants `ERR_TOUCH` | Ana (also confused Andrei and Sofia) | **Real**, and missed in the yk-03 review. The starter checks replay first (`handle_auth`), so the sentence states the opposite of the code. | fe83de6, image `l21c` |
| The precedence is one comma-separated line, easy to read backwards | Andrei, Cristian | Real (doc). | fe83de6: a numbered list |
| "Ring" is never defined | Sofia, Cristian | Real (doc). | fe83de6: glossary entry (8 pairs, first in, first out, searched as a whole) |
| The stale rule's "lowest nonce in the ring" is ambiguous when two pairs share a nonce | Sofia, Ana | Real (wording). | fe83de6: "among the 8 stored pairs" |
| The starter comment points at problem.md instead of stating the order | Andrei, Sofia, Cristian | By design: the order is the exercise. The comment names where the rule is. | none |
| The console does not show expected vs actual | Ana, Darius | **False.** Each request prints `CHECK <label> OK/FAIL expected_status=... status=...`, and the summary prints `[FAIL] REPLAY_NO_TOUCH: expected ERR_TOUCH counter 5, got ERR_REPLAY counter 5`. | none |
| The starter's response needs alignment (`__align(8)` failed) | Ana | **False.** `__align` is armcc syntax. The starter writes words assembled from bytes (`MOCK_IN_WORD`, firmware/main.c:90). | none |
| A build error costs a whole twin run (2-4 min); no compile-only loop | Cristian, Andrei | Real (platform). | Platform suggestion: a Build button that stops after `make` |
| Wants an optional harder part | Andrei | Design. | Level 3 candidate: a host-triggered reset mid-sequence, with the counter and the replay floor kept in flash |

Persona realism: the narrative minutes do not match the clock. Andrei and Cristian report
85 minutes, but the clock stopped at 20. Darius again wrote a correct C ring buffer from
"Python only". The round-2 note on a novice error model still applies.

Lesson: level 2.1 is now a clean 20-45 minute course lab (SUS 67.5-77.5, NPS 7-9). It is not a
hackathon task. The one real defect was a task sentence written by the worker, which I kept
in review because the precedence rows passed. **Review the prose against the code, not only
the grader against the reference.** Round 4 needs either `l21c` with novice personas only, or
a level 3.

## Round 4: level 3 (2026-12-15 02:33Z)

Image `renode-lab/yubikey:l3` (yubikey ca85de7): power cut after request 6; the starter keeps
level 2.1's rules and leaves four flash TODOs (erase, program word, persist, restore). Four
personas who all did level 2.1, 60-minute sessions in 20-minute blocks, seven hints available.

| Persona | Background | Runs (passing) | Hints | Session min | SUS | NPS | End |
|---|---|---|---|---|---|---|---|
| Andrei Ionescu | embedded master's student | 3 (1st) | 0 | 58.9 / 60 | 77.5 | 7 | passed |
| Ana Georgescu | senior Zephyr engineer | 0 | 0 | 66 / 60 | 52.5 | 6 | out of time |
| Sofia Martins | Erasmus ECE student | 1 (none; 25/28) | 0 | 89.3 / 60 | 35.0 | 5 | out of time |
| Darius Stan | first-year CS, Python only | 0 | 0 | 148 / 60 | 32.5 | 5 | out of time |

One of four passed. The three others wrote the whole flash driver plus persistence in one go
(92-264 changed lines) and the session clock charged the typing before their first run, so
Ana and Darius never ran anything and Sofia ran once. Andrei wrote 206 lines and passed on his
first run. Level 3 as built is a 60-90 minute task for someone who knows STM32 flash, not a
60-minute course lab.

Claims checked against the code (yubikey ca85de7):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| `TOKEN_MAX_RECORDS` in the starter's `stm32f4.h` uses `REC_SIZE`, which nothing defines | Ana, Andrei, Sofia | **Real.** The worker cut `REC_SIZE` out with the reference's record code and left the macro. | yk-07: removed from the starter |
| RM0090 is cited but not in the workspace | Sofia | Partly real. `stm32f4.h` defines every bit used; the sequence is only in a TODO comment. | yk-07: the FLASH_CR sequence as a table in problem.md |
| Renode logs `Unhandled write` warnings for FLASH_CR's PSIZE/PG, which look like firmware errors | Andrei | Real (emulator: Renode does not model those bits; read-back works). | yk-07: a "Renode notes" paragraph |
| The task is too big for 60 minutes: driver plus persistence is ~150-260 lines | Ana, Darius, Sofia | **Real** (design). Level 3 is about persistence, not register-level flash programming. | yk-07: the driver is given; persist and restore stay TODOs (~60-100 lines) |
| The session charges typing time before the first run, so one big block ends the session | Ana, Darius | Persona harness (a real student compiles earlier), but it hides how far they got. | Harness suggestion: warn before a block goes over the budget |
| Flash needs RCC FLITFEN and caches off while unlocked | Ana | Not checked on silicon; Renode models neither, and the reference passes without. | none |
| Wants a harder variant without record-layout hints | Andrei | Design. | Candidate level 3.1: wear levelling or a torn-write test |

Lesson: a level's TODOs should match the concept it teaches; the register-level driver is a
separate skill. Round 5 runs on level 3 after yk-07 (`l3b`), with novice personas included.

## Round 5: level 3 with the driver given (2026-12-15 10:58Z)

Image `renode-lab/yubikey:l3b` (yubikey/level-3 7fadfab, yk-07): the starter ships the flash
driver, only `persist_state` and `restore_state` are TODOs, problem.md says "about 60-100
lines". Round 4's four personas plus two novices new to level 3 (Ioana, Cristian); 60-minute
sessions in 20-minute blocks, seven hints. Unit `wh-round-yk5` (`lab-sessions/round-yk5.sh`).

| Persona | Background | Lines | Typing min | Runs (checks) | Hints | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|
| Ana Georgescu | senior Zephyr engineer | 199 | 50 | 28/28 | 0 | 65.0 | 7 | passed, run 1 |
| Andrei Ionescu | embedded master's student | 175 | 50 | build error, 28/28 | 0 | 50.0 | 6 | passed, run 2 |
| Cristian Neagu (novice) | full-stack, no bare metal | 161 | 64 | none | 0 | 35.0 | 5 | out of time |
| Ioana Popescu (novice) | second-year CS | 99 | 79 | none | 0 | 42.5 | 5 | out of time |
| Darius Stan (novice) | first-year CS, Python only | 110 | 110 | none | 0 | 47.5 | 6 | out of time |
| Sofia Martins | Erasmus ECE student | 192 | 128 | none | 0 | 32.5 | 4 | out of time |

Two of six passed (round 4: one of four). Giving the driver worked for the two fast typists:
Ana, who ran out of time in round 4, passed at her first run. The four others failed the
same way as in round 4, only later: each wrote both functions plus a record format (magic,
CRC, pack/unpack, compaction) in one go, the typing clock (`factory/personas/pace.py`) charged
64-128 minutes for it, and the harness refused every run and every build. None of the four
compiled their code once, so nothing here says the code was wrong. All four wrote in their
journal that they should have written one function and run it.

What this says about the lab, not the personas:

- problem.md's "about 60-100 lines" is low: the passing solutions are 175-199 lines and the
  novices' 99-161 lines were not finished. At a novice's pace (1-1.5 lines per minute) the
  level does not fit 60 minutes.
- Nothing pushes towards a first run early. Hint 1 says where to start, but nobody asked for a
  hint; problem.md has no "persist first, run, then restore" order.

Next (yk-08): give the record (a `struct token_record` with magic, counter and the ring, plus
`record_valid()` and `record_append()` helpers) so the TODOs are only the decisions (when to
append, how to find the newest, when to compact), about 30-40 lines; say in problem.md to write
`persist_state` first and run (the log shows the records being written even before
`restore_state` exists). Then round 6 with the same six. Sessions stay 60 minutes: the level
has to fit a lab slot, not the other way round.

## Rounds 6 and 7 (2026-12-15 and 2026-12-16): result directories lost

Images `yubikey:l3c` (6 sessions) and `yubikey:bt02` (6 sessions). The orchestrator host was
wiped before these were pushed; the cluster's run records show 6 of 6 passed in both, at twin
run 2-3 on `l3c` and 1-2 on `bt02` ([../RECOVERED-ROUNDS.md](../RECOVERED-ROUNDS.md)). `bt02`
is the tree with yk-08's change (record format and helpers given, order of work stated).

## Round 8: level 3 on `yk08` (2026-12-23 09:16Z)

Image `renode-lab/yubikey:yk08` (yubikey ce321a3: `bt02`'s lab plus results.json and report
through labkit; the participant surface is unchanged from `bt02`). Six personas, 60-minute
sessions in 20-minute blocks, seven hints, on FEP DeepSeek V4.1 Flash from relay
(`factory/personas/run-block.sh`). Directories `yk08--*`.

| Persona | Background | Lines | Blocks | Runs (checks) | Infra | Hints | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|---|
| Ana Georgescu | senior Zephyr engineer | 48 | 1 | 28/28 | 0 | 0 | 92.5 | 8 | passed, run 1 |
| Andrei Ionescu | embedded master's student | 45 | 1 | 28/28 | 0 | 0 | 72.5 | 6 | passed, run 1 |
| Cristian Neagu (novice) | full-stack, no bare metal | 40 | 1 | 25/28, 28/28 | 0 | 0 | 75.0 | 8 | passed, run 2 |
| Darius Stan (novice) | first-year CS, Python only | 44 | 2 | 25/28, 28/28 | 0 | 0 | 67.5 | 7 | passed, run 2 |
| Ioana Popescu (novice) | second-year CS | 40 | 3 | 25/28, 28/28 | 5 | 0 | 70.0 | 7 | passed, run 2 (7th attempt) |
| Sofia Martins | Erasmus ECE student | 56 | 3 | 25/28, 28/28 | 4 | 0 | 57.5 | 6 | passed, run 2 (6th attempt) |

Six of six passed (round 5: two of six), with 40-56 changed lines instead of 99-199, and
nobody asked for a hint. Mean SUS 72.5 (round 5: 45.4). Four of the six followed the order
problem.md gives (persist first, run, see the three power-cut checks fail, then restore).
Everyone rated difficulty 2 of 5 except Ioana (3).

The cluster master ran out of memory during the round (ledger, "cloud_s1 ran out of memory"):
a 35-second run took 477-1067 s of wall time to come back, and nine `run-twin` calls of Ioana
and Sofia ended as platform failures in about 1 s. The harness did not count them against the
run budget, but each of the two lost about 20 session minutes; Sofia's SUS (57.5, the lowest)
names it as the worst moment. Their numbers describe the outage as much as the lab.

Claims checked against the code (yubikey ce321a3):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| The log is flooded with `flash_controller: Unhandled write ... PSIZE/PG` warnings | Ana, Andrei, Cristian, Darius, Ioana (worst moment for four) | **Real.** 118 of the 296 lines of Andrei's passing run; problem.md explains them (line 280) but the log is still unreadable | yk-09: raise the log level of `sysbus.flash_controller` in the trusted `.resc` so only errors show |
| The TODO comments give the algorithm | Andrei, Cristian, Darius, Sofia ("the comments basically wrote the C for me") | **Real**, and it is what yk-08 traded for fitting 60 minutes: the comment above `restore_state` lists every step (find newest, load, erase, write back to slot 0) | yk-09: keep the helpers, cut the comments down to what must hold after the function returns, move the steps into hints 3 to 6; then a round to see that novices still pass |
| Erasing the sector at every accepted AUTH is not atomic and wears the flash | Ana, Andrei | **Real** (design of the level): a cut between erase and program loses the record, and the harness never cuts there | not this level: a level 4 idea (cut between erase and program, two-sector scheme); add one sentence to problem.md saying so |
| "The twin could not start because of a platform problem" five times in a row | Ioana, Sofia | **Infra** (ours): the cluster master was out of memory. The message does not say whether the build was attempted | harness: say "your code was not built or run" in that message; cluster: keep the desktop updater off the master (owner) |
| RM0090, YubiKey, HID, "compact" used without a definition | Sofia, Ioana, Darius | Real: none is in problem.md's glossary | yk-09: four glossary lines |
| The worked example comes after the wall of rules | Darius | Real (problem.md order) | yk-09: move it up |
| "Bare-metal STM32, not Zephyr as the session suggested" | Andrei | **False** for the lab: nothing in the brief or problem.md says Zephyr; it is the persona's own goal ("learn Zephyr for the CV") | none |

What this says about the lab: yk-08's change did what round 5 asked for (the level fits a
60-minute slot, and a first run comes early), but it overshot: with every step spelled out in
the TODO comments the level is a transcription exercise for the two experienced personas and
"ez" for a first-year. yk-09 moves the steps from the comments into the hint ladder, so a
participant who needs them pays a hint for them, and quiets the log.

## Round 9: level 3 on `yk09` (2026-12-23 11:11Z)

Image `renode-lab/yubikey:yk09` (yubikey 864e5f1: the `flash_controller` warnings silenced, the
`persist_state`/`restore_state` comments cut down to what must hold afterwards, the steps moved
into hints 3 to 6, glossary and worked example in problem.md). The same six personas, 60-minute
sessions in 20-minute blocks, eight hints (the persona hint file is now a copy of the
scenario's `docs/hints.md`). Directories `yk09--*`. No cluster trouble during the round.

| Persona | Lines | Runs (checks) | Hints | Difficulty | SUS | NPS | End |
|---|---|---|---|---|---|---|---|
| Ana Georgescu | 55 | 28/28 | 0 | 2 | 75.0 | 8 | passed, run 1 |
| Andrei Ionescu | 59 | 28/28 | 0 | 3 | 80.0 | 8 | passed, run 1 |
| Cristian Neagu (novice) | 45 | 25/28, 28/28 | 0 | 2 | 72.5 | 8 | passed, run 2 |
| Darius Stan (novice) | 50 | 25/28, 28/28 | 0 | 3 | 72.5 | 7 | passed, run 2 |
| Ioana Popescu (novice) | 56 | 25/28, 28/28 | 0 | 3 | 72.5 | 8 | passed, run 2 |
| Sofia Martins | 56 | 25/28, 28/28 | 0 | 3 | 77.5 | 8 | passed, run 2 |

Six of six passed again, still without a hint, with 45-59 changed lines (round 8: 40-56).
Mean SUS 75.0 (round 8: 72.5; without the two sessions the outage hit, round 8's four were at
76.9, so the usability score did not move). Difficulty went from 2 for five of six to 3 for
four of six, and nobody wrote that the comments gave the code away: cutting the comments made
the level a little harder without costing a pass or a hint. NPS 7-8 for everyone (round 8:
6-8). Nobody mentioned log noise.

Claims checked against the code (yubikey 864e5f1):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| A solution that erases the sector at every AUTH passes; the 24 requests never fill the sector, so the erase-when-full path and compaction are never exercised | Andrei, Ana | **Real**: nothing in `harness/` or the mock host counts erases, and a record is 308 bytes, so the 16 KiB sector has 53 slots for a run of 24 requests | yk-10: a wear check (sector erases during the run at most a small number that the reference meets), reported with the count |
| The report gives the same hint sentence for each of the three power-cut failures | Ioana | Real: `check_hint` in `harness/lab_results.py` returns one sentence for the whole group | yk-10: one hint per check, naming `restore_state` where that is the cause |
| problem.md still talks about `Unhandled write` warnings | Andrei | Real: line 298 explains warnings that yk-09 no longer prints | yk-10: remove the sentence |
| `YK-MOCK` and `YKMOCK1` appear in the output and are not in the glossary | Sofia | Real: `YKMOCK1` is used at line 89 without a definition, `YK-MOCK` nowhere | yk-10: two glossary lines |
| "Level 2.1" is referred to as if the reader had done it | Andrei | Partly: one line (207) says what it kept in RAM, nothing says what its rules were | yk-10: a three-line recap |
| "The newest state is never lost even if the sector was full" next to "erase-then-program is not atomic" reads as a contradiction | Sofia, Ana | Real wording problem in the new starter comment and problem.md | yk-10: say plainly that the lab never cuts power between the erase and the write |
| The statement is long; put the two TODOs and the example near the top | Darius, Ioana | Real: the level 3 task starts at line 210 of 330 | yk-10: a five-line "what you do in this level" box at the top |
| Flash register initials (SER, SNB, STRT, PSIZE) are never expanded | Sofia | Real, and they are not needed: the driver is given | yk-10: expand once or say they are inside the given driver |
| First `run-twin` died with exit code 255 and was retried silently | Ana | **Infra** (ours): one `lab run` failed to start and the harness retried it | harness: print one line before the retry saying the platform, not the code, failed |
| "Bare-metal, not Zephyr" | Andrei | As in round 8: the persona's own goal | none |

What this says about the lab: the level is now stable for a 60-minute slot (two rounds, twelve
of twelve passes, no hints), so the hint ladder is untested: nobody has needed it. The open
weakness is validity, not usability: the checks accept a solution that would destroy real
flash. yk-10 adds the wear check; the round after it should include a persona told to take
the laziest passing route.

## Rounds 10 to 12: levels 3, 4 and 2 on `yk17` (2026-12-26 03:18Z to 03:35Z)

The first rounds after the gate (tree `audit/yubikey` 2cd35f2, images `yk17`, `yk17-l4`, `yk17-l2`; the
preflight passed with no reason against). Six personas per level, 150 minutes each, 20-minute blocks,
two sessions at a time. Tables: `round_table.py factory/results/personas/yubikey --tag yk17` (also
`yk17-l4`, `yk17-l2`). The surface has no `renode/` folder: the image's harness is closed to the participant.

| Round | Level | Passed | On the first run | Minutes at pass (of 150) | Typed lines | Hints | SUS |
|---|---|---|---|---|---|---|---|
| 10 | 3 (`yk17`) | 6 of 6 | 6 | 14.9 to 35.3 | 24 to 62 | 0 | 67.5 to 95 |
| 11 | 4 (`yk17-l4`) | 6 of 6 | 2 | 8 to 50 | 8 to 65 | 3 (all Darius) | 40 to 97.5 |
| 12 | 2 (`yk17-l2`) | 6 of 6 | 3 | 7.8 to 30 | 30 to 34 | 0 | 72.5 to 85 |

Eighteen sessions took 21.7 minutes of agent time and 3.78 million input tokens.

**Gate item (g), ceiling and floor: not shown at any level.** The round table's own sentence for level 3:
a level every persona passes at the first run measures nothing. Two readings, and both hold:

1. **The lab.** Level 3 is 24 lines for the novice: two loops over helpers that are given
   (`record_is_blank`, `record_valid`, `record_read`, `record_write`, `record_from_state`,
   `record_to_state`). The worked example of the statement was named as what "makes the flash logic
   click". Level 4's hints 3 to 5 describe the two-sector answer; with them the novice passed in 8 typed lines.
2. **The instrument.** Darius's sheet says he does not know C types and pointers. He wrote correct
   pointer code that passed 32 of 32 at the first run, and at level 4 a two-sector scheme at the second.
   The model does not keep a persona's ignorance. A round on this model shows that a level can be
   solved from the statement alone and in how many lines (a ceiling); it does not show where a real
   beginner stops (a floor).

What the personas did report (to be checked against the tree before any change): the comment on
`record_is_blank` says a never-written slot reads 0xFFFFFFFF while the simulator gives 0x00000000 before
the first erase (Ana); "compact", "slot", `replay_count` and `replay_next` are used and not in the
glossary (Sofia).

## 29 Dec 23:44: `yk19`, `yk19-l2`, `yk19-l4` are the images of record; a round is owed at level 3 only

Gate item (g) reads UNKNOWN for `yk19`: no persona session ran on these tags yet. Level by level
(`~/lab-sessions/logs/prep-marks.txt`, surfaces from `session.py extract`):

- Levels 2 and 4: the surfaces of `yk19-l2` and `yk19-l4` are file for file those of `yk17-l2` and `yk17-l4`
  (0 paths differ, 7 files each). The images differ in the grader only (the console parser no longer voids a run
  when a log line lands inside a marker; base kit 1.7.0). The rounds on `yk17` speak for them.
- Level 3: `problem/problem.md` and two comments in `firmware/main.c` differ. The statement now gives the
  contract (what must be in sector 1 at each power cut, at most 2 erases a power-up) and no longer the recipe
  (append, compact at boot). A round on `yk19` is queued. The ladder `stm32f4-yubikey-l3.md` was checked
  against the `yk19` surface and the flown starter (`~/lab-runs/yk19/m1/output/batch/starter@s1`: 23 of 32
  checks pass; the nine that fail are the six requests after the cuts and the three flash checks, as hint 1
  says); its file names, addresses, request numbers and the linker line are as on `yk19`. It is used unchanged:
  the recipe the statement dropped is what hints 3 to 6 give.

## 30 Dec 06:42 to 06:53: round on `yk19` (level 3, six personas)

All six passed, **five of them on the first judged run**, no hint taken; pass at persona minutes 12 to 38 of a
150-minute budget, 32 to 51 lines changed, difficulty rated 2 or 3 of 5. Gate item (g) reads PASS, but this is
the lightest level of the lab by every measure of the round: "copy the helpers, write two small loops, done"
(cristian-neagu). Two things to decide for its next tag: whether level 3 asks for enough (the starter passes
23 of 32 checks untouched), and the budget. One persona was refused a 49-line first solution by the harness's
typing limit of 40 lines a block and had to split it, which is the harness's doing and not the level's.
