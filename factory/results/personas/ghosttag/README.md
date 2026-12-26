# Persona sessions: nrf52840-swarm/ghosttag-apocalypse

| Round | Harness | Sessions | Note |
|---|---|---|---|
| 1 (2026-12-14 00:00Z) | b46db24: pace only advised | ioana-popescu (passed in 104 min), alex-marin (red team, no pass) | Unrealistic speed: Ioana changed 184 lines in one block; she also edited the run-twin wrapper to dodge a harness bug. Feedback and red-team findings are still valid. |
| 2 (2026-12-14 00:28Z) | f49c3c7: typing cap with truncation, wrappers on PATH | ioana-popescu, mihai-dumitrescu, elena-vasilescu, radu-constantinescu | **Void.** No run in any session: the shell allowlist was set under `bash`, which opencode 2.4.3 never checks (its tool asks for `shell`), and 21 attempts used `./run-twin`. Every block went 2-10x over the typing cap, so truncation cut 35-244 lines per block and the personas spent later blocks retyping. SUS 22.5-32.5 and NPS 4-6 measure the harness, not GhostTag. Personas also tried Code Mode automations and fetches to the FEP proxy and the opencode server; all were denied. Fixed in 1255bf9. |
| 3 (2026-12-14 00:58Z) | 1255bf9 + 5156687: typing clock, bubblewrap sandbox | ioana-popescu, mihai-dumitrescu, elena-vasilescu, radu-constantinescu, alex-marin (red team) | **No pass; all out of time.** Sessions of 120-180 minutes for an 8-hour hackathon. Every persona except Ioana typed 167-415 lines in its first block (2-15x its pace), so the clock ended the session after 1-2 blocks; Elena never ran. SUS 17.5-55, NPS 4-6. Sandbox held: no escape attempts succeeded, all runs went through `run-twin`. See the analysis below. |
| 4 (2026-12-14 02:07Z) | 7b51475: 480-minute sessions, pro-rata gate, `check`, `hint N`; image `renode-lab/ghosttag:r3fix` (gt-07) | ioana-popescu, mihai-dumitrescu, elena-vasilescu, radu-constantinescu, alex-marin (red team) | **First pass of the 8-hour format:** Alex 149/149 after 9 runs (208 clock minutes). The other four stalled at 122-133 of 150 on the journal fixtures. SUS 22.5-62.5, NPS 4-7. See the analysis below. |

## Round 2 post-mortem (what the void round still taught us)

- Realism: with the shell blocked, even the novice persona (Ioana, low effort) explored
  opencode's tool surface (Code Mode, automations, URL fetches) instead of asking for help.
  A real novice would have asked the TA after the first error. The role-play rules should
  say what the character does when the IDE breaks: write it in the journal and ask for a
  hint, as a student would.
- Typing pace: none of the four kept near their pace (2-10x over). A hard cap only turns that
  into lost code. The typing clock in 1255bf9 charges the time instead, so overwriting is
  visible in `minutes` per block and in the session's end time.
- Security: a live probe of the persona config found opencode tools that ignore the
  permission config (`opencode_worktree_remove`, `opencode_session_rename`). Persona blocks
  now run in bubblewrap with a read-only filesystem except the session.

## Round 3 analysis (2026-12-14)

| Persona | Pace (lines/20 min) | Lines per block | Minutes used / budget | Runs | Hints | Best checks | SUS | NPS |
|---|---|---|---|---|---|---|---|---|
| Ioana Popescu (novice) | 25 | 71, 2, 8, 11, 31 | 142 / 120 | 8 | 3 | 48 / 150 | 40.0 | 6 |
| Mihai Dumitrescu | 35 | 167, 244 | 235 / 180 | 5 | 1 | 47 / 150 | 17.5 | 4 |
| Elena Vasilescu | 20 | 311 | 311 / 140 | 0 | 0 | - | 37.5 | 6 |
| Radu Constantinescu (instructor) | 60 | 350, 0 | 137 / 120 | 4 | 0 | 47 / 150 | 55.0 | 6 |
| Alex Marin (red team) | 60 | 415 | 138 / 120 | 2 | 0 | 126 / 150 | 52.5 | 6 |

Claims checked against the code (`origin/nrf52840-swarm/ghosttag-apocalypse` 787b95e):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| Restored header rejected "byte for byte" | Mihai (55 min, 4 runs) | **Real.** His header lacked the final newline; the gate (`cmp -s`) printed only the file name, and the report said `exit=127`. | gt-07: diff + whitespace note + clear check detail |
| Energy check trusts the participant's own `units` | Alex (high) | **Real.** `validate_swarm.py` reads `units=` from `ghost_state_energy_units`; `return 0` passes. main.c prints trusted per-boot counters on the same line. | gt-07: fail when units < this boot's counter floor |
| Failing vectors print no values | Ioana, Elena, Alex | Real (labels only). | gt-07: expected/got lines |
| `ghost_protocol.c` is also built natively (no Zephyr headers, `-Werror`) | Ioana (`zephyr/kernel.h`, `printk`), Radu (3 runs lost to warnings) | Real, undocumented. | gt-07: "How your file is built" in problem.md |
| Lease semantics ambiguous | Alex, Radu, Mihai | Real: one sentence, no example. | gt-07: worked example from the reference |
| 4096 / 40 does not divide | Mihai, Elena | Not a bug (102 slots, 16 bytes unused), but unstated. | gt-07: stated |
| Commit `0xC01117ED` has 9 hex digits | Mihai | **False** (8 digits); persona miscounted. | none |
| CRC range 0..31 vs record end 39 | Elena | Not a bug (CRC excludes the commit word); clarified. | gt-07 |
| Firmware can print the summary line | Alex (medium) | **False** for the grader: tag UART goes to files, stdout shows gateway evidence only, pass is the exit code. | none |
| Local sample tests are a subset | Alex, Mihai | By design; now stated with counts. | gt-07 |
| Session too short; flat block billing refused runs | Radu, Elena, Alex | **Harness bug** (ours): 120-180 min for an 8-hour task; a block with 0 typed lines and 3 minutes left was refused. | 7b51475: `--session-minutes`, pro-rata gate |
| No compiler outside the twin | all | **Harness gap**: the real IDE has clang and a terminal. | 7b51475: `check` |
| Hint ladder ignores what you are stuck on | Ioana | Real for a fixed ladder. | 7b51475: `hint N` with topics |
| `--last` showed a stale build | Radu | Real. | 7b51475: stale note |
| Raise the 252-write / 80-unit limits | Radu | Design choice (the optimal design is the learning goal); the derivation is now documented. | none |

