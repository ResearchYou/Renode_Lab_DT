# Journal of Elena Vasilescu

## Block 1 (~min 0-12)
Reading the problem. The layout is a message table and that is what I go to first:
28 bytes fixed, header 0..11, EID 12..19, MAC 20..27. I copy the layout into my notes so
I do not mis-index. The crypto is new to me (SipHash) but it is just a state machine over
64-bit words and every vector is little-endian, so it is guessable from the C contract:
k0 = bytes 0..7, k1 = 8..15, v0 = k0^0x736f6d6570736575, v1 = k1^0x646f72616e646f6d,
v2 = k0^0x6c7967656e657261, v3 = k1^0x7465646279746573, then blocks, final length byte in
the top byte of the last word, and v2 ^= 0xff after the tail. Two SipRound per message word,
four in the finalization (that is the "2-4").

Wire sketch (28 bytes):
```
0..1  F00D  LE  company
2     03        version
3     flags
4..7  epoch LE
8..11 sector LE
12..19 EID (SipHash, domain 0x45)
20..27 MAC over 0..19 (key = epoch key with byte0^4d,7^41,8^43,15^a7)
```
The build flags scare me a little: -Wall -Wextra -Werror, no unused static function, no use
before declaration. So everything static helper must be used. Fine.

I start with TODO 1 only, nothing else, and run the sample tests.

## Block 1, run 1 (~min 12)
Doing: SipHash-2-4 (source: problem.md "Cryptographic contract" + known SipHash
constants from the vector table), ratchet with domain 0x52, packet with domain 0x45,
early-exit-free compare, then the two-page journal with CRC32 and a separate commit
write.
Expect: crypto green; journal still shaky.
Result: all 64 SipHash vectors and all 28 packet/tamper checks pass on the first twin.
Journal: 12 contract failures. "expected 3 got 19" tells me my first emit skips the
lease; "fixture fills the first journal page exactly expected 102 got 53" tells me I
write twice as many records as needed.
Feeling: confidence 3/5, frustration 3/5. The CRC/journal part is not hardware, it is
bookkeeping, and I am guessing the off-by-one instead of reasoning.
Next: emit the current epoch first and only then advance; record `state->epoch`
itself as the resume epoch so every record is 16 epochs ahead of its own key.

## Block 1, runs 2-4 (~min 33)
Doing: reworked the tenant bookkeeping so a record always says `epoch + 16` (source:
problem.md "Worked example": record 1 holds resume 16), renewal fires on the last epoch
of the lease, and a hole after the newest record skips two leases (+32).
Expect: wear checks stay green, RAM advance goes 0,1,2,3.
Result: the fixture (102 slots) and both 2000-epoch checks now pass, and torn-commit
handling is green. But "RAM advances" still says expected 3 got 35 - the epoch jumps a
whole lease on every call, so the renewal fires on every payload without the RAM index
moving as I think. Boot of a fresh journal cannot be right either, because "fresh boot
reserves without claiming recovery" still fails.
Feeling: confidence 2/5, frustration 4/5. This is pure bookkeeping, not hardware, and
I have burned 4 runs on it. I know the contract worked example by heart now, so the bug
is a state variable lying to me.
Next: printf the boot decision (chosen / hole / next_slot / epoch / lease_end) and read
the values instead of guessing (debug printf is already in).

## Block 2, runs 5-8 (~min 480)
Doing: added the boot printf and read the values. Every boot reported chosen=1 hole=1
with ridiculous resume epochs (22017, 3804442327) even on a blank journal. Root cause:
my page scan filled the record struct only for *valid* slots, so `records[chosen]` was
uninitialized stack garbage on a fresh boot. Rewrote it to classify into a temp and
return the count of valid records (source: the printed junk epochs).
Result: fresh boot, durable 0..15 lease, RAM advance and all three 2000-epoch checks now
pass. But every boot now says chosen=-1, so no record is ever recognised on reboot -
my CRC/commit validation must reject the record that reserve just wrote. Writes print
correctly (magic, gen, resume) and the byte layout of encode and classify are identical
offset by offset, so I do not see it by eye. SCAN/CLS prints are in, but the run log got
truncated before them and one pipe attempt failed (terminal refused the pipe).
Feeling: confidence 2/5, frustration 5/5. This is pure bookkeeping, no hardware, and I
am running out of runs.
Next: read the SCAN/CLS lines for kind and the first four bytes of slot 0 on the second
boot; the flash write probably does not keep what I encoded because reserve writes the
body and then the commit from the same buffer while the test's writer returns -1 on a
short write.