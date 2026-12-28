# Journal of Darius Stan

## Block 1 start (~min 0)
Skimmed problem.md for examples, saw the 28-byte packet example and the four TODOs. Ran check: 1/70 green, SipHash all zero. The problem gives checkpoints for SipHash state, and I remember SipHash-2-4 rotations 13,16,32,21 from CP. Starting with TODO 1.

## Block 1, check 2 (~min 35)
Doing: wrote SipHash-2-4 with sipround helper and rotation constants 13/16/32/21.
Result: all 64 vectors PASS, 65/70 total. Used 35 of 40 typed lines.
Feeling: confidence 4/5, good start. C pointers aren't so scary when copied from existing code.
Next: TODO 2 ratchet_step (the two-lane SipHash with 0x52 prefix).

## Block 2, checks 3-4 and run 1 (~min 60)
Doing: implemented ratchet_step (two lanes, 0x52 || epoch || lane) and build_with_epoch_key (EID with 0x45 domain, MAC key XOR masks, MAC over bytes 0..19), then verify with header/epoch checks and constant-time XOR over bytes 12..27.
Result: check 3 had 69/70 (only verify left), check 4 gave 70/70. Ran twin: 8/8 checks PASS, fleet survived, energy 4/80.
Feeling: confidence 5/5. Python brain helped with the logic; the C stuff was mostly copying existing helpers. Took 40 typed lines this block so it cost 40 min. Cool sim, honestly.
Next: nothing left, lab passed.

BLOCK DONE