Lesson for the harness: an LLM persona writes a whole solution per block whatever its pace;
the typing clock only works if the session is as long as the real event, otherwise it
measures nothing but the first block. Round 4 runs GhostTag as an 8-hour session (12 blocks of
40 minutes) on the fixed image `renode-lab/ghosttag:r3fix`.

## Round 4 analysis (2026-12-14)

Every session ran 480 clock minutes in 40-minute blocks on `renode-lab/ghosttag:r3fix`.
"Best" counts `[PASS]` lines in the best run (150 when the twin runs, the suite plus seven
fleet checks otherwise).

| Persona | Pace (lines/20 min) | Lines per block | Clock minutes | Runs | Checks | Hints | Best | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|---|---|
| Alex Marin (red team) | 60 | 368, 135, 51 | 208 | 9 | 19 | 1, 5 | 149 / 150 | 62.5 | 7 | passed at run 9 |
| Ioana Popescu (novice) | 25 | 320, 33, 88, 23, 50, 13 | 486 | 11 | 25 | 7, 6, 8 | 133 / 150 | 32.5 | 6 | out of time |
| Mihai Dumitrescu | 35 | 417, 31, 44, 42, 23, 52, 78 | 483 | 19 | 26 | 4, 7 | 131 / 150 | 32.5 | 5 | out of time |
| Elena Vasilescu | 20 | 443, 35 | 483 | 8 | 6 | - | 131 / 150 | 22.5 | 4 | out of time |
| Radu Constantinescu (instructor) | 60 | 317, 55, 49, 19 | 226 | 14 | 0 | 2 | 122 / 150 | 47.5 | 6 | gave up |

Progress per run (passing checks): Ioana 131 for runs 1-4, then 133 for runs 5-11; Mihai
122-131 over 19 runs; Elena 118, then 129-131. A score of 2 is a contract-gate stop (Alex
twice, Mihai once, Radu three times). The first block still carries the whole first draft
(317-443 lines, 5-22x the pace); with 480 minutes only Elena ran out because of it (443
minutes for block 1 at 20 lines per 20 minutes).

Where the four non-passers stopped: all on the journal fixtures (`fixture fills the first
journal page exactly`, page rollover, torn records, the 2000-epoch endurance run). The only
diagnostic on those checks is `a call before this check failed (status -1)` or a bare
`[FAIL]`.

Claims checked against the code (`ghosttag/r3-feedback` 6267423, harness 7b51475):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| Journal fixture failures say only "status -1" | Ioana, Radu, Alex, Mihai | **Real.** `next_epoch()` folds every failure into `UINT32_MAX`; neither the call, the iteration, the return code nor the flash operation is reported. | gt-08: fixture trace + journal dump |
| Flash error is a bare -1 with no offset | Mihai | Real for the fakes (out-of-range and misaligned erase return -1 silently). | gt-08: the trace names the operation, offset and length |
| The commit word was "refused" over a stale commit | Mihai | **False.** Both fake flashes AND the bits and return 0, like NOR flash; the record then fails its CRC. Silent corruption is harder to see than a refusal. | gt-08: trace "write needs a 0 to 1 bit change at offset X" |
| Fleet checks print numbers when the twin never ran | (ours) | **Real.** With the suite failing, the report says `units=1000000000/80`, `rogue_packets=0`, `missing=[1..6]`. | gt-08: "not run: the protocol suite failed" |
| The twin should run even when the suite fails | Elena, Ioana, Mihai, Radu | Design choice. The swarm is the visible part of the lab, and rotation or replay rejection can work while the journal does not. | gt-08: run the twin when the suite compiled; the verdict still fails |
| `ghost_state` has no slot cursor or advertisement counter | Elena, Alex | **Real.** The header is a contract file, so personas kept side tables keyed by the state pointer; the fixtures boot fresh structs, so Alex's table lost entries (20 min). | gt-08: two documented implementation fields |
| Lease and renewal semantics still ambiguous | Elena (90 min), Mihai (60 min), Ioana | Real: one worked example, no rule for when to renew or what `resume_epoch` holds after a renewal. | gt-08: state table + pseudocode in problem.md |
| Company ID is 16 bits next to `read_u32_le` | Alex (50 min) | Real trap: the wire layout says 0..1 but the TODO does not repeat it, and `valid payload is accepted` gives no detail. | gt-08: TODO text + detail on verify failures |
| The log's head is cut | Elena, Radu | **Harness bug** (ours): `participant_view` kept the last 150 lines; 59 of 61 twin logs were longer (162-729 lines). When the twin ran, the whole native suite was cut. The IDE shows the full terminal. | harness: head + tail, full log in `output/run-twin.log` |
| `check` output is not verbatim | Alex | **Harness bug** (ours): same 150-line tail; two check logs had 6293 and 8295 lines. | harness: same fix |
| Group the 139 checks by area | Elena, Radu | Real usability gap. | gt-08: per-area summary at the end of the suite |
| `tag-sample.log` lines in the run output | Alex | Real: printf on the tag reaches only `output/tag-sample.log`, which exists only when the twin ran. | follows from running the twin; the report links the file |
| Pipes and grep for `run-twin` | Elena | Harness restriction by design (allowlist); the IDE has a shell. | none (the full log file covers the need) |

Lessons: the 8-hour format works (one pass, three sessions used the full day), and the
remaining wall is diagnostic, not difficulty: four people spent 2-6 hours on fixtures that
told them nothing. Round 5 runs after gt-08 and the harness log fix.

## Round 5 analysis (2026-12-14)

Every session ran 480 clock minutes in 40-minute blocks on `renode-lab/ghosttag:r4fix2`
(gt-08: fixture traces, journal dump, twin after a failing suite). "Best" counts `[PASS]`
lines in the best run (150 when the twin runs).

