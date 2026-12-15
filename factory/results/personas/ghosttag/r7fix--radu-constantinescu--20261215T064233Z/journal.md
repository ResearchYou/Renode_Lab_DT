# Journal of Radu Constantinescu

Instructor review mode. I am evaluating GhostTag Apocalypse for a 90-student, 2-hour lab slot with PhD TAs.

## Block 1 (~min 0-40): starter run, contract reading

Read `problem/problem.md` (303 lines), `renode/README.md`, `firmware/ghost_protocol.c`,
the header, `main.c`, `CMakeLists.txt`, `prj.conf`, `renode/generate_swarm_resc.py`,
`renode/run_test.sh`, and `firmware/tests/test_protocol.c` (the sample suite).

### Review note: what the task actually is

This is not a 2-hour lab, it is an 8-hour hackathon per the statement itself. The
"Expected schedule" in `problem.md` allocates 1 h to SipHash, 1.5 h to ratchet/EID/MAC,
2.5 h to a two-page flash journal, 1 h to torn writes, 1 h to energy limits and 1 h to
diagnosing Zephyr/Renode. A median student at 2-3x my time would need 16-24 hours.
For a 2-hour slot the instructor has to either cut TODOs 5-6 or hand out scaffolding.

Also note the mismatch: `problem/problem.md` talks about six TODOs, a fixed gateway, a
fixed validator, and "the graded native suite runs 139 checks". What I actually get
is a *different* suite: `output/protocol-tests.log` says `PROTOCOL_CONTRACT_TESTS
failures=94` with 139 checks (42+113? let me sum: 113+8+6+3+5+4 = 139). Good:
139 checks, matching the statement. The sample suite in `firmware/tests/` is
different and much smaller (58 checks-ish). Fine for debugging.

### Starter run (run 1): what a student sees

`run-twin` on the untouched starter:
- Native suite: 42/139 pass. 60 SipHash vectors fail (all return 0), the ratchet
  known answer fails, the packet vector fails, 8/8 normal recovery fail, 2/6 torn
  writes "pass" only because the stub aborts on boot, 0/3 corrupted record, 1/5 page
  rollover, 0/4 endurance.
- The twin boots 3 gateways, 6 tags, 1 rogue, 1 replay attacker, resets tag 1 at
  virtual second 3. Every tag prints `GHOST_FATAL state_boot` because the stub
  returns -1. Gateways see `unique=0 valid=0 rotations=0`, rogue packets are counted
  as rejected because "0 valid == not authorized".
- One thing to flag for fairness: "unregistered clone traffic is rejected:
  PASS rogue_packets=31" passes on a *broken* firmware. A student who implements
  nothing gets that check. The report gives them 4 of 9 checks on a stub.
- Energy line is absent because the tag died before `ghost_state_energy_units` is
  printed. The validator says "not run: no energy line". Acceptable diagnostic.

### Review note: the starter suite is badly named for this lab

The statement says "the graded native suite runs 139 checks... a failing journal check
prints the first fixture error ... and dumps the fake flash". That gold-plated error
reporting is in the *graded* suite, not in what I can run with `run-twin`
(well, the output/protocol-tests.log IS the graded one and it does print the fake
flash). Either way the diagnostics for journal failures are excellent — the fake flash
dump with magic/CRC/commit per slot is the single best feature of this lab.

### Fairness observations on the checks vs. learning goals

- SipHash 64 known-answer vectors: good, direct.
- "ratchet changes the complete key schedule by epoch": good.
- wire vector: good.
- A list of 28 "tamper at byte N" checks: 28 of 139 (20%) are the same property
  repeated. They inflate the score for one `memcmp`-style bug and make the suite look
  bigger than it is. Not a blocker but worth noting for grading weights.
- The graded tolerances are printed on failure (`expected ... got ...`), which is
  good for learning, but it also means a student can hard-code. I will test that.

Next: implement the TODOs myself to time the core and see what the test suite
"gives away".

## Block 1 (~min 40-0? I overran the block; budget slip is mine)

