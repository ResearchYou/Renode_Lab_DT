# Journal of Ioana Popescu

## Block 1, minute ~0-20
Doing: read problem.md top to bottom once, then the header and ghost_protocol.c section by section. Implemented SipHash-2-4 from the checkpoints (source: problem.md "SipHash checkpoints" and "Cryptographic contract"), the two-lane ratchet (source: problem.md "The cryptographic contract", input 0x52 || next_epoch_le32 || lane), and the v3 packet/EID/MAC (source: problem.md "For a packet at epoch e" and the MAC key XOR masks). I tried to also write ghost_verify_payload in the same go, but check told me I typed 58 lines, 8 over the 50-line allowance, so I reverted TODO 4 to the starter stub to bring it to 41 lines.
Expect: SipHash all 64 vectors, epoch-16 key and the worked 28-byte packet pass; verify still fails because I reverted it.
Result: check passed 69/70 in "SipHash and wire contract": SipHash vectors, ratchet, worked packet and EID checks all green. Only "[FAIL] valid v3 payload is accepted" is red (the payload it printed 0df0030100000000070000006b515904... looks like a proper epoch-0, sector-7 packet, so it's just my false stub returning false). Also the flag tamper check "passes" trivially while verify returns false, which I should remember.
Feeling: confidence 4/5, frustration 2/5. SipHash worked first try which was a relief, but the typing limit caught me off guard ("of, chiar nu am vazut limita asta pana sa-mi spuna check").
Next: implement ghost_verify_payload in block 2 (strict header/epoch check + constant-time compare of EID and MAC over bytes 12..27, source: problem.md TODO 4 and "constant-time comparison"), then run check and a twin run.

BLOCK DONE

## Block 2, minute ~33-53
Doing: implemented TODO 4 `ghost_verify_payload` (source: problem.md TODO 4 and "constant-time comparison" and "For a packet at epoch e"). It checks the two company ID bytes, version 3, flags 0 or 0x01, epoch <= 1,000,000, rebuilds the expected packet from the seed with the payload's epoch/sector/flags, then XORs bytes 12..27 into one accumulator with no early return.
Expect: the last failing sample check "valid v3 payload is accepted" goes green and the suite is 70/70.
Result: check passed 70/70, object inspection accepted the file. All sample checks in "SipHash and wire contract" are green now.
Feeling: confidence 4/5, frustration 1/5. It feels good to see failures=0, though I know the sample is not the full graded suite and I still have not tried the actual Renode twin.
Next: run the twin and look at output/report.html and output/tag-sample.log to see whether the swarm survives, then check the tamper/replay behaviour.

BLOCK DONE

## Block 3, minute ~53-73, run 1
Doing: no code changes. Running `run-twin` for the first time because the problem.md schedule says use the full simulation after the sample suite passes (source: problem.md "Test locally" / "Expected schedule").
Expect: firmware builds for the nRF52840, tags advertise, gateways accept real tags, refuse the clone and the replay, and the checks pass. Worst case it reveals something the native sample does not test.
Result: run passed! Host suite 113/113 (including all 28 one-byte tamper cases, re-signed wrong company/version/EID, unreasonable epoch, and seed-absence checks). Gateways rejected the clone (rogues=57) and the replay (replays=27, reason=replay), all 6 tags were seen and rotated, simulation reached 8 s. Report: 8/8 checks, task progress 5/5, GHOST_VALIDATION passed=1 ... verdict=pass, "GHOSTTAG FLEET SURVIVED THE APOCALYPSE". Energy 4/80.
Feeling: confidence 5/5, frustration 1/5. Very relieved — I was sure the Renode run would find some hidden problem, but it worked on the first twin run. I'm glad I did the sample checks first.
Next: nothing left to fix at level 1; done. I can answer the exam questions about SipHash, the ratchet, EID/MAC domain separation and constant-time verification.

BLOCK DONE

