# Journal of Elena Vasilescu

## Block 1, start of session (~min 0)
Six TODOs, a 28-byte packet, a 40-byte flash record. This is the closest thing to a
datasheet I am going to get, so I read problem.md top to bottom first (source:
problem.md). I read the tables and the byte maps, not the prose about gateways.
Sector/epoch byte order is little-endian everywhere, same as my register writes.

Packet layout (bytes, from problem.md "Fixed 28-byte packet"):
```
0..1  F0 0D   company id
2     03      version
3     flags
4..7  epoch   (u32 LE)
8..11 sector  (u32 LE)
12..19 EID    (8 bytes, keyed)
20..27 MAC    (8 bytes over 0..19, keyed)
```

Ratchet input: 0x52, next_epoch LE, lane 0|1 (bytes 0..7 / 8..15). EID domain 0x45,
epoch LE, sector LE. MAC key = epoch key with byte0^0x4d, byte7^0x41, byte8^0x43,
byte15^0xa7 (source: problem.md "Cryptographic contract").

Flash: two 4 KiB pages, 102 slots, never erase newest page first, commit word last
(source: problem.md "Persistent journal contract").

Feeling: confidence 3/5, frustration 2/5. I have done register-mapped flash on real
parts; the part that worries me is SipHash, which is just arithmetic I have to get
right from the written algorithm because there is no table.

Next: skeleton + journal scan structs (done, ~30 lines), then SipHash.

## Block 1, check 1 (~min 55)
The skeletons are only a few lines. I decided to keep the flash-part work ahead of the
SipHash work because flash is my home turf, even if the order of the TODOs is the other
way round. Typed ~30 lines so this block is probably charged as 60 minutes.
Expect: compiles, sample tests fail at SipHash.
## Block 1, check 2 (~min 65)
The two unused-function errors stopped the build. Fix was `__attribute__((unused))` on the
two helpers, same as `crc32` already carries (source: the starter's own comment/attr at
`crc32`), because nothing calls them until boot exists.
Result: it compiles. 20 of 21 sample checks fail, which is the expected baseline for stubs.
The sample output is readable and, usefully, it prints the packet bytes and a fixture error
instead of just FAIL.
Feeling: confidence 3/5, frustration 2/5. The "warnings are errors" rule cost me a round
trip over two helpers I know I need. I will declare helpers directly above their first use
from now on so this stops happening.

Next block: `record_valid` -> the corrupt, torn-CRC and torn-commit rejections, then the
two-page scan and boot. SipHash after that.

## Block 2, ~min 45
`record_valid` genuinely cannot be tricked by a torn *commit*: a half-written commit word
`17 11 ff ff` reads 0xFFFF1117, not 0xC01117ED. But a torn *body* is the dangerous one: if
bytes 0..31 are half written, the stored CRC at 32..35 (written later in the same call)
just has not landed yet, so the CRC slot is still all-0xff and the compare fails. Both good.
`main.c`'s journal_write also does the 1->0 check per byte, same as the fake flash.

Wrote `read_slot`, `scan_page` (stops at the first erased slot, keeps highest
generation) and the zeroing head of boot.

Next: the uncertain-slot rule and the lease reserve. Note to self: generation in a record
is the *new* generation, so after recovering generation G the next record must be G+1.

## Block 2, check 3 (~min 75)
Wrote the rest: `scan_uncertain` (only after the newest record, to its page's first erased
slot; both pages from slot 0 when nothing was found; the last-slot-crosses-to-the-other-page
case), `append_record` (next slot, erase the *other* page only when the newest page is full,
body first then commit) and `reserve_lease` (+16 ratchet steps, apply state only after both
writes returned 0), and boot: zero, copy, scan both pages, recover, +32 and recovered=true
if uncertain, reserve.

Type check that bit me: `((uint8_t)~current) & source[i]`.
Expect: compiles; recovery and torn-record checks should now be exercised.
Feeling: confidence 3/5, friction 2/5 — ~75 lines is more than the block's 40, so this
block will be charged long.
Next: `check`.

## Block 2, check 3 result (~min 80)
Result: compiles. Recovery went from 0/7 to 4/7 — fresh lease, resume=16 at bytes 8..11,
clean reboot recovery and the energy line all green. The journal dump shows exactly one
slot, `gen=1 resume=16 crc=ok commit=ok`. So the scan and the write order are behaving.
Everything else still fails because `next_payload` is still a stub returning -1.
Feeling: confidence 4/5, frustration 1/5. This is the part of the job I am good at.
## Block 3, check 4 (~min 230)
SipHash-2-4 straight from the algorithm as I know it (source: problem.md "TODO 1", stepped
rotations and finalisation form): init from the key, full 8-byte little-endian words with
two rounds each, remainder in the top bytes of `b` with the length in the high byte, two
rounds, then the 0xff finalisation with four rounds and the xor fold. Vectors cover
lengths 0..7 exactly, so the partial-block path is what they test.
Expect: 8/8 vectors green. The epoch-16 ratchet answer too, since it hits the 6-byte path.
Feeling: confidence 3/5. It is a fixed arithmetic function, but one swapped rotation and
the whole ratchet is wrong in a way that looks like a key problem.
## Block 3, checks 4-6 (~min 260)
Six checks burned on SipHash and it is still red. Data I collected:
- empty message gives `2228ddce870c3f3f`, correct is `726fdb47dd0e0e31`;
- key halves read correctly (`k0=0706050403020100 k1=0f0e0d0c0b0a0908`);
- round 0 output is `69dcf014...`, but the reference round 0 from the same start state
  must be `a129ca61...`.