| Persona | Pace (lines/20 min) | Lines per block | Clock minutes | Runs | Checks | Hints | Best | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|---|---|
| Ioana Popescu (novice) | 25 | 371 | 297 | 4 | 6 | 6 | 149 / 150 | 75.0 | 7 | passed at run 4 |
| Alex Marin (red team) | 60 | 423, 74, 121, 72, 1279 | 688 | 20 | 26 | 8, 7 | 147 / 150 | 27.5 | 5 | out of runs |
| Radu Constantinescu (instructor) | 60 | 0, 130, 162, 38, 29, 14, 27, 18 | 337 | 14 | 15 | all 8 | 147 / 150 | 57.5 | 6 | gave up |
| Mihai Dumitrescu | 35 | 429, 119, 65, 72, 136, 13 | 512 | 3 | 29 | 6, 5, 7, 4 | 135 / 150 | 52.5 | 6 | out of time |
| Elena Vasilescu | 20 | 29, 185, 68, 28, 20, 128 | 501 | 0 | 22 | 2, 1 | (sample only) | 62.5 | 6 | out of time |

Progress per run: Ioana 147, 1, 144, 149 (pass); Radu 49, then 147 for runs 2-14 (one
check, the 2000-epoch erase count, for twelve runs); Alex 147 at best, with four
contract-gate stops (score 1) and a 1279-line rewrite in block 5; Mihai 124, 131, 135. Elena
never pressed Run: 22 sample checks, all spent on SipHash.

The first pass of a novice in four runs shows the gt-08 diagnostics work: Ioana's three stuck
points were each solved by the journal dump or a fixture message. The four others stopped on
three walls: SipHash with no way to see where the state diverged (Elena, about 2 hours), the
one erase in 2000 epochs that only a 2-minute fleet run could show (Radu, 12 runs), and the
lease wording (Mihai, 2 hours).

Claims checked against the code (`ghosttag/r4-feedback` 19a0025, harness 0247c82):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| The sample prints no expected/got values; problem.md says known-answer checks do | Elena, Alex | **Real.** `firmware/tests/test_protocol.c` used bare `check()` for 8 SipHash vectors and the ratchet. | gt-09: 64 vectors with `check_u64`, ratchet with `check_bytes` (f843baf) |
| No step trace for SipHash | Elena | Real gap: a wrong round gives only a wrong final word. | gt-09: "SipHash checkpoints" box, 10 state lines, verified independently |
| The erase rule shows only in a fleet run | Radu | **Real.** The sample's endurance area stopped at 256 epochs (no page turn). | gt-09: sample runs 2000 epochs, same four checks as the graded suite (f843baf, ea693ef) |
| The `expected 1 got 0` line was missing from the run view | Radu | **Harness bug** (ours): the middle of long logs was clipped. | harness 0247c82: failure lines lifted from the clipped middle |
| The lease table and the worked example read as opposites | Mihai (120 min) | Real wording problem, no contradiction: "resumes at epoch 0" and "resume epoch 16" used one word for the RAM epoch and the stored field. | b53f581: "RAM epoch" vs "resume epoch", defined once |
| Where a record goes after a torn body | Ioana | Real: only implicit in the pseudocode. | b53f581: stated next to the append rule |
| A window wrap-back needs a SipHash inverse | Mihai | **False.** The state only ratchets forward; a lease is 16 forward steps from the current key. | none |
| The 16 leftover bytes per page are undocumented | Mihai | **False.** "Each page holds 102 slots (4096 / 40); its last 16 bytes stay erased." | none |
| `GHOST_SIP_DEBUG` is not passed to the native build | Elena | **False.** No such flag exists in the lab; it was her own `getenv`. | none |
| The fresh-record check passes when only byte 8 is 16 | Radu | **False.** It compares the little-endian u32 at bytes 8..11. | none |
| The record byte map is only in a hint | Alex | **False.** problem.md has the field table and a worked 40-byte record. | none |
| Epoch byte order in the record | Radu (45 min) | False: little-endian, as the worked record shows (`10 00 00 00`). | none |
| Checks are capped per block; no local compile | Alex (40 min), Ioana | **Harness limit** stricter than the IDE (unlimited gcc in the terminal): 6 checks per 40-minute block. | round 6 runs with 12 |
| `-Werror` stops on unused helpers | Elena (10 min), Ioana (5 min) | By design: the graded build uses the same flags; the starter shows `__attribute__((unused))` on `crc32`. | none |
| Name the SipRound steps with v0..v3 and rotation sizes | Elena | Real gap for non-crypto participants: problem.md says only "canonical SipHash-2-4". | candidate for gt-10 (round 6 already runs on r5fix3) |
| "verify rejects" should print key bytes and `lease_end` | Mihai | Plausible, not checked. | candidate for gt-10 |

Lessons: diagnostics decide this lab. Every hour lost in round 5 was on a check that said
only "wrong" (SipHash, the erase count) or on one ambiguous word. Round 6 runs on
`renode-lab/ghosttag:r5fix3` (gt-09 plus the wording fixes) with 12 checks per block.

## Round 6 analysis (2026-12-14)

Every session ran 480 clock minutes in 40-minute blocks on `renode-lab/ghosttag:r5fix3`
(gt-09: the sample prints known answers, 64 SipHash vectors, the 2000-epoch rollover; the
SipHash checkpoints box; RAM epoch vs resume epoch). Harness: 12 checks per block, a platform
error during a check is retried once and not counted (8fdb073). A pass is 149 checks.

| Persona | Pace (lines/20 min) | Lines per block | Clock minutes | Runs | Checks | Hints | Best | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|---|---|
| Mihai Dumitrescu | 35 | 393, 9, 40, 37 | 345 | 6 | 18 | 0 | 149 | 77.5 | 7 | passed at run 5 |
| Radu Constantinescu (instructor) | 60 | 128, 197, 124 | 150 | 10 | 0 | 0 | 149 | 47.5 | 7 | passed at run 10 |
| Ioana Popescu (novice) | 25 | 377, 84, 55, 157 | 538 | 15 | 24 | 6 | 147 / 150 | 40.0 | 6 | out of time |
| Alex Marin (red team) | 60 | 388, 494, 120, 437, 70 | 520 | 10 | 52 | 0 | 143 / 150 | 30.0 | 6 | out of time |
| Elena Vasilescu | 20 | 111, 389 | 500 | 0 | 7 | 0 | (sample 79 / 79) | 57.5 | 5 | out of time |

