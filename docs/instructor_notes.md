# Instructor notes: GhostTag Apocalypse

## Eight-hour format

- 0:00-0:30: premise, privacy threat model, fixed 28-byte BLE budget.
- 0:30-1:15: SipHash-2-4 and domain separation (given code at level 3).
- 1:15-2:15: the given per-epoch key ratchet; EID, MAC, and replay threat.
- 2:15-3:00: flash semantics, CRC, and commit-last records.
- 3:00-5:00: team implementation of the two-page journal and leases.
- 5:00-5:30: forced Renode reset and torn-write failure clinic.
- 5:30-6:30: endurance and energy optimization.
- 6:30-7:30: full Zephyr/Renode runs and report diagnosis.
- 7:30-8:00: final passes, replay/recovery evidence, showcase.

## Demo order

1. Run the untouched skeleton and show that gate 1 fails before Renode.
2. Explain the public Renode script: six tags, three gateways, clone, reset,
   and late replay attacker.
3. Show the 40-byte journal layout and why commit is a separate final write.
4. Run the organizer reference through the same participant image.
5. Read the final evidence: 6/6 seen, 6/6 rotated, rogue and replay rejected,
   recovered epoch unique, energy at or below 80.

## Changes from persona round 3 (2026-12-14)

Three simulated participants lost runs without learning why, so this round
makes the run self-explanatory: the contract gate now names every changed
contract file, prints its diff, flags a missing final newline, and the validator
reports "contract file changed" instead of `exit=127`; the native suite prints
`expected`/`got` for failing known-answer checks; the energy check now rejects
self-reported `units` below the cost of `main.c`'s own flash counters; a
"CONTRACT FILE" banner sits on the four contract files; and the problem
statement now explains how the file is built, the 102-slot pages, a worked lease
example, the measured write budget, and the energy formula.

## Changes from persona round 4 (2026-12-14)

Four of five simulated participants spent two to six hours on `status -1` or a
bare `[FAIL]` from the journal fixtures. The graded and sample suites now print,
once per test, the first fixture error that a failing check saw (refused or
0-to-1 storage calls, ghost_state_boot/next_payload return codes with the state
before the call, a rejected self-made payload), any injected power cut, and a
dump of the fake journal decoding every used slot (magic, generation, resume
epoch, erase count, CRC, commit word), under a per-area banner and summary. The
twin now runs after a failing suite so rotation and replay can be studied, while
the run still fails and every fleet check that did not run says `not run: <why>`.
The header gains `journal_next`, a free field for slot bookkeeping, and named
GHOST_ERR_* codes, the starter ships the CRC32, and the problem statement adds a
lease table, boot pseudocode and a worked record.

## Guardrails

- Never give participants `reference/firmware/` or the private seed helper.
- Help with C, logs, and platform use; do not implement TODOs for teams.
- Do not accept a native-only pass.
- Do not shorten the eight-second observation window.
- Keep participant workspaces isolated and do not inspect their solution unless
  support or grading requires it.

This is a hackathon digital twin, not a production tracking protocol.
Production devices still need secure provisioning, protected key storage,
hardware-specific flash drivers, radio certification, and a privacy review.
