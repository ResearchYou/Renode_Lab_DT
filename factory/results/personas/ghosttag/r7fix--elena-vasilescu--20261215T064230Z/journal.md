# Journal of Elena Vasilescu

## Block 1, start (~min 0)
Sitting down. Read problem.md, ghost_protocol.h, ghost_protocol.c, main.c and the
sample test. Only ghost_protocol.c may be edited; the other four are contract files.
Six TODOs: SipHash-2-4, ratchet, packet, verify, boot, next_payload.

Wire format (problem.md "Fixed 28-byte packet"):

```
byte  0  1  2  3  4..7   8..11    12..19   20..27
      ID---- ver fl epoch  sector   EID      MAC over 0..19
      0xF00D LE  3
```

Journal slot, 40 bytes (problem.md "Persistent journal contract"):

```
0..3 magic 4..7 gen 8..11 resume 12..15 erases 16..31 key 32..35 crc 36..39 commit
write 0..35 first, then 36..39 commit in a separate 4-byte write
102 slots per 4096-byte page, last 16 bytes stay erased
```

I am rusty on SipHash internals, so I will write it from the problem.md checkpoint
text: v0..v3 init, v1 ^= key low, v3 ^= key high, v0 ^= 0x736f6d6570736575...
Actually the standard IVs; v0 ^= k0, v1 ^= k1, v2 ^= k0, v3 ^= k1. Domain names
"somepseudorandomlygeneratedbytes" are the folded constants. Let me write the
SipRound as the standard ARX: v0+=v1; v1=rotl(v1,13); v1^=v0; v0=rotl(v0,32);
v2+=v3; v3=rotl(v3,16); v3^=v2; v0+=v3; v3=rotl(v3,21); v3^=v0;
v2+=v1; v1=rotl(v1,17); v1^=v2; v2=rotl(v2,32).

The checkpoints in problem.md match the standard IVs:
v0=0x736f6d6570736575, v1=0x646f72616e646f6d, v2=0x6c7967656e657261,
v3=0x7465646279746573. I read the bytes from the hex strings: "74696861..." is
v0 after "v0 ^= k0" with k0 = 00..07 little endian = 0x0706050403020100.
0x736f6d6570736575 ^ 0x0706050403020100 = 0x7469686173716475. Yes. v1 after
v1 ^= k1 (0x0f0e0d0c0b0a0908): 0x646f72616e646f6d ^ 0x0f0e0d0c0b0a0908 =
0x6b617f6d656e6665. Matches. v3 ^= k1: 0x7465646279746573 ^ 0x0f0e0d0c0b0a0908
= 0x7b6b696e727e6c7b. Matches.

So for (source: problem.md "SipHash checkpoints"):
- init v0=0x736f6d6570736575 ^ k0, v1=0x646f72616e646f6d ^ k1,
  v2=0x6c7967656e657261 ^ k0, v3=0x7465646279746573 ^ k1
- compress each 8-byte little-endian word m: v3 ^= m; SipRound; SipRound; v0 ^= m
- last block b = (length << 56) | remaining bytes (little-endian); same compress
- v2 ^= 0xff; 4x SipRound; result v0^v1^v2^v3

Timing sketch of the tag (source: main.c and problem.md "Simulation"):

```
boot -> ghost_state_boot: scan journal, reserve lease (write body + commit)
     -> ghost_state_next_payload: emit epoch E, E+=1
every 2000 ms: next_payload again
t=3 s: tag 1 reset, replay attacker sends captured epoch-0 packet from other addr
```

Lease bookkeeping (source: problem.md "Lease rules as a table"): record stores
resume = RAM_epoch + 16. Boot on clean record R: RAM = R, writes R+16. Boot with
a non-erased invalid slot after newest valid: RAM = R + 32, writes R + 48.
next_payload at E < lease_end: emit only. At E == lease_end: reserve first
(write E+16), then emit E. So main.c's first next_payload after a fresh boot
emits epoch 0 from lease_end 16: no second write. Per boot the tag writes one
record = 2 writes = 16 units + ~1 advert, well under 80 unless we erase.