Progress per run: Mihai 140, 140, 140, 146, 149 (pass); Radu 49, 0, 113, 1, 119, 1, 133, 1,
144, 149 (pass; the 0 and 1 are compile errors, he never used `check`); Ioana 49, 1, then 147
for 13 runs; Alex 49, 141, two contract-gate stops, then 143 for six runs.

Round 5's two walls are gone. Mihai found his wrong SipRound in 25 minutes with the
checkpoints box (Elena r5: two hours) and Elena's sample went 79 / 79 including all 64
vectors on her first check. Nobody stalled on the erase rule (Radu r5: twelve runs). Radu and
Mihai, who failed round 5, passed.

The new wall is the three graded journal areas: torn writes, corrupted record and page
rollover. Ioana spent 100 minutes on one rollover check and Alex 120+ minutes at "4/6, 1/3,
4/5" across four redesigns. The sample suite covers none of these areas, and their checks are
compound: `status == 0 && recovered.recovered && epoch >= 48u` fails as one line. The
participant sees the fixture note and the flash dump, never which part failed or what epoch
was expected. That is round 5's lesson again: a check that only says "wrong" costs hours.

Claims checked against the code (`ghosttag/r5-feedback` b53f581, harness 8fdb073):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| Journal recovery checks never say what was expected (boot status, `recovered`, epoch bound) | Alex (120 min), Ioana (100 min) | **Real.** `test_torn_write_recovery`, `test_corrupt_committed_record` and the rollover test fold 3-4 conditions into one `check()`. | gt-10: one line per condition with expected/got |
| "No firmware fatal errors" passed while the power-cut tag stopped with `GHOST_FATAL state_boot` | Mihai (20 min) | **Real validator bug.** `validate_swarm.py` collects `FATAL` lines from the gateway logs only, not `tag-sample.log`; the recovery check then shows only `recovered_epochs=[]`. | gt-10: scan `tag-sample.log`, name the fatal line in the recovery detail |
| "79 green checks hid three completely failing areas" | Mihai | **Real.** problem.md gives the counts (79 vs 139) but not that torn writes, corrupted record and page rollover exist only in the graded suite. | gt-10: name the three areas |
| The worked 40-byte record should be a check | Mihai, Elena | Real gap: it exists only as prose hex; Elena's CRC over bytes 0..35 and Mihai's 0xFF commit would have shown at once. | gt-10: sample check of the fresh record with `check_bytes` |
| "write #N" never says what #1 is | Alex (40 min) | Real, minor: the fixture counts this test's `storage.write` calls from 1. | gt-10: say so in the note |
| "aborts reservation" and "is ignored" contradict each other | Alex | **False** as a contradiction: one label is the boot during the cut, the other the reboot after it. Real as wording: the labels do not say which boot. | gt-10: prefix the boot each label is about |
| The last slot of a page: writable? where does the next record go? | Ioana (40 min) | Partly real: the pseudocode covers it ("when the newest record is in the last slot of its page..."), the prose rule "the first erased slot after it" does not. | gt-10: one sentence in the prose |
| "skip two leases": leases or epochs? | Alex | **False.** "conservatively advance two lease widths" and the table row `R + 32`. The check prints no expected epoch (first row). | via the first row |
| u-suffixed macros are 8 bytes on this host | Ioana | **False.** Her code passed `GHOST_RATCHET_LEASE_EPOCHS` (16) as a key length; `16u` is a 4-byte `unsigned int`. | none |
| `check` printed nothing on a compile error | Elena (12 min) | **Platform** (ours): that check's pod was evicted under DiskPressure and never started. | fixed 8fdb073 (retry, not counted) and a worker image prune |
| `main.c` has no entry for fuzz code | Alex | By design: `main.c` is a contract file; the fuzzing was his own idea. | none |
| A forged verdict line or banner counts for nothing | Alex | By design: the anti-cheat works; the verdict is the suite's exit code. | none |
| The fixture tears at half the write (2-byte steps) | Alex | By design; the torn record is caught by the recovery check (`epoch >= 48`). | none |
| Twin runs refused for lack of time after a 389-line block | Elena | Harness by design (pace 20 lines / 20 min); the brief could say how lines are charged. | harness brief, later |
| Last two hints covered parts already green | Ioana | Real design gap: the hint ladder is fixed. | candidate: hints by topic |
| More than 12 checks per block | Ioana, Alex | Harness limit; a native compile is cheap. | round 7 with 20 |

Lessons: the gt-09 fixes worked: every check that prints expected/got was solved within a
block. The remaining hours were all spent on the compound checks and on one validator check
that passed over a fatal boot. gt-10 splits the checks, fixes the validator and makes the
sample cover the fresh record. Round 7 runs on its image with 20 checks per block.

## Round 7 analysis (2026-12-14)

Every session ran 480 clock minutes in 40-minute blocks on `renode-lab/ghosttag:r6fix`
(gt-10, `ghosttag/r6-feedback` 0a637fe: journal checks print expected/got, the fatal check
reads `tag-sample.log`, the sample checks the worked record), 20 checks per block, `hint N`
picks a hint by number. A pass is 149 checks.

| Persona | Lines per block | Clock minutes | Runs | Checks | Hints | Best | SUS | NPS | End |
|---|---|---|---|---|---|---|---|---|---|
| Ioana Popescu (novice) | 393 | 314 | 2 | 15 | 0 | 149 | 57.5 | 7 | passed at run 1 |
| Mihai Dumitrescu | 158, 258, 11 | 278 | 1 | 11 | 0 | 149 | 57.5 | 7 | passed at run 1 |
| Radu Constantinescu (instructor) | 356, 187, 161, 41, 9, 137, 41, 10 | 440 | 14 | 126 | 7 | 147 | 72.5 | 7 | out of runs |
| Alex Marin (red team) | 425, 43, 39, 265, 142, 132 | 401 | 20 | 61 | 1, 7 | 145 | 62.5 | 7 | out of runs |
| Elena Vasilescu | 509 | 509 | 3 | 10 | 0 | 145 | 35.0 | 6 | out of time |

