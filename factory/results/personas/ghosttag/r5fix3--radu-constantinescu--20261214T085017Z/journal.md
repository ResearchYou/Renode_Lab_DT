# Journal of Radu Constantinescu

## Block 1, run 1 (~min 10) — read everything before touching anything
Did: read problem.md end to end, header, main.c, sample test, renode/README. Ran the untouched starter.
Saw: the starter fails loudly and usefully. 64 SipHash "expected vs got" lines, then a *graded-looking* suite body with the journal dump for every failing fixture, then the swarm still runs, then a 9-item HTML report with per-tag evidence. The bootstrap record in problem.md (bytes and CRC value) is the kind of help a student actually needs.
Concerns already: two "SipHash and wire contract" subareas (42/113) mix "canonical vector" with "replay fixture" — a student who is stuck on byte 12 cannot tell which of the 64 vectors are the acknowledgeable ones. And the schedule table promises 8 hours; the brief gives 40-minute blocks.
Feeling: focused. Next: SipHash, vectors 0..63 first. Lists 2..6 of the test will tell me where the wire format is overspecified — that is also where students will burn time.

## Block 1, run 1 (~min 22) — SipHash-2-4
## Block 1, run 4 (~min 33) — ratchet, packet, verify
Change: ratchet_step, an EID/MAC builder with domain 0x45 and the 0x4d/41/43/a7 MAC-key mask, and ghost_verify_payload (header check, epoch cap before derivation, single aggregated diff, no early exit).
Expect: exact 28-byte vector and all tamper checks green.
Result: **my own bug** — `sizeof(mac_key)` on an array parameter passed under `-Werror=sizeof-array-argument`; the run stopped before building and spent one of my four runs just on the compile. Fixed to `16u`. The compile gate works, but the headless runner burns a full run on a one-line typo that a student would fix in the editor with an inline squiggle. For a 90-student lab with a run quota this is expensive.
Feeling: confidence 3/5, frustration 3/5 — not at the lab, at myself, and at the run counter.
Next: rerun; the head of the log is the exact packet vector. Observed in run 3 (before my builder): the sample suite's first vector segment is *not* the 64 above — a student who lands in the "wire" half has no checkpoint and only sees `got 0000…`. Handing that defect to the lab author after the session.

BLOCK DONE

## Block 2, run 5 (~min 46) — end of the wire protocol
Did: rerun with the MAC-key fix. 64/64 vectors, ratchet known answer, exact 28-byte vector, all 28 tamper checks, re-signed-header checks (company id / version / EID), epoch cap, seed-absence — green. Wire half 113/113. On air: one tag adverts at epoch 0 and is verified by gateway 0 (`unique=1 valid=31`), everyone else missing (stub boot), `rogues=0` interesting — the untrusted clone is only rejected once packaging is right.
Expectation vs reality: the joint 113 partition *is* passable when you go in order; my run 3 worry was premature and I should note that fairly.
Cost: my first `-Werror` fatality also lost the sample suite; native test+swarm in one call means every typo can meddle with the eventual fleet. Generated test is available.

## Block 2, run 6 (~min 58) — journal scan and reserve_lease
Did: page scan, slot validity (magic+CRC+commit), newest-generation pick, fallback lease, one conservative `+32` for uncertain neighbours, fresh equals key. `next_payload` calls `reserve_lease` only on `E == lease_end`, then emits.
Expect: torn writes, corrupted record, rollover, endurance all avoid lease reuse; code order — **unused var**, **set-but-not-used**, **`uint8_t*` cast error**.
Result: compile abort, 0 checks. Fixed the three.
Feeling: confidence 3/5, frustration 2/5 — a student would see these in the editor; here each one costs a 3-minute run against 10 remaining.
Next: rerun, then compare the dump against the table in problem.md side by side.

BLOCK DONE

## Block 3, run 7 (~min 112) — first real journal
Result: fleet almost whole (6/6 rotating, clone and replay refused), but boot after a found record asks for offset 8192 → `storage.write(offset=8192)` past the end. My `journal_next` used the *hole* index instead of "one past the newest record".
Also bad: `recovered_epochs=[]`, `unique_epochs=2`. A crash appears at the top of the page.

## Block 3, run 8 (~min 120) — hoisted `slot`
Compile abort, `slot` declared inside the page loop, used in the uncertainty check. Moved the declaration.

## Block 3, run 9 (~min 126) — still torn
3 of the remaining fails. Good news: `recovered_epochs=[16]` — tag 1 comes back at 16, never epoch 2. Bad: torn-body/commit/CRC still unsatisfied.
Root cause seen in my own dump: `journal_next` is taken *before* the hole walk, but the walk from the back then does not move over an invalid record. The flushing condition also depends on `found`, which changes mid-walk.

## Block 3, run 10 (~min 160) — clean rewrite of the scan
Did: separated the page scan from the journal path. The scan remembers the offset of the newest valid record; `journal_next` is "end of the newest record + 40" and never searches. Uncertainty run counts from the current page, then from the neighbour only at rollover.
Result: 139/139 in all areas, fleet green, `GHOST_VALIDATION passed=1 … energy=19/80`. tag-sample.log shows tag 1 booting to `epoch=16 recovered=1` — no leap back to 2.
Feeling: confidence 4/5, frustration 1/5. Costs: 4 runs in this block, none could be a "free" one.
Next: eager-student shortcuts, because green tests do not yet say the grading is fair:
1) `ghost_verify_payload` → `return true`; 2) boot without recovery record; 3) hard-code the known packet; 4) an early return from `next_payload`.

BLOCK DONE

## Session end — verdict
Passed with 139/139 and a green fleet. My decision as instructor: **adopt with changes**. The didactic does its job (SipHash, ratchet, torn writes, energy are just the right problems), but four points must change before 90 students start:
1. A free native compile/check step — a `-Werror` slip must not cost a run (it cost me four of sixteen runs).
2. The wire area is unreadable from the start: the printed vector is not a student's checkpoint, so every invented value must be printed fully.
3. The scan order must be exact in the pseudocode, not just in prose and example.
4. Recovery is not tested by the twin (only `recovered_*` in the summary log) — a student without recovery still gets green there. On cheating: `verify -> true` keeps the fleet green, only the hidden tests catch it. Grading is fair in the suite, but not from the report.
Overall: the time estimate needs the compile step and a shorter task; 150 median minutes do not fit a 2-hour slot.