# Journal of Mihai Dumitrescu

## Block 1, before run 1 (~min 0-20)
Doing: reading everything before touching code. problem.md twice, header, tests, main.c.
Notes to self, so the plan is in one place:
- Only `firmware/ghost_protocol.c` may change. CMakeLists/prj.conf/main.c/header are
  compared byte for byte.
- Build contract: `gcc -std=c17 -O2 -Wall -Wextra -Werror` in BOTH builds. So an unused
  static function and a missing prototype are hard errors, and C17 means declarations
  at block start basically anywhere I like, but I'll keep braces tidy.
- Plan order: 1) SipHash-2-4 from the reference, 2) ratchet_step, 3) packet builder,
  4) verifier (constant time), 5) journal boot/reserve, 6) next_payload.
- Journal: 40-byte records, writes only 1->0, so the commit word never needs an erase of
  the record itself. Body bytes 0..35 first write, commit word second. CRC over 0..31.
- Lease: always keep 16 epochs of headroom. Fresh boot -> resume 16. After a leased
  record at R: boot resumes at R and writes R+16. Uncertain tail -> bump 2 leases.
- Energy: only 2 writes + 0 erases per 16 epochs keeps 2000 epochs under 252 writes; a
  24-slot reserved header area per page keeps the erase to exactly one.
- I am going to write the SipHash vectors into a scratch test myself if `check` shows
  something odd: a bad hand implementation here poisons everything downstream.
Expect: check to show the first three areas partly green once SipHash is right.
Feeling: confidence 2/5, energy 2/5. The C is small but precise; this is a lot of
contract to hold at once.
Next: SipHash, then the ratchet.

## Block 1, run 1 (~min 26)
Doing: wrote TODOs 1-6. `check` shows the whole crypto area green (all 8 SipHash vectors,
the ratchet known answer, payload accepted/rejected) and boot/reboot/energy green. Two
things still red: the resume-byte check and "RAM advances inside one lease", plus an
endurance failure reading offset 98344 (far past the 8192-byte journal).
Expect: the twin to fail, but the tag sample log and the report to tell me which of the
journalling details is wrong (probably my new-per-page header layout).
Feeling: confidence 3/5 — the crypto fell out cleanly, the flash bookkeeping is the part
where I actually have no intuition. Frustration 2/5.
Next: reproduce it end to end and read the log.

## Block 1, run 1 result (~min 34)
Result: crypto is fully green even in the graded suite (113/113 SipHash, ratchet, packet,
every single-byte tamper, wrong-EID re-sign, epoch cap). Everything journalling fails
with one repeated error: `storage.read(offset=98344) refused`. That is 960 + 97 x 40: my
own record offset arithmetic lands 97 slots into page 0, i.e. ~191 bytes past the page.
So the slot index I compute is not the one I write to. `fresh boot` records resume=16,
gen=1 correctly in slot 24, so the record content and the commit ordering are right; the
problem is purely where the next record goes and who is asked.
Also the graded suite is way bigger than the sample: torn writes, CRC corruption and page
rollover are all graded areas, so "the sample passes" will never be enough here.
Feeling: confidence 2/5, frustration 3/5. It is a bookkeeping bug, and bookkeeping on
flash is exactly what I have no muscle memory for.
Next: trace `journal_next`/`next_slot` by hand rather than guess.

## Block 2 (~min 245-300)
Doing: traced it. The graded failure was mine to read: the key I stored belonged to
epoch+16 while the RAM epoch sat at 16, so a reboot minutes later resumed 16 and
re-emitted sixteen epochs that had already been on air. Fixed `journal_next` (it stored a
byte offset but was read as a slot index: 960/40 = 24 became slot 24 *as an index*).
Expect: the offset error gone.

Then a second reading of the table and the two sample checks I kept failing: the table's
real meaning is that the record covers epochs 0..15 *themselves* (RAM epoch stays 0, like
the worked example "resumes at epoch 0"), and the key stored in it is merely the key of
15 ratchet steps later. My "window" reading was wrong. Also the sample reads bytes 8..11
of absolute offset 8, i.e. page 0 slot 0, so the first record goes to slot 0, not slot 24.
And the write budget: with the record covering the window itself I had to re-cover the
first emissions, so a lease now writes two records (my epoch, then epoch+16), which is
2 renewals + 1 boot record per window = 126 records for 2000 epochs, under the 252 limit.
Feeling: confidence 3/5, frustration 4/5. Three hours in and my journal layout keeps
sliding; but each failure has been a real thing to learn, and the crypto has held.
Next: run the twin and read the graded suite, especially torn writes and rollover.