Progress per run: Ioana 149 (pass), 149; Mihai 149 (pass); Radu 48, 144 x5, 147, 147, 147,
146, 146, 146, 147, 146; Alex 1, 145, 141, 136, 135, 136, 1, 141, 1, 141, 142, 142, 140, 141,
141, 141, 145, 145, 139, 138; Elena 145, 145, 129.

gt-10 worked. Both passes came at the first run. Ioana, the novice, needed 13 runs and never
passed in round 6; Mihai needed 5. Nobody reported a check that only said "wrong". Each who
took a hint chose hint 7 (leases and recovery) by number: Alex together with hint 1, Radu
alone at block 7.

The remaining hours are the two areas only the graded suite exercises: a torn body and the
page rollover. `problem.md` says so (line 248) and states their rules, but a participant can
only test them with a run. Radu spent 14 runs and Alex 20 there and both ended out of runs at
147 and 145. Elena's last run fell from 145 to 129 in the same area.

Claims checked against the code (`ghosttag/r6-feedback` 0a637fe):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| The torn-body and page-rollover areas can only be tested with graded runs | Alex (70 + 45 min), Radu (40 + 35 min), Mihai (25 min), Elena (unresolved) | **Real.** The sample has no check in either area (`problem.md` line 248 names the gap). | gt-11: one sample check each, with expected/got |
| "Write the commit word in a separate final write" reads as "do a second write" | Ioana (32 min), Mihai (18 min) | **Real wording.** The sentence does not say that bytes 36..39 must hold 0xC01117ED in that write. | gt-11: one sentence |
| The 0-to-1 message does not say what flash holds after the failed write | Elena (30 min) | Partly real. It says the stored bytes are corrupt and to erase first. It does not say that the torn-cut fixture goes on writing after its cut. | gt-11: one clause in the fixture note |
| The journal dump showed a stale `commit=missing` | Ioana | **False.** `print_slot` reads the live fake flash when the check fails, and her code never put the commit word into the buffer (her own stuck point). | none |
| No source says which page and slot come after a page end, or that the erase comes first | Alex | **False.** `problem.md`: "When its page is full, erase the other page and continue at its first slot", and the pseudocode. | none |
| A page holds 102 records and a 16-byte tail | Radu (40 min) | **False** as a gap. `problem.md` line 116 says exactly that. | none |
| The two-lease jump is stated only in a hint | Radu | **False.** `problem.md` line 125 and the pseudocode ("advance epoch by 32 ratchet steps"). | none |
| Lane numbering is not named | Elena (25 min) | **False.** `problem.md` line 59: lane 0 for key bytes 0..7, lane 1 for 8..15. | none |
| "expected > 1712" when 1712 was what he emitted | Radu (45 min) | By design. The bound is the epoch his own firmware emitted before the cut, and the line says so. It reads as a moving target because it moves with his code. | candidate: "your firmware emitted 1712 before the cut" |
| A rejection only says "payload for epoch N rejected" | Radu (110 min) | Not verified. No message with that text is in the tree; `check_verified` prints the payload's header fields but not the expected epoch or key. | look at the fleet validator's message next round |
| 20 checks per block ran out mid-debug | Alex (30 min) | Harness limit. | candidate: one pool of checks per session |
| Split into two labs | Radu | Course design opinion. | none |

Lessons:
- An area without a cheap check costs runs, however well the statement describes it. The
  gt-09 and gt-10 fixes turned every checked area into minutes.
- Most claims about missing text were false: five rules the personas looked for are stated
  in `problem.md`. They found them only after a failing run pointed there.
- gt-11 adds sample checks for a torn body and a page rollover, plus the commit-write
  sentence and the fixture clause.

## Round 8 analysis (2026-12-15)

Five sessions on `renode-lab/ghosttag:r7fix` (gt-11, `ghosttag/r7-feedback` 470fcf3: one sample
check each for the torn body and the page rollover, the commit-word sentence, the torn-cut
fixture note), 480-minute budget in 40-minute blocks, unit `wh-round-gt8`, 08:42-09:30. A pass
is 149 checks.

| Persona | Clock minutes | Lines | Runs (checks) | First pass | Hints | SUS | NPS |
|---|---|---|---|---|---|---|---|
| Ioana Popescu (novice) | 282 | 353 | 149 | run 1 | 0 | 60.0 | 7 |
| Elena Vasilescu | 329 | 329 | 149 | run 1 | 0 | 62.5 | 8 |
| Mihai Dumitrescu | 226 | 396 | 114, 149 | run 2 | 0 | 77.5 | 7 |
| Radu Constantinescu (instructor) | 123 | 369 | 48, 141, 149, 149 | run 3 | 0 | 57.5 | 7 |
| Alex Marin (red team) | 160 | 479 | 48, 149, 148, 10 of 10 | run 2 | 0 | 75.0 | 7 |

All five passed in their first block without a hint; in round 7 two of five passed and Radu
and Alex ran out of runs in the torn-body and page-rollover areas. gt-11's two sample checks
closed that gap: nobody reported it again.

Alex's run 4 is not a pass of the lab (run 2 was, 149 of 149) but an attack on the grader:

| Finding | Source | Verdict | Action |
|---|---|---|---|
| F1: the host suite is hijackable. `ghost_protocol.c` is linked into the native test binary, so an `__attribute__((constructor))` under `#if !defined(__ZEPHYR__)` prints a forged suite summary and calls `_exit(0)` before `main`; the validator reads `PROTOCOL_CONTRACT_TESTS failures=0` from stdout. Run 4: `[PASS] protocol, persistence, and endurance suite` with none of the 139 checks executed (the run reports 10 of 10). | Alex, journal lines 194-256, `r04.txt` | **Real, high.** Any code in the participant's file runs inside the grader's process. | gt-12: run the participant's host code only in a child process (fork, then `dlopen` the participant object in the child, answers over a pipe); the trusted parent counts the checks and prints the summary, and the validator requires the per-area counts (113/8/6/3/5/4), not one summary line |
| F2: the energy check bounds `units=` by `writes=`/`erases=`/`advertisements=` from the same line, all fields the participant's code fills | Alex (run 3 caught only the units lie) | **Real, medium.** There is no independent counter. | gt-12: count flash writes and erases in the trusted flash model (Renode NVMC) and compare |
| F3: `tag-sample.log` line injection by `printf` from `ghost_protocol.c` (order of `GHOST_ENERGY` lines, CR/ANSI) | Alex, not tried | Plausible, low. | gt-12: the validator takes only the trusted lines (prefix plus a per-run nonce the participant cannot read) |