Energy: units = writes*8 + erases*40 + adverts. One record = 2 writes = 16.
Boot record = 16 units. Fine. Page rollover after 102 records: erase costs 40.

Now writing SipHash (TODO 1) and the ratchet (TODO 2). Ratchet (source: problem.md
"Cryptographic contract"): input 0x52 || next_epoch_le32 || lane, lane 0 -> key
bytes 0..7, lane 1 -> bytes 8..15; replace old key only after both outputs are
computed. That is a 6-byte message, so SipHash's last block b = 6<<56 | bytes.

## Block 1, check 1 (~min 18)
Did: wrote sip_round, sip_compress, ghost_siphash24 (TODO 1), ratchet_step (TODO 2),
build_with_epoch_key (TODO 3), ghost_verify_payload (TODO 4). Made a typo (stray
label `v2:`) which is legal C actually and did not hurt, removed it. In
ghost_verify_payload I compare only bytes 12..27 against the rebuilt packet, plus
header bytes 0..3 by hand and epoch <= 1000000; XOR-accumulate the 16 bytes so
there is no early exit.
Expect: SipHash vectors and wire contract green, journal tests red (stubs).
Result: SipHash and wire contract 68/68 PASS. Journal areas 0/23 as expected.
Feeling: confidence 4/5, frustration 1/5. I am surprised how little code SipHash
needed; the checkpoint list in problem.md was enough.

Next: ghost_state_boot / ghost_state_next_payload. Writing the journal logic on
paper first.

Journal model from problem.md:
- two 4096-byte pages, 102 slots of 40 bytes (102*40 = 4080, last 16 bytes unused).
- slot valid iff magic OK, commit == 0xC01117ED, CRC32 over bytes 0..31 OK.
- boot: scan both pages slot by slot, stop at first erased (all 0xff) slot per page.
  Keep valid record with highest generation.
- "uncertain": any non-erased slot that is not a valid record, between the newest
  valid record and the first erased slot of its page. A torn slot is non-erased and
  invalid, so it counts. If newest is at last slot of its page, slot 0 of the other
  page counts too (that is the target after rollover; if page 1 was erased, its
  slot 0 is erased, not uncertain).
- if record found: epoch=R, generation, erase_count, epoch_key = record; recovered=1.
  else key = epoch 0 key.
- if uncertain: epoch += 32 ratchet steps, recovered = 1.
- then reserve lease.
- next_payload: NULL check, epoch > lease_end reject. If epoch == lease_end:
  reserve. Emit with epoch_key, epoch += 1, ratchet key one step.
  Wait: after emitting epoch E the key must become key for E+1, which is
  ratchet_step(key, E+1). Good.

Slot write: body bytes 0..35 then separate write of commit at +36, 4 bytes.
Append target: first erased slot after newest record on its page. If that page has
none (newest in last slot, or every slot after newest is used), erase the other
page and use its slot 0, increment erase_count. Blank journal: page 0 slot 0.
Note: I must not erase the page holding the newest valid record.

Where to write when there are invalid slots after newest on the same page: first
erased slot after newest — skip over torn slots because they are used.

So journal_next in state: offset of the next erased slot after the newest record.
On boot after scanning, compute it: walk from newest+1 to first erased slot of same
page (which is exactly where scanning stopped, if the stop was an erased slot).
If no erased slot after newest in that page → the other page's slot 0 with erase.
Actually careful: scan of the newest record's page stopped at first erased slot
E. If newest slot index < E, next = E on same page. If newest slot index == 102-1
or there is no erased slot after newest, next = other page slot 0 + erase.
Simplest: next record position = first erased slot index strictly greater than
newest's slot index; if none → other page slot 0 (erase).

Hmm, but "uncertain" term: what about invalid slots between newest and first
erased on newest's page — we already handle: advance 32.

What about the other page: after rollover, the other page (old page) is full of
valid records with lower generations. We never erase it until the current page is
full. Fine.

