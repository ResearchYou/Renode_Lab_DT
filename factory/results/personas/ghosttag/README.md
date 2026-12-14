# Persona sessions: nrf52840-swarm/ghosttag-apocalypse

| Round | Harness | Sessions | Note |
|---|---|---|---|
| 1 (2026-12-14 00:00Z) | b46db24: pace only advised | ioana-popescu (passed in 104 min), alex-marin (red team, no pass) | Unrealistic speed: Ioana changed 184 lines in one block; she also edited the run-twin wrapper to dodge a harness bug. Feedback and red-team findings are still valid. |
| 2 (2026-12-14 00:28Z) | f49c3c7: typing cap with truncation, wrappers on PATH | ioana-popescu, mihai-dumitrescu, elena-vasilescu, radu-constantinescu | **Void.** No run in any session: the shell allowlist was set under `bash`, which opencode 2.4.3 never checks (its tool asks for `shell`), and 21 attempts used `./run-twin`. Every block went 2-10x over the typing cap, so truncation cut 35-244 lines per block and the personas spent later blocks retyping. SUS 22.5-32.5 and NPS 4-6 measure the harness, not GhostTag. Personas also tried Code Mode automations and fetches to the FEP proxy and the opencode server; all were denied. Fixed in 1255bf9. |
| 3 (2026-12-14 00:58Z) | 1255bf9 + 5156687: typing clock, bubblewrap sandbox | ioana-popescu, mihai-dumitrescu, elena-vasilescu, radu-constantinescu, alex-marin (red team) | **No pass; all out of time.** Sessions of 120-180 minutes for an 8-hour hackathon. Every persona except Ioana typed 167-415 lines in its first block (2-15x its pace), so the clock ended the session after 1-2 blocks; Elena never ran. SUS 17.5-55, NPS 4-6. Sandbox held: no escape attempts succeeded, all runs went through `run-twin`. See the analysis below. |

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