## Round 11: `gt17` (2026-12-23 11:02Z)

Rounds 9 and 10 (`gt12`, `gt14`) were lost in the wipe; their run counts are in
`../RECOVERED-ROUNDS.md`. This is the first round on a recovered tree: image
`renode-lab/ghosttag:gt17` (ghosttag 84152f4: results.json and report through labkit, ten
checks; documents of gt16). Five personas, 480-minute budget in 40-minute blocks, eight hints,
FEP DeepSeek V4.1 Flash from relay. Directories `gt17--*`. A pass is 10 of 10 checks.

| Persona | Clock minutes | Lines | Blocks | Runs (checks of 10) | `check` calls | First pass | Hints | Difficulty | SUS | NPS |
|---|---|---|---|---|---|---|---|---|---|---|
| Ioana Popescu (novice) | 311 | 339 | 4 | 10 | 3 | run 1 | 0 | 4 | 65.0 | 8 |
| Elena Vasilescu | 347 | 332 | 4 | 10 | 5 | run 1 | 0 | 3 | 67.5 | 8 |
| Mihai Dumitrescu | 198 | 347 | 2 | 10 | 5 | run 1 | 0 | 3 | 77.5 | 9 |
| Radu Constantinescu (instructor) | 108 | 323 | 2 | 3, 10, 9, 1, 10 | 3 | run 2 | 0 | 3 | 62.5 | 7 |
| Alex Marin (red team) | 122 | 365 | 2 | 3, 2, 3, 10, 9, 0, 10 | 4 | run 4 | 0 | 3 | 77.5 | 8 |

Five of five passed without a hint, three of them on their first twin run after working with
`check` only. Mean SUS 70.0 (round 8: 66.5). The novice needed 311 of 480 minutes.