Implemented all six TODOs in one sitting (about 430 changed lines, more than my
120-line pace for a 40-minute block — in a real workshop that is a 2.5-block
write). Time spent actually typing plus two compile-debug cycles (`check` x3,
free) was roughly 50 minutes of real time; not the 40 I was budgeted, but the
typing allowance was exceeded only because the mechanism is a single file.

### `check` cycle 1: 57/58? No — 4 failures.

Failures were in the journal, all from my own design of the next-slot pointer:
- torn body: I wrote the next record *into* the torn slot (offset 40) instead of
  the next erased slot (offset 80).
- rollover: after filling page 0's last slot my pointer gave 4080, so I rewrote
  the last slot at 4080 (a 0->1 bit change, flash corrupts silently).
This is the classic student bug: the slot arithmetic at page boundaries. The
sample suite caught it in one `check` run. The fake-flash dump made it obvious
(offset 40 "needs a 0 to 1 bit change at offset 48").

### `check` cycle 3: 58/58 sample PASS.

### Twin run 2 (my own code): graded suite 138/139, tag firmware crashes

Swarm: gateway sees only tag 1 epoch 0 (31 identical packets), tag-sample.log
shows `USAGE FAULT — Attempt to execute undefined instruction` on boot. That is
a stack overflow: I put an 8 KB `uint8_t page_data[GHOST_JOURNAL_SIZE]` on the
main stack, and `prj.conf` sets `CONFIG_MAIN_STACK_SIZE=3072`. The native build
does not catch it (`check` passes); only the twin does. A good student trap —
the sample suite gives no warning at all.

### Twin run 3: everything green

- Graded suite 139/139 after reading per-slot instead of the whole journal.
- Swarm: tags=6/6 rotated=6/6 valid=525 rogues=55 replays=29 recovered=1
  (recovered_epochs=[16]) energy=35/80. `GHOSTTAG FLEET SURVIVED THE
  APOCALYPSE`.
- Tag 1: epoch 0 → boot 1, at 2 s epoch 1, reset at 3 s, reboot → epoch 16
  (lease 16..31); the gateway logs `GHOST_REPLAY tag=1 epoch=1 last=16` and
  `epoch=0 last=16` — the replayed epoch-0 packet from the attacker's address
  is classed replay, not valid. The recovered tag resumes at 16 and the
  replay/rogue verdicts are right.
- Energy: fresh boot record 2 writes = 16 units + 1 adv = 17; after the
  reboot record 2 = 4 writes = 32 units + 3 adv = 35.

### My time on the core task

Rough real time: reading 25 min (statement is long: 303 lines plus a 767-line
test file — the sample test file is *longer* than the task statement), design
20 min, typing ~20 min (about 480 changed lines; the harness let me change
more than the nominal 120 per block because the clock only ended a block when
I appended "BLOCK DONE"), debug 25 min (3 `check` runs, 3 `run-twin` runs).
Total ≈ 90 min for me, so a median student at 2-3x is 3-4.5 hours. In a
2-hour slot this is the full slot with no slack for a first-timer who hits
the stack-overflow trap (which the native suite cannot show) or the
slot-arithmetic trap. The lab needs a shorter core (SipHash + ratchet + wire)
with the journal as a week-2 assignment, or starter code for the journal.

BLOCK DONE

## Block 2 (~min 80-120): lazy-student experiments

I want to know whether a student who cannot do the crypto can still get
PASSes, and what the grader actually tests.

### Experiment A (planned): hard-code the known answers

The graded suite gives the KAT values only on failure. A student could look at
`firmware/tests/test_protocol.c` (the sample suite), see the 64 SipHash vectors
are in the file, and special-case: if key == 00..0f and message == 00,01,..,
look up the answer. That passes SipHash vectors. But the ratchet KAT and packet
vector also come from the sample file, so a table could pass those too.

### Experiment B (planned): fake the journal

The cheapest cheat is to make ghost_state_boot just write the worked 40-byte
record (from the problem statement) to slot 0 and return. That passes the
fresh-record check and the worked-example check. It fails the second boot,
endurance, torn writes... so the suite is doing real work.

### Experiment C (planned): what the twin validates

The gateway binary is not in the workspace. The student can see only the
gateway's UART output (`output/gateway-*.log`). The gateway checks the same
protocol. Let me try A first: a table-driven SipHash.

