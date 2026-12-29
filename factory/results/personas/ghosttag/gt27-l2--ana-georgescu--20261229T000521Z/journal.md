# Journal of Ana Georgescu

## Block 1, before twin run (~min 20)
Read the whole statement once and the given protocol code + sample tests.
Implemented TODO 5/6 in ghost_protocol.c: scan both pages slot-by-slot up to the
first erased slot, pick highest generation, detect uncertain slots (J8), skip
32 epochs + ratchet when uncertain, reserve the boot lease through the shadow
slot/rollover rules (J6), write body then commit separately; next_payload
renews only at epoch == lease_end, erases only on page rollover, emits and
advances once.
Ran check: sample suite 109/109 green, object inspection accepted.
Realism notes: the sample flash mock is strict about 0->1 and erase alignment,
which matches real NOR/embedded flash; the 4-byte separate commit write is a
convincing durability model, though real nRF flash word writes are 4 bytes and
the fixed 40-byte slot is a bit idealized. The 10 s function timeout and
4096-byte pages are reasonable for a teaching twin.
Feeling: confidence 4/5, realism 4/5. Now the full swarm run to see the
Renode flash dumps and tag 1's double power cut.

## Block 1, after twin run (~min 35)
Result: first twin run passed 11/11. Native contract suite 139 checks green;
Renode reached 8 s; tag 1 recovered at epoch 1728 after boot 1 at 1680, end
record page 1 slot 0 generation 99 resume 1744 erase_count 1; energy 75/80
(two records, one erase, three advertisements). Fleet survived.
Time: solved in one block, ~118 typed lines; one check and one twin run.
Mentor notes / realism:
- Realistic parts: append-only journal with CRC and separate commit word,
  torn-write conservatism, two-lease skip, page rollover erasing only the
  non-newest page, and the energy budget arithmetic all model real flash
  endurance/durability concerns well. The 0->1 write check and whole-page erase
  match NOR flash.
- Slight idealism: on nRF52840 the NVMC writes are word-sized and an erase is
  4 KiB; the 40-byte slot with a standalone 4-byte commit is plausible but
  students may expect 32-bit alignment constraints that the fake flash here
  doesn't enforce. Renode's double power-cut on tag 1 is scripted through the
  flash model rather than a real brown-out, so it tests the rules cleanly but
  not timing/voltage effects.
- What students will struggle with: J8 uncertain-slot scoping (especially the
  slot-101 -> other page slot 0 special case), distinguishing rollback skip of
  32 epochs from clean reboot, and noticing that the boot record's stored key
  is the resume-epoch key (E+16) while state.epoch_key is at E. Also the "next
  slot after newest committed, not after torn slot" rule and erase counting at
  rollover are easy to get subtly wrong.
Feeling: confidence 5/5, satisfaction 5/5. The lab is well specified and the
failure diagnostics in `check` are excellent.

BLOCK DONE

