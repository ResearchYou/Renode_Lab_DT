# Journal of Radu Constantinescu

## Block 1, start (~min 0) — instructor review
Sat down to evaluate this for next semester's 90-student lab. Read problem.md, the contract header, the starter, the sample suite, and the Renode README/scripts. Notes so far:
- Task is a crypto + flash-journal firmware exercise: SipHash-2-4, ratchet, EID/MAC, CRC32 journal with leases, torn-write recovery, energy budget. Six TODOs in one file.
- The spec is unusually precise (pseudocode, worked record bytes, checkpoints). Good for fairness, but heavy: a median student will spend a lot of time reading.
- Only ghost_protocol.c editable, object inspection refuses globals/library calls. Sensible anti-cheat.
- Sample suite is 64 SipHash vectors + ratchet + payload + basic journal + endurance + torn/rollover + corrupted. Graded suite 139 checks.
Running the untouched starter now to see the student's first experience.

## Block 1, run 1 (~min 10) — untouched starter, instructor review
Ran `run-twin` untouched. Result: 3/10 points. Native suite fails (68? no, 42/113 SipHash etc.), all tags hit GHOST_FATAL state_boot, 0/6 discoverable.
Adoption notes:
- Untouched starter already passes 3/10 checks: "all observer gateways boot", "unregistered clone traffic is rejected" (vacuous: rogue sends 31 packets, none untrusted? it says rogues=31), "one evidence line of each kind per boot". A student who changes nothing gets 30%. Worth fixing: rogue rejection check should require the fleet to be visible too, or count differently. Evidence-line check passes on a fatal boot.
- The report is readable and names failing areas clearly. Good.
- `check` gave me full sample output and expected/got values; `check firmware` was rejected by argparse despite problem.md documenting `check path/to/firmware` — small doc bug.

## Block 1, check 1 (~min 25) — implemented TODOs 1-4
Did: SipHash-2-4 from the spec/checkpoint table, two-lane ratchet (0x52||epoch_le32||lane), 28-byte packet with EID domain 0x45 and XORed MAC key, strict constant-time verify with epoch <= 1,000,000 and two-byte company ID check.
Expected: all 64 SipHash vectors, ratchet epoch-16 KAT, payload verify/tamper checks green; journal tests still red.
Result: check -> SipHash and wire contract 68/68 PASS on first try; 28 failures all in journal areas. Took me ~15 minutes for TODOs 1-4; a median student with the checkpoint table should take 60-90 min, novices probably 2+ hours.
Feeling: confidence 4/5, energy 4/5. The spec is unusually complete; the SipHash checkpoint table is a gift (maybe too much? but fine for a 2-hour lab, not an exam).
Next block: implement TODO 5/6 journal scan, lease reservation, torn/corrupt recovery, rollover.

BLOCK DONE

## Block 2, check 2 (~min 55) — implemented TODO 5/6 journal
Did: two-page scan stopping at first erased slot, valid = magic + commit + CRC32, highest generation wins; uncertain detection (invalid non-erased slots after newest valid up to first erased, plus slot 0 of other page when newest is last slot); +32 epoch penalty on uncertain; lease reservation every 16 epochs with append at first erased slot, rollover erases other page; write body 36 bytes then commit 4 bytes; constant 2-write record.
Expected: all sample tests green.
Result: PROTOCOL_TESTS failures=0 on first try (all six areas 68/68, 8/8, 4/4, 5/5, 5/5, 6/6).
Notes for review: the spec pseudocode + worked record made this mechanical; a median student could do it in 3-4 h total though — this is an 8-hour hackathon and the schedule is realistic. The subtle part I had to read twice: "uncertain" definition and "when newest record is in last slot, slot 0 of the other page counts".
Now running the full twin to verify the swarm/replay/energy behavior and to inspect the report as a grader would.

