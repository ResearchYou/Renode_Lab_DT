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