Edge case from problem.md: "when the newest record is in the last slot of its
page, slot 0 of the other page counts too" for uncertain. Means if newest at slot
101 and the other page slot 0 is non-erased invalid, that also makes uncertain.
I will implement as written.

Now code for boot: read the two pages into a local buffer? 4096 bytes on stack
for an nRF52840 thread main stack (CONFIG_MAIN_STACK_SIZE) — probably fine but
let me read 40 bytes per slot instead. Safer.

Let me write the helper `slot_valid(raw)` and the scan loop.

## Block 1, checks 2-4 (~min 36)
Did: wrote journal_record / slot_erased / slot_parse / ratchet_forward / reserve_lease /
ghost_state_boot / ghost_state_next_payload. To keep "roll to the other page" in the
single free field `journal_next` (headers only give me `uint32_t journal_next`), I used
bit 31 as a ROLL flag; offsets are < 8192 so bit 31 is free.

- check 2: compile error, `state->journal_last` does not exist (only journal_next is in
  the struct). Fixed by encoding the roll in journal_next.
- check 3: 88/91. Torn-body test fails: my append went to page 1 slot 0 (offset 4096)
  and erased page 1, but the test wants record 2 in slot 1 of page 0 (offset 40).
  Cause: I rolled when `best_slot + 1 == erased_at[page]`. Wrong: the first erased slot
  after the newest record IS the write target; roll only when there is no erased slot
  on the page at all (`erased_at == 102`). After a torn slot, erased_at is the first
  erased slot past the torn one, so next = that slot (skips torn slot, not rewritten).
- check 4: 91/91 PASS. Sample suite green.

Things I still need to think through for the graded checks (139 checks; corrupted
record area only there):
- torn COMMIT: body complete, commit word torn (e.g. `ed 17 11 ff` or half) → slot is
  non-erased, invalid → uncertain → +32 epochs, next record goes to the slot after it.
  My slot_parse checks commit == 0xC01117ED, so that holds.
- corrupted record: a bit flipped in a valid old record → the next boot sees a non-erased
  invalid slot. If it is after the newest valid record → uncertain (+32). If it is
  BEFORE the newest valid record (older slot corrupted) → is it uncertain? problem.md:
  "any non-erased slot that is not a valid record, between the newest valid record and
  the first erased slot of its page". A corrupted old slot before the newest is not in
  that range, and my loop only checks best_slot+1..erased_at. Good — do not penalise it.
- no valid record at all but non-erased garbage: "both pages from slot 0 when no
  record was found". My else-branch sets uncertain if erased_at[page] > 0, i.e. any
  non-erased slot → +32 from epoch 0? Wait, when not found, epoch starts 0 and key is
  the epoch-0 key. My code only advances +32 in the `if (found)` branch! Per pseudocode:
  "if uncertain: advance epoch by 32 ratchet steps, recovered = true" regardless of
  found. If not found, epoch=0 key is seed key; advancing 32 steps gives the epoch-32
  key and epoch=32, then reserve writes resume 48. Hmm, is that what the reference does?
  The pseudocode is unconditional. And the table: "boot, a non-erased invalid slot after
  the newest valid record" assumes a newest valid record. But pseudocode has no `found`
  guard. I will make it unconditional: ratchet from state->epoch (0 if not found).
- newest record in the last slot (101) of its page, other page slot 0 non-erased and
  invalid → uncertain. If other page slot 0 is a valid old record (the normal rollover
  state: page 0 full, page 1 slot 0 valid newer) then the newest is on page 1... only
  matters when newest is in slot 101. My check: only when erased_at[other] > 0 and slot
  not erased and not valid → uncertain. If other slot 0 is valid (older), not uncertain.
  OK.
- Also: "when no record was found" uncertain only if non-erased slot exists on either
  page; my erased_at[page] > 0 means the first slot scanned was non-erased... no:
  erased_at[page] is the first erased slot index. If slot 0 erased → erased_at = 0 →
  page blank. If slot 0 non-erased and slot 1 erased → erased_at = 1 > 0 → uncertain.
  Correct.