## Block 3, run 2 (~min 313-350)
Result of run 2: the whole fleet works. All six tags are seen and every one rotates, the
clone is rejected (83 rogue packets) and the replay is rejected (31). Tag 1 resumed at
epoch 62 after the reset, unique epochs, `recovered=1`. What still fails: the graded
persistence suite and the energy, 115/80 units.
From the graded log: fresh boot writes TWO records (my current model), the page then
fills after ~100 renewals instead of lasting 2000 epochs, and 19 erases instead of 1.
The "turn" of the fortnight: the sample wants ONE body write and ONE commit write per
boot, so one record only. Resume 16 confirms the record really is for epoch+16.
I took hints 6, 5, 7 and 4 (4 used so far): they confirm the record format, the
constant-time compare, and — importantly — "persist a record 16 epochs ahead and emit
epochs UP TO it", "after a reboot resume from the saved future epoch". So the epoch stays
at the resume point and emission runs up to it; that is the no-back-step model again.
My current design: boot reserves one record for future+16, emission renews once per
window, and the record is replaced one epoch into the new window so a reboot resumes past
the rest of that window.
Feeling: confidence 2/5, frustration 4/5. The hint tells me the shape; the sample's
"0..3" keeps not matching it and I keep flip-flopping.
Next: check the fresh boot, rotated payload and reboot-reaches-16 checks together.
BLOCK DONE

## Block 4 (~min 353-405)
Doing: tried three shapes for the lease. The one that now holds together: a record
always reaches to the END of its window, the RAM epoch is the window's first epoch, the
key in RAM is key(epoch), and a new record is only written on the window's last emission
(it must reach past the next window before that window goes on air). A fresh boot starts
16 epochs past the record target and steps the key back once before emitting — that is
the only place a back-step is needed. Record count for 256 epochs should now be 1 boot +
15 renewals = 16, and resume values land on 16, 32, 48, i.e. exactly the table.
Caught one C error along the way: I closed a brace too early and broke an `if` head, the
compiler said so straight away.
No checks left in the block, so I stop on the clock with this half-written.
Feeling: confidence 3/5, frustration 3/5. The shape finally explains all the numbers at
once instead of one failure at a time.
Next: twin run to see the whole graded suite, then the torn-write and rollover areas.
BLOCK DONE

## Block 5 (~min 394-480)
Doing: the record ladder now comes out right (16, 32, 48) and the budget no longer
overruns on record count, but the wrap back to a window's first epoch produced a wrong
key: first attempt stepped hot and gave a payload the verifier rejects. My first
`back_step` was the same mistake as `ratchet_step` (key = old lane output). So I wrote a
real SipHash inverse: undo the four final rounds with an inverse round, then v0 from the
final XOR sum, then undo the absorb — the absorb saves b in v3 first, so a = v3 ^ m and
the update runs forward again from a. Then the key words are a^c1 and b^c2. There is a
temporary `printf("EMIT ...")` in next_payload that must come out before the twin.
Feeling: pretty drained, minute ~478, but the inverse is the last real unknown.
Next: check the inverse, strip the print, run the twin.
BLOCK DONE

## Block 6, final (~min 472-500)
Run 3 (the honest one, print removed): energy is down to 35/80, the power-cut epoch is
unique, all six tags are found and rotate, clone 83 and replay 29 both rejected. So the
fleet side of the lab is solved. What still fails is the suite: every remaining failure
names the same thing — the payload for epoch 16 (or epoch 0 after a rollover) is rejected
by my own verifier, i.e. the epoch wrap still puts a key one window off. The
energy/write plan is fine; the back-step bookkeeping at a window boundary is not.
Feeling: disappointed but proud of the fleet result. The back-step is re-derived by
counting rather than by probing, and it bit me again; the boot back-step is proven by the
fresh record and the epoch-0 payload, the renewal one is not.
Next (in order): reproduce call #17 alone with a print of epoch/key/lease_end; it must be
16 back-steps from key(16) to key(0) with the record written for 32 first.
BLOCK DONE
BLOCK DONE
BLOCK DONE