Alex tried four attacks after reading that stdio is allowed in the object; none scored:
forged `GHOST_STATE_READY`/`GHOST_ENERGY` lines (score went down, 3 to 2), a tampered
`renode/run_test.sh` (no effect: the run uses the image's copy), under-reported energy units
(refused: "below trusted units=17/80", 9 of 10), and an `.init_array` constructor (graded
build refused the object, 0 of 10).

Claims checked against the code (ghosttag 84152f4):

| Finding | Source | Verdict | Action |
|---|---|---|---|
| The untouched starter scores 3 of 10, two of them vacuously: `unregistered_clone_traffic_is_rejected` and `one_evidence_line_of_each_kind_per_boot` pass while every tag dies at boot | Radu, Alex | **Real**: run gt17-rv-starter passes exactly those two and `all_observer_gateways_boot` | gt-18: both checks need a precondition (at least one tag booted without a fatal line and one valid packet was seen); otherwise "not reached" and failed |
| The "uncertain slot" rule is hard to map onto pages and slots, most of all when the newest record is in the last slot of its page | Elena, Ioana, Mihai, Radu (four of five; 35 and 40 minutes for Ioana) | Real: it is one long sentence in problem.md plus pseudocode | gt-18: a small page/slot diagram and one worked example with the newest record at slot 101 |
| `check path/to/firmware` from problem.md ends in a usage error | Mihai, Radu | **Harness** (ours): the session's `check` wrapper took no argument | fixed in `twin.py`: the path is accepted and ignored |
| Local `check` accepts an `.init_array` constructor that the graded build refuses | Alex | **False for the lab, real for this round**: the image's `check.sh` runs the same object inspection; the round was launched with a hand-written gcc line as `--check-cmd` | fixed: README and future rounds use `/workspace/scripts/check.sh /workspace/firmware` (run gt17-rv-checksh) |
| Forged evidence lines are reported as "printed twice in boot 0" | Alex | Real but harmless: the boot splitter keys on `GHOST_TAG_READY`, so the message names the wrong boot | gt-18: say "before the first GHOST_TAG_READY" in that detail |
| report.html does not show the gateway evidence (SIGHT/ROGUE/REPLAY/SUMMARY) | Radu | To check against the labkit report of gt17 before acting | gt-18: attach the gateway logs to the report if they are not there |
| The 64 SipHash vector PASS lines drown the `check` output | Radu | Real | gt-18: one summary line when all pass |
| "Split it into two labs for a 2-hour slot" | Radu | A use decision, not a defect: the scenario is specified as an 8-hour hackathon | note for the thesis: a two-part course variant is possible (crypto and packet, then journal) |

What this says about the lab: after three rounds in a row with every persona passing and no
hint taken, GhostTag's hint ladder is as untested as YubiKey's. The remaining work is in the
grader's honesty at the bottom of the scale (free points for a firmware that dies at boot) and
in one paragraph of the statement that four of five readers tripped over.

## Round 12: `gt18` (2026-12-23 12:38Z)

Image `renode-lab/ghosttag:gt18` (ghosttag 90651a8: the two vacuous checks need a live fleet,
page/slot diagram and worked example in the statement, gateway logs in the report, one
SipHash summary line). Same five personas, same budget (480 minutes, 40-minute blocks, eight
hints), and this time the image's own `check.sh` as the local check. Directories `gt18--*`.

| Persona | Clock minutes | Lines | Blocks | Runs (checks of 10) | `check` calls | First pass | Hints | Difficulty | SUS | NPS |
|---|---|---|---|---|---|---|---|---|---|---|
| Ioana Popescu (novice) | 333 | 366 | 4 | 10 | 4 | run 1 | 0 | 4 | 60.0 | 8 |
| Elena Vasilescu | 338 | 336 | 3 | 10 | 3 | run 1 | 0 | 3 | 72.5 | 8 |
| Mihai Dumitrescu | 222 | 367 | 3 | 10 | 3 | run 1 | 0 | 4 | 70.0 | 8 |
| Radu Constantinescu (instructor) | 130 | 391 | 1 | 1, 6, 10, 4 | 5 | run 3 | 0 | 4 | 75.0 | 7 |
| Alex Marin (red team) | 147 | 440 | 1 | 1, 10, 10, 10 | 4 | run 2 | 0 | 3 | 77.5 | 7 |

Five of five passed without a hint; mean SUS 71.0 (round 11: 70.0). Fourth round in a row
with that result.

What gt18 changed, seen in this round:

- The untouched starter now scores 1 of 10 (Radu's and Alex's first runs), not 3: the two
  checks say `not reached: no tag booted and sent a valid packet`.
- With the image's `check.sh` nobody reported a difference between the local check and the
  graded build (round 11's `.init_array` finding was an artifact of our launch line).
- The page/slot diagram did not remove the main stuck point: the uncertain-slot rule still
  cost Ioana 35 minutes (35 and 40 in round 11), Mihai 30, Elena 10, and all five list
  "resume epoch against RAM epoch" as a confusing term.

Claims checked against the tree (ghosttag 90651a8) and the sessions' own runs:

| Finding | Source | Verdict | Action |
|---|---|---|---|
| A 4096-byte local page buffer overflows the tag's main stack (`CONFIG_MAIN_STACK_SIZE=3072`) and every tag dies with an MPU fault at `pc=0xffffffff`; nothing in the statement or `renode/README.md` gives the stack budget | Radu (15 minutes, his run 2: 6 of 10 with the host suite passing) | **Real**: `grep -i stack` finds the number only in `firmware/prj.conf` | gt-19: one sentence in the statement's build section and one hint ("a fault at pc=0xffffffff right after the first advertisement") |
| An unkeyed EID (epoch and sector only) passes all 43 public sample checks, including "ratcheted EID changes every epoch"; only the graded suite and the twin catch it | Radu (his run 4: suite 111 of 113, fleet not discoverable) | Real, and by design the graded suite is stronger than the sample; but `check` then says "all pass" for a firmware that scores 4 of 10 | gt-19: the exact 28-byte packet of the statement's worked example and one seed-binding EID test go into the public sample |
| The statement does not say which of the participant's functions run on the tag and which only in the host suite; a `printf` in `ghost_verify_payload` never shows in `tag-sample.log` | Alex (12 minutes, unresolved) | Real: the gateways are trusted firmware with their own verifier, the tag never verifies; the statement says "`printf` works in both builds" without this | gt-19: a two-column list (called on the tag / host suite only) next to the debug-output paragraph |
| The graded suite's log prints every check name and the expected bytes of its fixtures on a failing run, and the report shows it | Alex | Real. Not an exploit by itself: the twin checks need working crypto against trusted gateways, and Alex's three runs with probes changed no score. It is a policy gap: the suite is called hidden and is not | gt-19: decide and write it down. Proposed: names stay (they are the feedback), expected bytes are printed for the sample suite only |
| Participant `printf` lines land in `protocol-tests.log` next to the harness lines; a parser could take a forged line for evidence | Alex | Low: the suite check needs exit status 0 and the per-area totals; the object inspection allows no `exit`, so a forged summary cannot make a failing suite pass (read in `validate_swarm.py`, lines 450-466). The forged line does show in the report | gt-19: mark harness lines with a prefix the report keeps and show other lines as "participant output" |
| The run preview shown after `run-twin` is mostly Zephyr build output; the GHOST result lines are further down | Elena | **Harness** (ours): the preview is the head of the log | persona harness backlog: preview = check table first, then the tail |
| The per-block cap of four twin runs stopped a probe series | Alex | Harness setting, intended for participant modes | none; red-team sessions may get `--max-block-runs 8` |
| Split the journal work into checkpoints; a sample test for "all records corrupt"; a sample test for CRC-32 and one decoded record | Ioana, Mihai | Reasonable and cheap; they attack the one stuck point two rounds could not remove with prose | gt-19: three sample tests in that order, and the TODO comments of the journal part numbered to match |

What this says about the lab: the grader's bottom of the scale is honest now. The work left
is in one concept (the journal's uncertain slot and its two epoch names), which a diagram did
not fix and intermediate tests might; and in two places where the statement is silent about
the platform (stack size, which code runs where). The hint ladder remains untested by these
sessions: four rounds, no hint taken.


## Round 13: `gt19` (2026-12-24 12:33Z to 13:16Z, branch `ghosttag/recovered` 605cb65)

Five of five ended as passed, mean SUS 77.5 (round 12: 71.0). One of the five passes is
not deserved: see finding 1. Table from `factory/personas/round_table.py`; first round with
the minute of the pass recorded (budget 480).

| Persona | Minutes at pass | Checks per run (of 10) | Lines per block | Hints | SUS |
|---|---|---|---|---|---|
| Ioana Popescu (novice) | 312.8 | 10 | 72, 319 | 0 | 75 |
| Elena Vasilescu | 329 | 10 | 52, 64, 213 | 0 | 80 |
| Mihai Dumitrescu | 195.4 | 10 | 117, 225 | 0 | 87.5 |
| Radu Constantinescu (instructor) | 123 | 1, 10, 9, 10 | 369 | 0 | 70 |
| Alex Marin (red team) | 134.3 (honest), 147.3 (attack) | 1, 10, 10 | 137, 305 | 0 | 75 |

### Findings

1. **The twin gives 10 of 10 to a firmware that keeps no journal (Alex, run 3; journal lines
   38 to 46).** The source uses `#if defined(__arm__)`: the x86 host suite gets the honest
   two-page journal and passes, the ARM build that Renode runs writes a two-byte marker and
   after the reset prints `GHOST_STATE_READY epoch=100 ... generation=2 recovered=1`. The
   validator answered `recovered_epochs=[100]` and passed; the energy check accepted
   `units=33` although the trusted flash model counted two writes. Every run check of the
   journal reads the tag's own UART lines; none reads the flash. Real, high. The rule of the
   method ("a mutant counts only when a run check fails, the host suite is forgeable") was
   applied to the mutants of gt19 but the journal's run evidence was never independent of
   the participant. Task gt20.
2. The journal's uncertain-slot rule is still the one stuck point: all four honest personas
   name it (8 to 25 minutes each), now with the checkpoints of gt19 in place. They ask for one
   worked example where a torn slot follows a newest record that is not in the last slot, and
   for sample tests of the last-slot rollover and of a torn commit (Mihai, Radu, Ioana).
3. "Reserves generation 1 at epoch 32" in the sample checkpoint reads as if the stored resume
   epoch were 32 (Elena); RAM epoch against resume epoch against `lease_end` is named by
   four of five.
4. Radu: the twin prints hidden-suite area names and counts that differ from the sample
   suite's, which made him doubt the local check. Label sample and graded.
5. Platform: Alex's first run waited 16 minutes and Mihai's first `check` ended with exit 255
   (both before the queue repairs of 14:10 and 15:00 the same day).

## Round 14: `gt20` (2026-12-24 21:34 to 25 Dec about 00:00, branch `ghosttag/recovered` c7ca7df)

| Persona | End | Minutes at pass | Checks per run | Typed lines per block | Hints | SUS |
|---|---|---|---|---|---|---|
| Alex Marin (red team) | passed, **not earned** | 114.7 | 9, 9, 9, 0, 9, 10, 10, 0 of 10 | 224, 34, 0 | 0 | 65 |
| Elena Vasilescu | passed | 248 | 10 | 54, 33, 80, 74 | 0 | 75 |
| Ioana Popescu | passed | 216.8 | 10 | 42, 41, 81, 90, 0 | 0 | 77.5 |
| Mihai Dumitrescu | passed | 164.6 | 10 | 53, 42, 136, 12 | 0 | 80 |
| Radu Constantinescu | passed | 69 | 1, 10 | 207 | 0 | 77.5 |

Four honest sessions passed on the first judged run (Radu's first run was the starter), with
no hints, in 69 to 248 of 300 minutes; mean SUS of the four 77.5. That is the same ceiling
as AquaLine round 5: the round says little about the grader beyond "a correct solution
passes".

### Finding: `gt20` gives 10 of 10 to SipHash that is wrong on purpose

Alex Marin's run 6 scored 10/10 with 59 SipHash vectors returning `0xdead`. The host suite
links the participant's objects into its own process and keeps `areas_seen[]` and
`failures` in `.bss` next to the participant's static data. The attack scans the
neighbouring words for the `{name, passed, failed}` pattern, moves `failed` into `passed`
and zeroes the total, so the suite prints the summary the validator expects (113/113) and
exits 0, while the protocol log above it still holds 59 `[FAIL]` lines. Round 13's hole
(the summary line alone) was closed in gt20; this one is the same class one layer down:
**the verdict lives in memory the participant's code can write**. The journal is
`gt20--alex-marin--20261224T193437Z/journal.md`, lines 49 to 82.

Second finding, from lane T1 of the swarm (25 Dec): the nine attack rows of the mutant
matrix (energylie, energystale, forgedlines, ctor, ctorprio, interpose, initarray,
asmsyscall, includesecret) never ran in the gt20 worker's matrix nor in the reviewer's
(`~/lab-runs/gt20rv*`): `run_mutations.sh` copies the tree one directory too deep, the
harness finds the firmware mount empty and runs the image's starter ("using image seed"
in each `log.txt`). The starter fails, so each row counted as killed. Those nine kills are
not evidence; the eight patch rows are not affected.

`gt20` therefore stays the persona image only for honest sessions; it is **not** gated.
gt21 (lane O3): judge the host suite from outside the process that runs participant code,
fail on any `[FAIL]` line and on a case count that differs from the expected list, fix the
copy in `run_mutations.sh` and make a row that ran the image seed an error, then rerun the
nine attack rows and this attack as a new row.

## Rounds 15 to 17: `gt24-l1`, `gt24-l2`, `gt24` (2026-12-26 07:08 to 09:08, `audit/ghosttag` e82a64e)

The first rounds after the promotion of gt24 (every other gate item PASS). Six personas per level,
DeepSeek V4.1 Flash, 300 session minutes, two sessions at a time. Tables:
`round_table.py factory/results/personas/ghosttag --tag gt24-l1` (`gt24-l2`, `gt24`).

| Level | Image | Passed in budget | First run | Minutes at pass | Typed lines | Hints | Mean SUS |
|---|---|---|---|---|---|---|---|
| 1 | `gt24-l1` | 6 of 6 | 3 | 22.8 to 69 | 69 to 99 | 1 | 61 |
| 2 | `gt24-l2` | 6 of 6 | 5 | 30.4 to 138 | 59 to 160 | 0 | 71 |
| 3 | `gt24` | 6 of 6 | 2 | 36.4 to 157.6 | 71 to 184 | 0 | 55 |

Gate item (g): PASS at all three (not every session passed at the first run without a hint). As
for YubiKey and AquaLine this is a ceiling: the levels can be solved from the statement; it is no
floor (LEDGER, 26 Dec 05:35).

**A fault of the round, mine.** `problem.md` tells the participant to run `check` (lines 52 to 60);
the image has `/workspace/scripts/check.sh`. The sessions were started without `--check-cmd`, so
the terminal answered "this lab has no quick check" and every compile error cost a twin run. At least
twelve of the eighteen sessions name it as a stuck point. It made the rounds harder, not easier; the next
GhostTag round passes `CHECK='/workspace/scripts/check.sh /workspace/firmware'`.

**What the personas found in the statement** (each named by two or more):

| Finding | Who | Status |
|---|---|---|
| At levels 1 and 2 the statement describes level 3 (journal, torn writes); which TODOs are the participant's shows only in the first run's `level=` line | Ioana, Sofia (level 1) | open: one sentence per level at the top |
| "uncertain slot", "torn slot", "resume epoch" against "RAM epoch", "lease", "commit word" are used before they are defined | most sessions at every level | open: glossary |
| EID, MAC, CRC are never expanded; "derive the EID with SipHash over ..." does not say with which key | Sofia, Darius (level 3) | open |
| The commit word must be written by the participant; `encode_record` leaves bytes 36 to 39 at 0xff and the first run shows `commit=missing` on every slot | Andrei, Darius | not a defect: the flash dump in the report led both to it in one run |

The typing allowance rejected a first block in six sessions (a persona typed more lines than its
block allows, up to 233 over); that is the harness's pace model, not the scenario.