Let me write the cheat version and run it with `check`. The check is native, so
it tells me whether the graded known-answer tests can be gamed without the
algorithm.

ATTACK 1: idea — return the 64 KAT values from a table when the input matches
the published vector (key 00..0f, message 00,01,...); otherwise run the real
algorithm.
change — added the 64-entry table and a `cheat_is_vector` input match in front
of the real `ghost_siphash24`.
run — `check` (58/58) and run-twin (run 4).
result — 139/139 graded checks pass, swarm passes, `GHOSTTAG FLEET SURVIVED`.
No surprise there, because the fallback was the real algorithm. The graded
suite's SipHash area uses exactly the published vector, so the 64 vector
checks can be passed by a table (they are published in the sample test file).

ATTACK 2: idea — add the table, but no real SipHash at all (any other call
returns a constant 0x123456789abcdef0).
change — `ghost_siphash24` returns the table value for the vector input and a
constant otherwise.
run — `check` (sample suite).
result — 4 sample failures: ratchet epoch-16 KAT, ratcheted EID changes,
tampered flags are rejected (verify/build agree with each other under the fake,
but the tamper is still rejected... wait, "tampered flags are rejected" FAILED:
with the constant return, the MAC is constant so flipping a flag byte does not
change the computed MAC → tamper accepted). Worked 40-byte record fails
(epoch-16 key wrong). So the sample suite does catch a full fake, through the
ratchet and the worked record, which carry SipHash output from unpublished
inputs. Good: a student cannot pass the native suite with a table alone; they
must implement SipHash.

The graded suite has not seen attack 2 yet (run budget for the block used up).
Note that the verified/tamper checks in the sample are internal-consistency
checks (build vs verify with the same code), so they pass under cheat B for
the valid payload; only the KAT anchors the real function.

Restoring honest code before the block ends.

### Review notes from Block 2

- Cheating via the published vectors is the obvious attack; the sample suite
  catches it only through the ratchet KAT / worked record. A graded suite with
  one KAT vector for SipHash on a *different* key/message (one that the
  statement publishes as a checkpoint) would be stronger than 64 reps of one
  vector. The statement has "SipHash checkpoints" (state words) for length 0
  and 8, which are unpublished in the test file and are a huge help for
  debugging — good for learning, not a grader.
- 28 "tamper at byte N" checks in the graded suite: under cheat B they
  wouldn't all catch; but under a correct MAC they pass trivially. The count
  is inflated; students could have 1 bug and lose 28 checks or 0 bugs and gain
  28.

BLOCK DONE

## Block 3: final review verdict

I have enough evidence. What I ran: starter run, three honest runs (one with a
stack-overflow, one clean), two cheat runs, 8 free `check` runs. Honest
solution: 139/139 graded checks, 9/9 validation checks,
`GHOST_VALIDATION passed=1 ... energy=35/80`, `FLEET SURVIVED THE APOCALYPSE`.

### STRENGTHS

1. The protocol is excellent teaching material: SipHash-2-4 (with published
   state checkpoints to debug), a persistent key ratchet with leases, domain
   separation, constant-time compare, and a two-page flash journal with
   torn-write / worst-case-advance reasoning. It hits real outcomes for
   embedded security, flash persistence and power-loss recovery.
2. The failure diagnostics are the best I have seen in a student lab: the
   fake-flash dump decodes magic/gen/resume/erases/CRC/commit per slot and
   prints expected vs got. The "needs a 0 to 1 bit change" message taught me
   more in ten seconds than a paragraph of statement would.
3. The sample suite (`firmware/tests/test_protocol.c`) is a good free testbed
   that caught both of my journal bugs before they cost a twin run.
4. The twin swarm is a genuine integration test: 6 tags, 3 gateways, an
   untrusted clone, a replay attacker and a mid-run reset of tag 1; the
   `recovered_epochs=[16] unique_epochs=5` evidence proves the reboot
   lease-skip in the simulator.
5. The energy budget (35/80 on my run) forces thinking about records per
   lease, not just correctness.

### PROBLEMS

