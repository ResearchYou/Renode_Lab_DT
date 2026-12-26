# Journal of Darius Stan

## Block 1 (~min 5)
Read the problem and the starter. Skimmed to the packet example and record example; the rest is a lot of hardware words. Tried to fill in the obvious TODO holes: packet bytes, EID/MAC, verify, and the journal loops. C is weird but the starter already has SipHash and CRC so I mostly copy the style.
Run: going to run `check` to see the verdict.
Run: all 113 packet/SipHash checks green! Big win. Journal checks fail because I left the journal code for next block.
Feeling: confidence 3/5, excited the packet vector matched first try.
Next: write the flash journal boot/next code.
## Block 2 (~min 45)
Wrote the journal boot scan, uncertainty skip, lease reserve and next_payload in tight C. Not excited about the ugly one-line style but it fits the block line limit.
Result: forgot the commit word, all records showed commit=missing. Added write of 0xC01117ED and reran. All host tests green and the whole twin passed 11/11, energy 75/80, recovered=1.
Feeling: confidence 5/5, kinda cool sim actually. Done.
BLOCK DONE