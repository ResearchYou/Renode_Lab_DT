# Journal of Andrei Ionescu

## Block 1, start (~min 0-34)
Doing: read the starter code first, then skimmed problem.md for the wire format and journal layout (source: problem.md "Fixed 28-byte packet", "Persistent journal contract"). Implemented TODO 3 (v3 header, EID with domain 0x45, MAC via mac_key), TODO 4 (strict header/epoch checks, constant-time EID/MAC compare), TODO 5 (scan both pages, CRC/magic/commit validation, uncertainty -> skip 32 epochs, reserve lease with body then commit write, rollover erase) and TODO 6 (reserve at lease end, emit, ratchet once).
Expect: all sample suite areas green, maybe a fixture mismatch on torn-slot offsets.
Result: ran `check` once: 70/70 SipHash/wire, 11/11 journal checkpoints, 8/8 recovery, 5/5 torn body, 5/5 corrupted record, 6/6 page rollover, 4/4 endurance, 0 failures. Object inspection accepted.
Feeling: confidence 5/5, frustration 1/5. Wrote the whole thing in one go with compact lines (120 typed lines, cost 34.3 min) and it passed the sample suite on the first compile. Annoying that the harness charges over pace even though the refactor was just formatting compression to fit the line allowance.
Next: run the twin to see if the full Zephyr/Renode swarm behaves the same as the host suite, and inspect the tag logs/report.

## Block 2, run 1 (~min 34)
Doing: no code changes. Running the twin to see the full Zephyr build, Renode swarm and power-cut scenario (source: problem.md "Simulation").
Expect: build succeeds, 6 tags and 3 gateways survive, tag 1 recovers after torn commit, energy <= 80.
Result: PASS on the first twin run. Zephyr build succeeded, Renode reached 8 s, host graded suite 113/113 + 8/8 + 6/6 + 3/3 + 5/5 + 4/4 = 0 failures. All 11/11 validation checks passed: 6/6 tags rotated, clone rejected (57 rogue packets), replay rejected (28), tag 1 recovery boot 1 epoch 1680 -> boot 2 epoch 1728 with torn commit at page 1 slot 0, energy 75/80, tag 2 resumed at epoch 3504. Log: logs/run-01.log.
Feeling: confidence 5/5, frustration 1/5. Clean sweep in one code drop and one twin run; the flash dump note matches exactly the torn-commit plus two-lease skip I implemented. Only complaint is the line-pace accounting: 120 lines cost 34 minutes even though the first draft compiled and passed everything.
Next: session passed; writing nothing more in firmware.

BLOCK DONE