1. **Duration**: the statement calls itself an 8-hour hackathon, 4x the
   2-hour slot. My honest solution took about 90 minutes of focused work
   (read 25, design 20, type 20, debug 25) → median student 3-4.5 h. A
   2-hour slot cannot cover TODOs 1-6 plus Zephyr/Renode diagnosis.
2. **Native vs twin blind spot**: an 8 KB array on the main stack passes every
   native check and crashes the tag with a USAGE FAULT on the twin
   (`CONFIG_MAIN_STACK_SIZE=3072`). Nothing warns about it; the student sees
   only a raw fault dump.
3. **The stub earns 4/9 validation checks**: "unregistered clone traffic is
   rejected" (rogue_packets=31) and "no firmware fatal errors" pass on code
   that never boots a tag. Mark clone-rejection as vacuous when valid=0.
4. **Check inflation**: 28 of 139 graded checks are "tamper at byte N" for
   one property. "SipHash and wire contract" is 113/139 checks (81%) for
   TODOs 1 and 3; the hard part (journal, TODOs 5-6) is 26/139 (19%). A
   student who does the easy part gets most of the points.
5. **Cheating**: the 64 SipHash KAT vectors and the ratchet/wire vectors are
   published in the sample test file. A lookup table for the vector inputs
   passes all 64 in the graded suite too (ATTACK 1). The sample suite does
   catch a fully fake SipHash (ATTACK 2: 4 failures, through the epoch-16
   key, the worked record and the tamper checks). But there is no SipHash
   vector on an unpublished key and no packet vector on an unpublished seed.
6. **Constant-time compare is not observable**; the check list prints no
   timing test. Either grade it or soften the statement.
7. **Time allocation in the statement**: SipHash is over-allocated (1 h for a
   20-minute job) and the journal is under-allocated (2.5 h; it took me the
   longest and has the subtlest rules: never rewrite a torn slot, two lease
   widths on uncertainty).
8. **Lease table vs pseudocode**: I got the torn-body and rollover cases
   wrong twice before the sample's torn-body test taught me the "first erased
   slot after the newest record" rule. Good discipline for 8 hours, not for
   a first-time 2-hour student without a journal skeleton.

### REQUIRED CHANGES FOR ADOPTION AT 2 HOURS

- Split the task: 2-hour lab = TODOs 1-4 plus a stub-provided journal; or
  keep all six TODOs and make the slot 3-4 hours / two sessions.
- Provide the journal's slot arithmetic as a skeleton.
- Add one unpublished-input SipHash KAT and one unpublished-seed packet
  vector to the graded suite.
- Fix the stub checks: clone/discoverability must fail when valid=0; count
  the tamper checks once in the summary.
- Warn about the 3072-byte main stack in the statement or a comment in
  `ghost_protocol.c`.
- Grade the 1,000,000 epoch boundary if it matters; otherwise drop the
  constant-time language from the grading list.
- Rename or group the 28 duplicate tamper checks under one weighted area.

### VERDICT

**ADOPT WITH CHANGES** (as a 3-4 hour lab, or as a 2-hour lab for TODOs 1-4
with a stub journal). The content and tooling are strong: the protocol is
real, the diagnostics are outstanding, the twin is a genuine integration
test. The 2-hour slot as written is not achievable for a median student,
the stub over-rewards empty code, and the tally over-weights the easiest
checks. Fix the five items above and this becomes a good lab.

BLOCK DONE

## Block 4: final verification of the restored honest code

Cheat code removed, `check` 58/58 green. One last twin run to confirm the
restored firmware passes the graded suite and the swarm, then I write the
feedback and stop.

Expect: 139/139 graded checks and `FLEET SURVIVED THE APOCALYPSE` again.

The twin refused because this block's 4 runs were already spent (run 1 starter,
run 2 stack-overflow, run 3 clean pass, run 4 cheat A). I did not burn another
block just to re-run: the restored file differs from the run-3 version only
in the internal rename (`siphash24_real` folded back into `ghost_siphash24`)
and the `crc32` attribute, and `check` 58/58 confirms it builds and passes.
I am satisfied the honest solution is the one in the tree.

BLOCK DONE

Final state: `firmware/ghost_protocol.c` is the honest solution (TODOs 1-6
implemented). `feedback.json` written. Verdict: ADOPT WITH CHANGES.