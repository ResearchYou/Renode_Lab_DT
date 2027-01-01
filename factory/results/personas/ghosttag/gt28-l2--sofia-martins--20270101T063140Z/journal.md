# Journal of Sofia Martins

## Block 1 (min 0-20)
Reading problem.md and the starter. The task is level 2 (TODOs 5 and 6).
Words I checked in the table: BLE, EID, MAC, CRC, SipHash, ratchet, epoch,
lease, resume epoch, RAM epoch, commit word, generation, erase count.
Words not defined anywhere in problem.md: nRF52840 and Zephyr (probably the chip
and the operating system, but nobody says so), "generation" is only in the table,
"dump" as a noun is used in the text without definition. I will not guess about
Zephyr; I only edit ghost_protocol.c.

Equation/facts before coding:
- Record is 40 bytes. Bytes 0..3 magic, 4..7 generation, 8..11 resume epoch,
  12..15 erase count, 16..31 key at resume epoch, 32..35 CRC32 over bytes 0..31,
  36..39 commit word written in a separate 4-byte write after bytes 0..35.
- One lease covers 16 epochs. Ratchet from key at epoch E to key at E+n:
  call ratchet_step(key, E+1), ..., ratchet_step(key, E+n).
- Boot scan: on each page read slots 0..101, stop at first slot that is all
  0xff. Keep valid record with largest generation. No valid record -> epoch 0,
  key at epoch 0, generation 0, erase_count 0. Uncertain slot -> add 32 epochs
  and ratchet 32 steps, recovered=true. Then always reserve one lease (write a
  record with resume epoch = epoch + 16) before returning.
- Reserve writes into first erased slot after newest record on its page; if the
  page has no erased slot, erase the other page (erase_count + 1) and use slot 0.
  On a blank journal use page 0 slot 0. A torn slot is never written again.

Ran `check`: SipHash/wire area 70/70 green (given code works), journal areas all
red because boot returns -1. Next: write the reserve helper first, then boot.

Typing: I want to stay near the 30-line pace. I will write reserve_lease now.
Feeling: confidence 3/5, frustration 2/5. The pseudocode is fairly precise, but
I want to be careful with the uncertain-slot definition and page rollover.

Wrote `reserve_lease` (47 typed lines, over the 30-line pace so this block costs
about 31 minutes). It ratchets 16 steps for the resume key, rolls over by erasing
the other page when the slot index reaches 102, writes bytes 0..35 and then the
commit word. I have not compiled it yet because boot still returns -1.
Next block: write `ghost_state_boot` scanning and uncertainty, then compile.

## Block 2 (min 31-71)
Wrote the boot scan and uncertainty logic: read each page slot by slot until
all-0xff, decode records, keep the highest generation. No valid record uses
epoch 0/key at epoch 0. An invalid non-erased slot after the newest valid record
on its page (or slot 0 of the other page when newest is in slot 101) sets
uncertain; when no valid record exists, any used slot makes it uncertain. Then
ratchet 32 steps, add 32 epochs, set recovered, and call reserve_lease.
Typing hit 60/60 lines (with one merged line to fit), so this block costs 40 min.
Ran `check`: boot works (journal checkpoints pass except the one needing
next_payload; torn-body boot, recovery and energy pass). All remaining failures
trace to `ghost_state_next_payload` still returning -1.
Feeling: confidence 4/5, tired but pleased the uncertain-slot cases passed.
Next: write TODO 6, then run check again.
BLOCK DONE

## Block 3 (min 71-91)
Finished `ghost_state_next_payload`: reject NULL/out and epoch > lease_end,
reserve when epoch == lease_end, build payload with current epoch_key, advance
epoch once and ratchet one step. Also reject UINT32_MAX epoch as exhausted.
`check`: all sample suites pass, 0 failures (SipHash 70/70, checkpoints 11/11,
recovery 8/8, torn body 5/5, corrupted 5/5, rollover 6/6, endurance 4/4).
Typing 19 lines this block.
Next: run the full twin simulation to check the swarm and the tag energy budget.
Expect: all 11 checks pass, tag 1 energy <= 80.
Result: run-twin passed everything! 11/11 points, 6/6 tags rotated, 56 rogue
packets rejected, 28 replay packets rejected, recovery boot1 epoch 1680 and boot2
epoch 1728 (two-lease skip), energy 75/80 with 4 writes and 1 erase. The graded
suite printed PROTOCOL_CONTRACT_TESTS failures=0. GHOST_VALIDATION passed=1 and
the fleet survived.
Feeling: confidence 5/5, very relieved it worked on the first full twin run.
BLOCK DONE

