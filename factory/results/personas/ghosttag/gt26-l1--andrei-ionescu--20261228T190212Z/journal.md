# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter files first (main.c, ghost_protocol.c, header) then skimmed problem.md. Zephyr/Renode are new to me but the task itself is C crypto: SipHash-2-4, a key ratchet, packet building and verification. Level 1 is TODOs 1-4 only, all in ghost_protocol.c.

## Block 1, check 1 (~min 10)
Doing: implemented all four TODOs in one go: canonical SipHash-2-4 (2 compression rounds, 4 final rounds, length in top byte of last block), two-lane ratchet with 0x52||epoch_le||lane, v3 header + EID (domain 0x45) + MAC with XOR-masked key bytes 0/7/8/15, and verify with constant-time xor over bytes 12..27 plus header/epoch checks. (source: problem.md "Cryptographic contract", "Fixed 28-byte packet").
Expect: sample suite green on SipHash vectors, epoch-16 key and worked packet.
Result: all green first try, 70/70 checks, object inspection accepted. 77 typed lines this block (costs 22 min).
Feeling: confidence 5/5. Nice, crypto is the easy part; the spec was clear enough. Still not a fan of this terminal-only tooling versus CubeIDE.
Next: run the twin to see the swarm/sim.

## Block 1, run 1 (~min 25)
Doing: ran the twin with the same code.
Expect: swarm passes, all 6 tags heard, clone and replay rejected.
Result: 8/8 checks pass, GHOSTTAG FLEET SURVIVED THE APOCALYPSE, passed=1, valid=523 rogues=57 replays=27 energy=4/80. Renode took ~92 s wall for 8 virtual seconds.
Feeling: confidence 5/5, satisfaction 4/5. Solved level 1 on the first run; the spec was almost code-level. Annoyed by the terminal-only workflow and the long Renode build/run, and the "energy=4/80" is trivially low because level 1 keeps nothing in flash — in a real product you would never ship this without persistence.
Next: done at level 1. (No hints used, 1 of 12 runs used.)

BLOCK DONE