# Journal of Darius Stan

## Block 1, start (~min 0)
OK so first time I see C firmware. Skimmed problem.md looking for examples. It's level 1: TODOs 1-4, state functions already given so no flash/journal stuff yet. Good, "easy part" is SipHash + ratchet + packet + verify.

The file has all four TODOs empty. There's a worked 28-byte packet example I can check against, and SipHash checkpoints. Let me start with SipHash since everything needs it.

Doing: writing ghost_siphash24 from the standard algo in the spec (canonical SipHash-2-4).
Expect: check should show the SipHash vectors pass.
Result: tried `check` but this lab has no quick check, only run-twin. Typed 39 lines already, at my 40-line allowance, so I won't start a run yet.
Feeling: confidence 2/5, frustration 3/5. C syntax is weird but the algorithm looks like Python with bit ops. Annoyed there's no quick compile.
Next: implement ratchet and packet building, then run the twin to see the verdict.

## Block 2, pre-run (~min 69)
Doing: filled in ratchet_step (two lanes, 0x52 domain), build_with_epoch_key (EID 0x45 domain, MAC key xor 0x4d/0x41/0x43/0xa7 and MAC bytes 0..19), and ghost_verify_payload (header checks, epoch <= 1000000, compare 16 bytes with xor diff no early exit).
Expect: first run-twin verdict; maybe SipHash/ratchet pass, packet maybe off. Fingers crossed.
Result: first run-twin, 113/113 contract tests pass, 8/8 checks pass, fleet survived, energy=4/80. All green on first submit, like a Codeforces AC. Nice.
Feeling: confidence 5/5, frustration 1/5. C was less scary than expected, the spec basically gave the algorithm. Still annoyed there was no quick `check` command, had to wait 2 minutes for every verdict.
Next: done, write feedback.

BLOCK DONE