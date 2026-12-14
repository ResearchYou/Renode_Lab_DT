# Journal of Elena Vasilescu

## Block 1, before run 1 (~min 0-15)
Read the brief and `problem.md` first, as usual: I get the tables. The 28-byte frame
and the 40-byte journal slot are laid out exactly, the lease/epoch table too
(source: problem.md "Fixed 28-byte packet" / "Persistent journal contract"). Header
`ghost_protocol.h` is a contract I must not touch, only `ghost_protocol.c`.

Wire byte map I keep in front of me (source: problem.md):
```
0..1   F00D    2  ver=3    3 flags
4..7   epoch LE  8..11 sector LE
12..19 EID = SipHash(k, 45|epoch|sector)
20..27 MAC = SipHash(mac_key, bytes 0..19)
```
Journal slot (40 B): magic 0..3, gen 4..7, resume 8..11, erases 12..15,
key 16..31, CRC 32..35, commit 36..39 (last write).
102 slots/page (4096/40), last 16 bytes of each page unused.

Two things in the SipHash section look unusual for embedded code: `-Werror` with
`-Wall -Wextra` (unused statics break the build), and partial final blocks. I'll
write SipHash carefully against the checkpoint table, then run `check` (native
compile, cheap) before spending a twin run. Plan for this block: SipHash (TODO 1),
ratchet (TODO 2), packet (TODO 3), verify (TODO 4) if the lines hold.

TODOs 1-4 built and passed on the first `check`: all 64 SipHash vectors, the epoch-16
ratchet known answer, the valid packet, the rotated EID, the tampered-flag rejection.
The journal and endurance areas fail only because `ghost_state_boot` is still the stub
returning -1 (source: check-01 output).
Feeling: confidence 4/5, frustration 1/5 — the crypto went in cleanly and the
report names the missing function instead of hiding it.

Next block: the journal. Erase ordering I want on paper first:
```
page A full:
  A slot 101 = newest (committed, durable)
  erase page B          <-- only now; A still holds the newest valid record
  write B slot 0 body (36 B, CRC inside)
  write B slot 0 commit (4 B)   <-- successor durable before anything else
```
`check` is far cheaper than a run, so I'll use it after each small step.

BLOCK DONE

## Block 2, before check (~min 111)
Rules I work from the table (source: problem.md "Lease rules as a table"):
- fresh journal -> write slot 0/page 0 with resume 16, RAM epoch stays 0, lease_end 16;
- clean reboot, newest valid record says R -> RAM epoch R, write resume R+16;
- non-erased invalid slot after the newest record -> RAM epoch R+32, write resume R+48;
- `next_payload` at E<lease_end: no record, emit E, E+1;
- at E==lease_end: write resume E+16 first, then emit E, lease_end E+16.

Validity of a slot, in order (source: problem.md "missing commit, bad CRC, bad
magic, or half-written body is invalid"): commit == 0xC01117ED, magic ok, CRC32
over 0..31 ok. CRC is recomputed my side, not trusted from the slot.

Allocation: append after the newest record; when its page has no erased slot left,
erase the OTHER page and use its slot 0. A used-but-invalid slot is never rewritten.
On a throwaway boot, page 0 slot 0 is used even if page 1 somehow has records:
`sector` is the word at page 0 slot 0, so it cannot move.

`journal_next` gets the offset of the slot the next record goes to, so writes never
have to rescan from slot 0.

Writing now: record validate/encode helpers, a lease reserve that steps 16 times
from a copy, and the boot scan. Next: next_payload.

## Block 2, checks 2-7 (~min 115-140)
Four faults, each found by reading the report literally:
1. edit left the `ghost_state_boot` signature split across lines — compile only, no
   message in check-02. Found by opening the file at the line the log pointed at.
2. `crc32(raw, JOURNAL_OFFSET_COMMIT)` computed the CRC over 0..35 with the CRC word
   already in place; dump showed `crc=bad` on a slot with `commit=ok`. Must cover 0..31.
3. `reserve_lease` left the RAM key at the reserved epoch 16 while the RAM epoch stayed
   0, so the first payload was rejected (source: check-03 result line).
4. at a renewal the RAM key was set to the *lease* key (32) but the header said the
   boundary epoch (16); call #17 in endurance showed it. Now a `renewal` flag makes
   `next_payload` keep the boundary key and boot keep its own.

check-07: 79/79, failures=0, one erase across 2000 epochs.
Feeling: confidence 4/5, frustration 3/5 — the boot signature edit cost me a whole
check, and the three key/epoch slips were exactly the kind of thing the report shows
in one line instead of a wall of compiler text.

## Block 2, before run 1 (~min 141)
The sample suite is not the graded one: torn writes, corruption and reboot recovery
of the graded suite are only partly here. Running the twin to see the swarm
(tag 1 reset, replay attacker) with the whole file in place.

## Block 2, end (~min 150)
The twin refused: 389 changed lines this block against 369 minutes left. The real budget
is far bigger than the "about 40 changed lines" line, and a block that rewrites a whole
area eats several blocks. Next block: one `run-twin`, change nothing first — the code is
at 79/79 on the sample suite and deserves a look in the twin.
Feeling: confidence 3/5 (code), frustration 4/5 (spent the block on checks, cannot see
the swarm yet).

BLOCK DONE