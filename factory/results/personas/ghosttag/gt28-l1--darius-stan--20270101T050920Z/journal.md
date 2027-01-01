# Journal of Darius Stan

## Block 1, min 0
Doing: read problem.md mostly the examples and TODO list. It's a crypto thing, SipHash. Never wrote C like this but Python logic should port. Starting with TODO 1, the hash. Source: problem.md "Cryptographic contract" and header.
Expect: check still fails but maybe fewer errors.
Feeling: confidence 2/5, tired already.

## Block 1, check 1 (~min 30)
Doing: wrote SipHash-2-4 with the macro from the checkpoints in problem.md. It compiled at first try.
Expect: maybe half the hash vectors pass.
Result: all 64 SipHash vectors PASS! Ratchet still fails (got wrong key), packet and verify still red.
Feeling: confidence 3/5, actually surprised it worked. Next: the ratchet two-lane thing.

## Block 2, check 1 (~min 51)
Doing: wrote ratchet_step (two lanes, 0x52) and build_with_epoch_key (EID domain 0x45, MAC key xor mask). Source: problem.md "Cryptographic contract".
Expect: ratchet and packet vectors go green.
Result: ratchet PASS, packet PASS, EID rotation PASS. Only "valid v3 payload is accepted" red, because verify is still a stub returning false.
Feeling: confidence 4/5, this is going faster than expected. Next: TODO 4 verify, constant-time compare.

## Block 3, check 1 (~min 72)
Doing: implemented ghost_verify_payload: header checks, flags 0/1, epoch <= 1000000, rebuild expected packet and XOR all 16 EID+MAC bytes with no early exit.
Expect: all sample checks green.
Result: 70/70 PASS, check exit 0. Time to run the twin.
Feeling: confidence 4/5. Now the hardware part, let's submit.
## Block 3, twin 1 (~min 74)
Doing: run-twin on the passing native build.
Expect: hopefully the full swarm survives.
Result: 8/8 PASS! All tags seen, rotations OK, clone and replay rejected, 113/113 native. "GHOSTTAG FLEET SURVIVED THE APOCALYPSE".
Feeling: confidence 5/5, pretty pleased. Honestly less scary than expected for C.
BLOCK DONE

