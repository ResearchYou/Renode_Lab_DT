# Journal of Ioana Popescu

## Block 1, check 1 (~min 8)
Read problem.md top to bottom and ghost_protocol.c / header. The wire contract sections are clear. Implemented SipHash-2-4 and the ratchet as written in problem.md "Cryptographic contract".
Expect: SipHash 64 vectors and epoch-16 known answer pass; wire packet still fails because TODO 3/4 not done.
Feeling: confidence 3/5, frustration 2/5. SipHash has many small details, I am not sure about the final block with length<<56.
Next: run check and read the first failure.

## Block 1, check 1 result (~min 29)
Result: SipHash all 64 vectors PASS and epoch-16 ratchet PASS on the first try. Packet is zeros in EID/MAC as expected, TODO 3 and 4 remain.
Feeling: confidence 4/5, frustration 1/5. Typing 37 lines pushed this block to 29.6 min, so I will slow down in the next block.
Next: implement build_with_epoch_key and ghost_verify_payload.

## Block 2, check 2 (~min 23)
Doing: filled in build_with_epoch_key (EID with 0x45, MAC key with XOR masks 0x4d/0x41/0x43/0xa7, MAC over bytes 0..19) and ghost_verify_payload (header, flags 0 or 1, epoch <= 1,000,000, then constant-time compare all 16 protected bytes with one accumulated XOR).
Result: sample suite 70/70, check passes.
Feeling: confidence 4/5, frustration 1/5. Nice to see green, but I know the real Renode swarm is the next test.
Next: run the twin with run-twin.

## Block 3, run 1 (~min 55)
Doing: run-twin on the passing native code without changes.
Expect: build succeeds, tags advertise, gateways accept all real tags, reject clone and replay.
Feeling: confidence 3/5, frustration 2/5. I have not seen the Renode output before and the problem says an 8-second sim can fail on timing.
Next: read output/report.html and output/tag-sample.log.

## Block 3, run 1 result (~min 20)
Result: all 8/8 checks passed and validation says passed=1, 6/6 tags, replays=27, rogues=57, energy=4/80. GHOST_VALIDATION and "FLEET SURVIVED THE APOCALYPSE" printed.
Feeling: confidence 5/5, frustration 1/5. I was surprised it passed on the first twin run; the hardest part was trusting my SipHash final block.
Next: session is done, write feedback when asked.

BLOCK DONE