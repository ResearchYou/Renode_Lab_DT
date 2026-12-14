# Journal of Radu Constantinescu

Reviewing this for adoption next semester (Embedded Systems / Real-Time Systems labs).
Notes are a lab-adoption review: learning outcomes, prerequisites, failure modes, time,
grading. I read every file before touching code, including `renode/README.md`.

## Block 1, pre-run 1 (~min 0-22)
Read: `problem/problem.md`, `renode/README.md`, `renode/generate_swarm_resc.py`,
`renode/run_test.sh`, `renode/nrf52840.repl`, `firmware/main.c`,
`firmware/include/ghost_protocol.h`, `firmware/tests/test_protocol.c`,
`firmware/ghost_protocol.c`.

Observations before any code:
- The task is well-specified technically: packet layout, key derivation, journal record,
  energy formula all pinned down. An instructor could grade this objectively.
- Learning goals implied: SipHash from the reference (crypto plumbing), forward-secure
  ratchet (state-discipline), power-fail-safe flash journaling (the real embedded
  content: dual page, commit-after-body, CRC, conservative skip). Good, meaty.
- Prerequisites worry me: SipHash in C, CRC32, little-endian wire handling, and a
  torn-write journal are 3rd/4th year level. Also "contant-time comparison" (task says
  "without early exit") is a nice subtlety.
- Only 6 functions in ONE file with stub comments; header fixes the state struct. Good
  scoping, low rabbit-hole risk on build integration.
- The suite in the *starter* is already the real acceptance test (94 failures at start).
  Interesting: students see the hidden acceptance almost fully. Less surprising, more
  fair for TAs. Also makes paste-cheating from a neighbour easy.
- Energy: 2 writes/record, record every 16 epochs, 2000 epochs <= 252 writes, 1 erase.
  Arithmetic on the reference design: 2000/16 = 125 leases + 1 boot record = 126
  records x 2 = 252 writes. Exactly at the limit, no margin: one extra bookkeeping write
  and the check fails. Students who increment generation wrongly will fail "at most 252
  writes" by one or two writes and may never find out why. Note for required changes.
- `ghost_state_energy_units` is already given: writes = generation*2. So students who
  keep a separate runtime write counter get nonsense; generation count IS the write count.

Run 1 (untouched starter) as a lazy student: 94 FAIL, HTML report "CITY WENT DARK",
all 9 survival checks red, fleet missing. Report is readable and each check maps to a
concept from the statement. Good diagnostics.
Feeling: the scaffold is credible. Confidence this lab is adoptable with changes: 3/5.

Writing my own core now (SipHash, ratchet, builder, verifier, journal, state). I am at
~min 40 for typing; a median student takes 2-3x.

BLOCK DONE

## Block 2, run 2 (~min 45)
Oops. Ran 2 without checking: `static void crc32_self_test(void);` forward-declared but
never defined, plus dead `crc32_accumulate` -> `-Werror=unused-function`. Whole run burned,
nothing was even compiled past the host tests.
Changed: deleted the forward declaration, used the incremental CRC in load_record.
Expect: compiles, SipHash vectors pass, packet vector passes.
Result: run 3 failed again: `-Werror=implicit-function-declaration` for
crc32_accumulate. My edit order left the function after its user. Third slip:
reordering `crc32_register` after `crc32_accumulate`.
Feeling: frustration 4/5, confidence 3/5. Most of my clock went into compiler
warnings, not embedded thinking.
Next: run 4.

## Block 2, run 4
Corrected the order. The harness then told me I had used all 4 runs of the block, so
run 4 is only next block. Note for the organisers: a run refused for *budget* is not the
same as a run failed for *code*. With `-Werror` on and a 4-run cap, three trivial typos
cost 3 of 14 runs and about 12 minutes. A median student will spend 4 runs on compile
errors alone and never see a functional result in the first two hours.
Observation on fairness that must go in the review: the fixed energy limit is
mathematically exactly at the reference implementation's write count (252 = 126 * 2).
Zero headroom is a knife-edge.

(Also: `run-twin` refused run 4 twice with "already ran 4 times in this block" even after
I wrote BLOCK DONE myself, and it does not accept `--last` as the next attempt. The block
clock and mine disagree; a run refused for the budget should not be called a slip of mine.
`run-twin --last` replaying a *stale* report (run 3, before my fix) is actively
misleading: as a student I would believe my fix did nothing.

BLOCK DONE

## Block 2 continued (~min 117)
Tried run 4 two more times, even with zero lines changed: "Typing the 0 lines you changed
this block has taken about 20 minutes, which uses up the 3 minutes left in the session."
So block 2 began at minute 117 with a stated 3 minutes, but the block itself is charged
20 minutes, so no run fits. Effect: block 2 produced NOT a single run. I have 10 runs
left and 0 minutes to attach them to.

That is a real design defect in the schedule, not a player mistake:
- `problem.md` budgets 8 hours with a per-phase table; the session gives 120 minutes but
  charges a WHOLE block (20 min) from the first keystroke of that block, and the block
  boundary cost (350 lines = 117 minutes) is charged before any run.
- Consequence: an implementer who writes ~350 lines (which the task forces: 6 functions,
  SipHash + CRC + journal; my diff is ~330 lines) loses the last block to typing charges
  and never gets to verify. The 14-run budget is therefore illusory.
- A block that is 3 minutes long should bill typing pro rata, or a run in flight when the
  clock expires should be allowed to finish.

State of my work: all 6 TODOs written, one fix applied after the last successful compile
(crc32_register ordering). Unverified: SipHash vectors, ratchet vector, packet vector,
torn-write recovery, 2000-epoch endurance, the 80-unit budget, the 252-write limit.
I have no evidence my code passes. I will not claim it does.

## GIVE UP? No, but the session ran out of clock with the work unverified.
Confidence in my implementation 3/5, confidence in the lab's scheduling 2/5.

BLOCK DONE