Hand-worked step 1 (`v0+=v1`, `v3^=v0`, rotl32) agrees with the reference, so the *steps*
are right and the *state* feeding them is not. Hint 2's final-block description also
matches what I wrote, so the bug is not the tail.

Diagnosis: the `SipRound` macro takes `v0..v3` as parameters and `SIP_ROTL` reassigns them
inside; with nested macro expansion the order of evaluation against the surrounding block
is not what I read off the algorithm. Replaced the macro with a plain function
`sip_round(uint64_t *v0, ...)` so every statement is sequenced for certain. That is also
the form I would trust on a real project.
Feeling: confidence 2/5, frustration 4/5. Nine reds after two code changes to a function I
copied phrase by phrase. C-level macro habits is exactly what the brief says I am weak at.
Not a build error, so the 30-minute give-up rule is not triggered.
Next block: one `check` to see if `sip_round` fixed it; if yes, straight on to the ratchet.

## Block 4, checks 10-15 (~min 350)
Six more checks. `sip_round` as a function did not change the wrong values, so the macro was
innocent. What I learned by hand-comparing the reference step by step:
- the reference's first step is `a += b` → `d7dededcd76400e2` from the *unkeyed* constants,
  which is the `v0 + v1` of `736f6d6570736575` and `646f72616e646f6d`;
- the reference's second step does `d ^= a` (i.e. `v3 ^= v0`), so the two half-rounds are
  `(v0,v1,v2,v3)` with shifts 17/21 and `(v2,v3,v0,v1)` with shifts 13/16, nine steps each;
- my original round rotated `v3` instead of `v0` and mixed in the wrong order.

Rewrote it as `sip_half_round(a,b,c,d,shift_b,shift_c)` + `sip_round` calling it twice with
the correct argument order and the 32/21 and 13/16 placements. Pre-final values moved, still
not the reference.
Feeling: confidence 2/5, frustration 5/5. Six runs and three rewrites on one function, and I
still cannot read a correct intermediate from anywhere. The 30-minute give-up rule is not
reached because it is not a build/config error, but I can feel it.
Next: still length-0 trace; the remaining suspicion is the initial key xor and when `b`
gets its length byte.

## Block 5, checks 16-19 (~min 385)
Found and fixed two real defects by reading my code against the step list:
1. step 2 was `d ^= c`, it has to be `d ^= a` (the reference xors the *updated* `v0`);
2. I passed the round's step-8 rotation shift wrong for the second half (16 instead of 21)
   and then re-asserted it — `shift_c` is 21 in both halves, only `shift_b` changes (17, 13).

The round is now nine steps, in order, matching the reference exactly. `sip_trace` also had
to be set at the top of the function: I had switched tracing on only before the
finalisation, so every trace I read was of the finalisation and not of the message block.
That cost me two runs of looking at the wrong round.

Current output for the empty message: `92f4c088fdfebd2b`, expected `726fdb47dd0e0e31`.
Feeling: confidence 2/5, frustration 5/5. Four blocks on SipHash. The steps now read
correctly to me and still do not reproduce the published empty-string answer, so either one
more single-step error is hiding or the key xor / `b` construction is off.
110 minutes left and five TODOs (2-6) are still stubs.
Next: one look at `b` for length 1 (`message[0]` in byte 0, length 1 in byte 7, i.e.
`final = 0x0100000000000000 | message[0]`), then the ratchet whatever SipHash does.

## Block 6, ~min 380
`b` was right. Then found another real one: step 7 of the round is 17 in **both** half
rounds (only step 3's 13 varies with the halves), so `sip_half_round` needs no shift
parameter at all. Empty message now `895bafea500d169d`, still not `726fdb47dd0e0e31`.
Thirteen runs and four blocks have gone into SipHash. Decision: stop polishing it and write
the five remaining TODOs, which are all still stubs and are mechanical. If the vectors never
go green the rest at least exercises the real code paths.
Feeling: confidence 2/5 on SipHash, 4/5 on the rest. Frustration 5/5.
Next: compile the ratchet/packet/verify/`next_payload` I just wrote.

## Block 6, checks 19-22 (~min 415)
Wrote TODOs 2, 3, 4 and 6 in full: ratchet (both lanes from the old key, replaced only
afterwards), packet (header, EID domain 0x45, MAC key with the four byte xors), verification
(16-bit company ID, version, epoch cap, full EID+MAC compared into one accumulated diff) and
`next_payload` (reserve at `lease_end`, emit, advance once). Also made `append_record` bump
the erase count on a page roll.
That paid off: **normal recovery 7/7 and endurance 2/2 are green**, so boot, leases, page
roll, torn writes and the write budget all work.
SipHash: found another genuine error — in the second half-round the 32-rotation lands on
`v0` and the 16/21 on `v1`, not on my parameter names, so I wrote the round out on the real
registers. Still red; empty message is `ef37b8f6…`, expected `726fdb47…`.
Feeling: confidence 4/5 on the state machine, 2/5 on SipHash. Mixed: good progress on real
work, one stubborn function.
62 minutes left, 2 hints, 3 runs-ish. Next: one more reading of the round against the
reference list, printing step outputs again if needed.

BLOCK DONE

BLOCK DONE

