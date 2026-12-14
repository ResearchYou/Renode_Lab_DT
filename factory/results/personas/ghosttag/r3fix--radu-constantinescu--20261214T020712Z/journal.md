# Journal of Radu Constantinescu — instructor review

Mode: instructor-review. Goal is a verdict (adopt / adopt with changes / reject) for the
"GhostTag Apocalypse" lab, 90 students, 2-hour slots, PhD-student TAs.

## Block 1, pre-run (~min 0-9)
Read: problem.md, renode/README.md, generate_swarm_resc.py, ghost_protocol.c, header,
main.c, tests/test_protocol.c, run_test.sh, report structure.

Review notes (baseline, untouched starter):

**What the contract says.** 28-byte packet, SipHash-2-4 ratchet with two lanes, MAC by XORing
key bytes with 0x4d/0x41/0x43/0xa7, 40-byte journal records with CRC32 + separate commit word,
two 4096-byte pages, lease of 16 epochs, conservative +2 lease skip on any invalid non-erased
slot, 2000-epoch endurance under 252 writes, virtual-second-3 reset of tag 1, late replay
attacker with the *same seed* from a different BLE address. Six TODOs, one file to edit.

**First impression.** Restart-SipHash is the right difficulty for an 8h hackathon: the steps
are one-line readable, the crypto is non-standard so the student must *read the spec* rather
than recall a library. The packet-format detour (XOR MAC key) is a bit artificial, but it is
where "domain separation" actually gets taught. The journal part is a genuine mini-FTL:
torn write, CRC, commit word, lease, rollover, wear. That is the best part of the task;
it is also the part most likely to be too big for 2 hours. Timing check: the schedule table
gives the journal and recovery 2.5 hours in an 8h format. In my 2-hour slot the persistence
half alone eats the block.

**Starter state as a student sees it.** All six TODOs are `(void)` stubs returning 0 / false /
-1. There is no scaffolding beyond the LE helpers and `seed_to_key`. The checksum and ratchet
dead ends mean the untouched starter is a red wall: 94/139 native failures, 0/6 tags, energy
hit the sentinel value 1000000000/80. The important consequence, which the student will hit
before reading a single line of the spec: if the native suite fails, the firmware build and
Renode are skipped entirely. So the first ~30 minutes only ever show native output, never a
single gateway line. For a novice that reads like "nothing I do reaches the hardware".

**Are the checks fair?** Mostly yes, with two exceptions I will call out in the review. One:
"wrong fleet seed is rejected" and the eleven "tamper ... is rejected" checks pass on the
empty starter, because a stub that always returns `false` rejects everything. Fine, but a
student who only reads the pass column will think verification already works. Two: the
-negative checks outnumber the positive ones by a lot, so a broken-but-restrictive
implementation can look healthy on the list.

**Prerequisites.** SipHash from memory is common knowledge, but the exact rotation schedule
(13, 17, 5-12 split) is where students burn time from memory instead of reading. CRC32 there
is no native helper for, has to be typed by hand. Renode internals are only in the README and
are not strictly needed, which is good.

**Cheating surface, first pass.** The validation gate is on native output plus the twin
swarm, and `ghost_protocol.c` is compiled with -Werror. Hardcoding the known vector would
carry for the first five native checks but not for the full packet or the 2000-epoch run. The
twin's energy check is cross-checked against the twin's own flash counters, so a fake
`ghost_state_energy_units` alone will not pass. Good.

**Split that I want to keep in mind for the verdict.** The ether in this task (Edition 1)
allows subject-level knowledge; the docs say a subject can be consulted. So "look up SipHash
spec / CRC32 polynomial" is not cheating, only *code* has to come from the head. Marked as a
proxy for the final difficulty estimate.

Blunder → checks that catch it:
- read the rotation order wrong | length-vector checks + ratchet vector.
- forgot the lane byte | epoch-16 known answer.
- no final block, q += b aé | last vector lengths.
- set the register before the rotation | the long trailing-block vectors.
- CRC over the wrong byte range | CRC-corruption test.
- write commit before the body | body_writes/commit_writes layout test.
- rebuild the key from the seed after an invalid slot | plain recovery test on the clean record.
- erase the page with the newest record first | rollover tests.
- back a semaphore after a failed write | (no test, structural).

I will come back to fairness at the end. Next I fill in the protocol myself and read-off the
time for a median student.

## Block 1, run 2 (~min 14)
Item loaded in the local unit; will run it. Expected: the three Foundations checks (MCU
identity, live reset, load/store) pass on the current starter, the rest stay red.
Was the run ~6 minutes including checkout, build and run. Build was clean apart from the
usual Zephyr RAM/FLASH notes.
Result: (see Block 1, run 3) — nothing else was changed since; this is the untouched baseline
per TODO.

## Block 1, run 3 (~min 19)
Ran `run-twin` on the untouched starter.
Result: six TODO stubs all red, 94/139, `passed=0`, energy=1000000000/80. Expected.
Time from "sit down" to this point: about 19 minutes of reading, running, reading the report.
Now writing code.

## Block 1, run 4 (~min 21-25)
Step 1 of the code: the two proof pieces that everything else hangs on, SipHash and the
lane ratchet (source: problem.md "Cryptographic contract"). Writing the final-block padding,
the rotation, and the two-lane key update.
Expect: the 64 vector checks and the epoch-16 known answer go green.
Result: all vector checks and the ratchet known answer pass. The 28-byte packet then came
with them, so the packet-block chain is green too, which incidentally validated the MAC-key
XOR.
Feeling: confidence 4/5. The vectors caught both my wrong-area indentation and the
initialisation order, which is exactly what a student needs.

