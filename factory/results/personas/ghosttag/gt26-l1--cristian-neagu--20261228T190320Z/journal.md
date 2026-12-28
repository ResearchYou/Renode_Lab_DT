# Journal of Cristian Neagu

## Block 1, before check (~min 4)
Skimmed problem.md and ghost_protocol.c. It's a hackathon, I want green checks fast. Implemented SipHash-2-4 from the checkpoint description in problem.md (domain/wire contract) with the standard constants, the two-lane ratchet with 0x52, the EID/MAC packet build with 0x45 and the MAC key masks, and verify with XOR accumulation over EID+MAC (source: problem.md "Cryptographic contract", "Fixed 28-byte packet"). Expected: check should pass the sample suite or at least SipHash vectors.
Feeling: confidence 3/5, tired but focused.
Next: run check.

## Block 1, after check and run 1 (~min 38)
Doing: ran `check`; all sample checks green on the first try. Then ran the twin.
Result: check passed 70/70. Twin passed 8/8 checks, fleet survived, energy 4/80, replays and rogues rejected. No debugging needed.
Feeling: confidence 5/5, smug and ready for pizza. The check loop was fast and the twin report told me the score right at the bottom.
Next: done, unless the harness wants feedback.
BLOCK DONE