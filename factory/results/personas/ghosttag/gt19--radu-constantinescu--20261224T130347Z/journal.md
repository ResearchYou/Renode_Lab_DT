# Journal of Radu Constantinescu

## Block 1 (min 0-5) — instructor review, untouched starter

Read problem.md, the header, main.c, CMakeLists/prj.conf, renode/README.md and the
sample test file. The task is a compact SipHash-2-4 + key ratchet + AEAD-ish 28-byte
packet + two-page CRC-protected append-only flash journal with leases. The spec is
unusually precise (checkpoints, worked packet, worked record, pseudocode, lease table).
That is a strength for grading fairness, but also a lot of prose for a 1-hour SipHash
starter; an 8-hour hackathon framing is realistic for good students, maybe tight for
median.

Ran the untouched starter in the twin first (run 01). Result: 1/10 checks, suite refuses
on SipHash vectors, tag firmware hits GHOST_FATAL state_boot, gateways see 0 valid.
No environment problem; build and Renode work. Note for review: run-twin already shows
the hidden-suite area counts (SipHash and wire contract 42/113, etc.) while the sample
`test_protocol.c` has far fewer checks; the failure detail lines in the twin do not
print expected values (by design), whereas sample `check` does. Good feedback loop.

Now I will implement the whole core myself as the instructor would, then try a lazy
shortcut (hard-coded worked packet/record) to see whether the grader catches it.

Implementation plan:
- SipHash-2-4 canonical; ratchet with 0x52 || next_epoch_le32 || lane.
- Packet v3, EID domain 0x45, MAC key XOR constants, constant-time verify, epoch cap 1e6.
- Journal: validate magic/CRC/commit; scan both pages stopping at first erased slot;
  newest by generation; uncertainty window per pseudocode; two lease widths skip on
  uncertainty; reserve lease with body write then commit write; rollover erase other
  page; first erased slot after newest for append.

## Block 1, run 2 (~min 15) — full implementation, first try
Wrote TODO 1-6 in one pass (~330 lines; over the 120-line pace but under 240).
Sample `check`: all 70+11+8+5+5+6+4 checks pass; object inspection accepted.
Expect: hidden suite passes too; twin fleet rotates, recovers tag 1, rejects rogue
and replay. Let's see if any graded-only corruption fixture catches a semantic gap.

Result (run 2): 10/10, GHOST_VALIDATION passed=1 ... energy=35/80, suite 139/139
across SipHash/wire 113, normal recovery 8, torn writes 6, corrupted record 3,
page rollover 5, endurance 4. Tag-1 recovery: epoch=16 lease_end=32 generation=2
recovered=1 units=17 then 33. Good. So the intended solution passes cleanly and the
report maps each check to a goal.

## Block 1, lazy shortcut test (~min 30) — instructor review
ATTACK 1 (lazy student): leave all logic correct but make ghost_state_energy_units
return 0 regardless of generation/erase_count/advertisements, hoping the validator
only checks the reported number against the 80-unit budget and not actual flash
activity. Also sample check should still pass. If the twin only checks units<=80,
this loophole should be closed in required changes.

Result (run 3): sample `check` still passes, twin protocol suite passes 139/139, but
the energy check catches it: "reported units=0/80 at epoch=0 is below trusted
units=17/80 (trusted writes=2 erases=0)" -> 9/10. Good: the validator cross-checks
the reported value against trusted write/erase counts, so returning 0 does not work.
Restored the formula; run 4 returns to 10/10, energy=35/80, 525 valid packets,
rogue=55, replay=29, recovered epoch 16.

Instructor-review notes so far:
Strengths: precise contract and worked vectors (packet, record, SipHash checkpoints),
sample suite with useful failure dumps, hidden suite has 139 checks vs sample 70 and
adds torn-commit, rollover corruption, page-rollover torn write, epoch-cap and
big-endian seed-absence checks; twin gives clear per-check evidence and report;
object inspection (allowed symbols/sections/libs) is a strong anti-cheat guard;
energy cross-check catches fake reporting.
Problems/risks for 90 students: the task is very long for a 2-hour slot; median
student will need >2 hours, and the journal pseudocode/uncertainty rule (especially
the last-slot/other-page slot-0 corner and torn-commit rollover) is easy to misread;
sample suite vs twin hidden suite mismatch can confuse (twin prints hidden area counts
even when check has fewer); stack/object constraints are mentioned but only enforced
at build time. Required changes if adopted: split into staged milestones with graded
checkpoints (crypto/packet before journal, journal before twin), align sample suite
area names/counts or label hidden vs sample clearly, add a tiny "no-hardcode" test
note for students, and consider giving one sample torn-commit and rollover-corruption
fixture since hidden tests them. Verdict tentative: adopt with changes.

BLOCK DONE