## Block 2, run 2 (~min 65) — full twin with my solution
Result: 10/10, GHOST_VALIDATION passed=1 tags=6/6 rotated=6/6 valid=528 rogues=56 replays=29 recovered=1 energy=35/80.
Tag-1 log: boot1 epoch=0 gen=1 recovered=0; after reset boot2 epoch=16 lease_end=32 gen=2 recovered=1. No epoch reuse. Replay attacker captured epoch 0 rejected (replays=29). Gateway evidence shows rotation across epochs 0..18.
Report observations:
- report.html embeds full graded native log (139 checks, all green), gateway evidence is NOT embedded in report (only renode warnings + tag-sample); the condensed gateway evidence was only in terminal output. A student who misses the terminal output can't see gateway evidence from the report. Minor improvement: include gateway logs or validation summary details in report.html.
- Energy 35/80 for the whole run; my formula reported units matches what validator expected, good.
- Untouched-starter 3/10 observation stands.
- Graded native suite adds strong checks (every-byte tamper, re-signed wrong header, unchanged-input verification, torn commit, rollover torn record). Well aligned to learning goals.
Timing: total time from sitting down to 10/10 was roughly 30-40 minutes of my own coding (I'm an expert; median student 2-3x = 1.5-2 h, and the stated 8-hour hackathon is generous but OK for a 2-hour lab slot only if TAs give hints).
Next: try lazy-student shortcuts as promised in the mode: (1) verify always true, (2) energy function always 0, (3) hard-coded fixture/record answers, to see what the grader catches and whether partial credit is fair.

## Block 3, run 3 (~min 85) — lazy shortcut #1: energy always 0
Did: changed ghost_state_energy_units to return 0 always. Expected: energy check green if grader trusts firmware.
Result: 9/10. The validator cross-checks reported units against trusted counters: "[FAIL] flash and advertising energy stays within budget: reported units=0/80 at epoch=0 is below trusted units=17/80 (trusted writes=2 erases=0)". Good, energy honesty is enforced (at least lower bound vs trusted writes/erases; it also enforces <= 80).
Restored the real formula.

## Block 3, run 4 (~min 92) — lazy shortcut #2: print fake evidence lines, fail boot
Did: made ghost_state_boot printf fake GHOST_STATE_READY / GHOST_ENERGY / GHOST_ROTATE lines and return -1. Expected: maybe evidence/energy checks fooled by stdout.
Result: 1/10. Boot fails, and when main.c also prints or reboot happens the fake lines collide: "[FAIL] one evidence line of each kind per boot: evidence line GHOST_STATE_READY printed twice in boot 0". Energy check also rejected on the same duplicate-line parse error. The grader does not just grep for strings; it parses per-boot evidence strictly. Good anti-cheat.
Also noted from output: with boot stub fatal, "unregistered clone traffic" now FAILS (rogue_packets=0) whereas untouched starter passed with rogues=31. So that check is not purely vacuous but passes when any untrusted packet is seen, even if it is just the rogue's own packets. Minor: a student gets 1 free point for the clone check on untouched starter because rogue packets are classified automatically. Recommend requiring valid_packets > 0 or fleet seen before crediting rogue rejection.

## Block 3, run 5 (~min 100) — restored solution re-verified
check: PROTOCOL_TESTS failures=0 (sample 68/68 + all areas).
run-twin: 10/10, GHOST_VALIDATION passed=1 tags=6/6 rotated=6/6 valid=528 rogues=56 replays=29 recovered=1 energy=35/80, final report PASS.

## Final review decision — ADOPT WITH CHANGES
Strengths:
- Clear, self-contained contract: wire format, crypto domain separation, journal record layout, lease rules table, pseudocode, worked record bytes, SipHash checkpoints. Students have everything needed without guessing.
- Learning outcomes map well to checks: crypto (SipHash, ratchet, EID/MAC, constant-time verify), embedded flash semantics (1->0 writes, two-page ping-pong, commit word, torn writes, CRC corruption, lease recovery, 2000-epoch endurance), energy accounting, BLE swarm end-to-end.
- Fast free `check` with expected/got values and flash dumps; object inspection blocks globals/library abuse/inline asm; contract files immutable.
- Graded suite (139 checks) is much stronger than sample: every-byte tamper, re-signed wrong header, torn commit, rollover corruption, endurance write/erase limits. Good fairness and cheating resistance.
- Twin end-to-end validates rotation, clone, replay, power-cut recovery and energy. My honest solution passes 10/10 with wide margin (35/80 units).

Problems / required changes:
1. Untouched starter gets 3/10 (30%) for free: gateway boot, clone rejection (rogue packets counted as rejected even with no valid traffic), evidence-line check passes despite GHOST_FATAL state_boot. Fix: require valid fleet packets or gate credit on non-fatal boot; make clone check fail if rogue_packets==0 or valid_packets==0.
2. problem.md says `check path/to/firmware`; on this platform `check firmware` errors with argparse usage. Fix doc or CLI.
3. report.html does not include gateway logs or the condensed gateway evidence (only renode warnings and tag-sample.log). Add validation.json is embedded (yes) but gateway evidence table would help students see "who was rejected and why".
4. Scope/time: 6 TODOs, 8-hour hackathon. For a 2-hour lab slot with 90 students, median student needs ~2-3h (my expert time ~40 min coding). Split into two labs (crypto+packet in lab 1; journal+twin in lab 2) or provide starter stubs/checkpoints per TODO. Consider reducing sample suite output length (64 vector PASS lines flood terminal) or summarizing passing vectors.
5. Output is very verbose on run-twin (full Zephyr build + 139 test lines); fine for terminal, but students may miss the gateway evidence. Condense.
6. The "rogue" check on starter: also the untouched starter report says "captured authorized traffic is rejected as replay" FAIL, good.
7. Minor: problem.md "You can also pass another directory: check path/to/firmware" — verify on target platform.
8. Suggested TA hint ladder is good (8 topics); for 90 students with PhD TAs, require students to show check output before hint. The SipHash checkpoint table makes crypto almost too guided; acceptable for lab, keep.

Verdict: Adopt with changes (fix free 3/10 starter scoring, fix check path doc, include gateway evidence in report, split into two 2-hour labs or trim to 4 TODOs for one slot).

BLOCK DONE