- ghost_state_next_payload: epoch > lease_end → reject. What code? GHOST_ERR_CORRUPT
  seemed odd; header has GHOST_ERR_ARGUMENT "a NULL pointer or an impossible argument",
  GHOST_ERR_EXHAUSTED "the epoch counter would wrap". Hmm. epoch > lease_end happens if
  next_payload is called after a failed reservation. Let me think about which is most
  sensible... probably just non-zero; tests accept any non-zero as failure but check the
  return is non-zero... Actually for a test "reject epoch above lease_end" likely just
  checks rc != 0. I'll use GHOST_ERR_EXHAUSTED — no, the epoch wouldn't wrap. Let me use
  GHOST_ERR_ARGUMENT? That's for impossible argument. I think GHOST_ERR_CORRUPT ("no
  usable record where one was required") fits a lease that is not covered by any durable
  record. Keep it.
- epoch wrap: if state->epoch + 16 would exceed 1,000,000? Ghost verify rejects >1e6.
  Endurance 2000 fine. Not going to overthink.
- ghost_verify_payload: i loop from 12; bytes 0..3 compared by hand: company ID two
  bytes, version, epoch <= 1e6. Flags byte 3 is covered by the MAC (bytes 0..19), and
  I rebuild the expected packet with payload[3] as flags, so a flag tamper fails the
  MAC. Sector is read from payload and used to rebuild the EID; tamper → EID mismatch.
  Epoch tamper → rebuilt with different epoch → ratchet different → mismatch. Fine.
  One question: in the non-header_ok case I ratchet with epoch 0 and still compute the
  MAC — fine, no early exit before constant work; return header_ok && diff==0.
  "malformed headers": company ID, version, epoch > 1,000,000. Sector? Is there any
  sector validity condition? Not that problem.md says. OK.

Small fix: make uncertain advance unconditional.

Also should I remove the `__attribute__((unused))` on crc32? It's used now, the attribute
is harmless (no warning). Leave or remove; cleaner to remove.

## Block 1, run 1 (~min 44)
Did: made the `uncertain` advance unconditional (not-found case: epoch 0 -> 32, resume 48),
removed the `__attribute__((unused))` on crc32. Check 5: 91/91 PASS.
Expect: twin builds the Zephyr image, native suite 0 failures, all tags rotate, clone and
replay rejected, tag 1 recovers at an epoch that never reuses the old one, energy <= 80
per boot. Possible surprise: Zephyr compiler warnings (Werror) on something gcc -std=c17
didn't flag; the tag's stack (struct ghost_state on main's stack is fine, my locals are
small: 40-byte raw buffers per slot read).
Feeling: confidence 4/5, frustration 1/5 — the journal state machine needed three tries
to get the roll condition right, which is the kind of thing I would have caught on
paper before the third compile.

## Block 1, run 1 result (~min 68)
Result: native suite exit=0, Zephyr build clean (FLASH 52112 B, RAM 18544 B). Gateway:
all 6 tags seen and all 6 rotated; rogue_packets=56, replay_packets=29 rejected; tag 1
power-cut recovery came back at epoch 16 (recovered_epochs=[16], unique_epochs=5);
energy 35/80. GHOST_VALIDATION passed=1 ... recovered=1 energy=35/80, fleet survived.
On the air: tag 1 goes epoch 0,1 then jumps to 16 after the reset (resume epoch from
record 1), then 17, 18 — no reuse of epochs 0..15. The replay attacker's epoch-0 packet
is counted as a replay (replays=29), clone traffic rejected as untrusted.

Feeling: confidence 5/5, frustration 0/5. The timing makes sense to me now: a record is
two writes (body 36 B, commit 4 B), 16 units, and the erase budget only bites every
102 records.

Next: nothing to fix on the sample or the twin. If there is time later in the day,
review the graded-suite areas that the sample doesn't cover (corrupted record before /
after the newest valid one, torn commit word) against my boot code on paper.

BLOCK DONE