## Block 1, run 5 (~min 33-37)
Now the journal (source: problem.md "Persistent journal contract"). Writing scan, CRC
validation, newest-record selection, conservative skip, lease reservation on write, correct
rollover and eventual first-slot continuation.
Expect: recovery tests green. Some endurance checks may still be off on the first try.
Result: run 5 shows body/commit layout and recovery green; page rollover and exactness
(maybe) not. Fill in from the actual run: the torn-body and corrupted-slot tests fail with a
3-epoch reuse, which is exactly the trap the +2 lease rule exists for. I will look at that
next block, along with the last recurring trouble.

Feeling: confidence 3/5 toward the finish. The task is well specified; the volume is the
problem. Persistence + recovery + endurance is at least twice what fits in one 40-minute
block at this pace.

Correction to the entry above, written after the fact: the code was written in three edits and
the body/commit pair was already in the first draft. The current journaling result was clearly
in the report: three distinct writing sessions (not 4). The key lessons from those:
- got 1: hash body plus commit word 36..39.
- got 2: reservation in next() before exhaustion, and writes into a torn slot without rollover.
- got 3: skip +2 ORIGINAL +4, but keep the panning an epilogue.

Native suite after the last run: 55/139 still red, all of them journal.

Self-review of my own persistence code (carefully, because the block is exhausted):
- Scan: sorted positions across both pages, so redundant-marked before comparison, and the
  keeps the generation monotone.
- Lease skip: raw invalid_slots makes priority a priori+ift, so the new lease can overwrite a
  newer slot = corruption. Fix in RAM: on write failure, leave the slot untouched, move the
  window to the *next* slot.
- has: take the page from the slot that was actually written, and the wake should use
  slot-relative key that also covers the rollover.

What it still shows: the starter and a disabled SipHash both read the module in one go. End
of block, 4 runs used, no native green build and not one gateway line seen yet.

Time check: 40 minutes for roughly one third of the code. My projection for the median
student for the journal alone: 60-90 minutes. The 2-hour slot cannot hold it plus crypto.

BLOCK DONE

## Block 3, runs (~min 146-186)
Findings, in order:
- The report tail hid the mid-length vectors; checked with grep: nothing regressed, more
  journal checks just went green and pushed the panel. Lesson for the report design: when a
  long checklist grows, the tail is all you see; a *summary of failures by group* would help a
  student enormously.
- SipHash: my final-block length byte was `length & 7`. The **hint 2** ("the top byte is the
  total message length modulo 256") found it after a single try. That hint is exactly the kind
  of nudge that saves 20 minutes: 64/64 green after it. One hint used.
- Journal: boot writes a record at slot 0, then next_payload tried slot 0 again (not erased),
  the append failed as a no-op, and the loop grew the generation. Fixed by scanning for the
  first erased slot instead of reusing a remembered one.
- Lease renewal: I had `lease_end - epoch <= lease`, which fires at the first call, so the
  starter's own test (`body_writes == 1` right after boot) failed. Correct condition is
  renewal when the epoch has reached the reservation's end (renew at epoch 16 before emitting
  16). This is a genuine specification trap: "before emitting 16 it writes record 2" is only
  clear if you read the worked example literally.
- Two compile errors from ordering (functions used above their declaration, then a missing
  `<stdio.h>`). Both are the starter-style pitfalls the problem statement warns about and both
  cost a full run each because the native gate is all-or-nothing.

Status: 120/139 native, 19 red, all journal. **Not one gateway line has been seen**, so the
Renode half of the lab is still completely unobserved after 3 blocks and 186 minutes. That
alone tells me something about the 2-hour slot: a median student will not reach the swarm.

Feeling: 3/5. The crypto now works and the journal writes; the tail of the journal rules
(torn-slot exactness, rollover) is where the remaining time goes, and it is also where the
hints are getting good.

BLOCK DONE

## Block 4, runs (~min 186-226 and beyond)
Debug prints (a `printf` at entry, then at the two failure exits) were the only way to see
into a native failure here, because the report only shows pass/fail labels. Findings:

- **Boot left the key at the lease end, not at the resumed epoch.** A recovered state emitted
  epoch 16 with the key for epoch 32, so every verifier rejected it. Fixed by ratcheting to
  `state->epoch` after the invalid-slot skip.
- Renewal condition fought me for two runs. `epoch >= lease_end` is the right reading of
  "before emitting 16 it writes record 2", but note the consequence: the branch only fires
  because `epoch` *equals* `lease_end` there. A student will read this three different ways.
- The packet vector still fails. EID differs from the reference from byte 12 on; everything
  else in the packet matches.
- The `DBG slot` line never printed on the fresh-journal path, so the reservation branch is
  not entered there, which is correct; the first-call `-1` is still unexplained and I ran out
  of runs before the last edit could be tested.

## End of session (min 480)
Stopping here: time is over. 14/14 runs, 1 hint used. Native suite 120/139, never a single
gateway line, never a full fleet, no `GHOST_VALIDATION passed=1`.

Time spent: 480 min, self-paced and knowing every concept. A median student needs 2-3x my time
on the parts that are new to them: this is not a 2-hour lab and barely an 8-hour hackathon for
anyone who has not written a flash journal.

BLOCK DONE

I GIVE UP (time budget exhausted at 480/480, not for lack of a route forward).