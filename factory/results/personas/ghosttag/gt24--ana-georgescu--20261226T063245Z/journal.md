# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely once, plus ghost_protocol.h, ghost_protocol.c, main.c, renode/README.md and the sample suite. SipHash and ratchet are given; my work is TODO 3 (payload), TODO 4 (verify), TODO 5 (boot) and TODO 6 (next_payload).

Notes for mentors / realism:
- SipHash-2-4 and the ratchet are textbook; the two-lane `0x52 || epoch_le32 || lane` domain separation is clear.
- Flash model is NOR-like: 1->0 writes, 40-byte slots, separate 36-byte body and 4-byte commit writes. Real nRF52 flash also requires word-aligned writes; the twin accepts arbitrary byte offsets (main.c writes 8-bit at a time). Fine for the lab, but worth telling students real NVMC needs 32-bit aligned writes and page erase before write.
- Two pages with 102 slots and a 16-byte erased tail: sensible simple wear-levelling.
- The uncertainty rule (skip 32 epochs when a torn/damaged slot follows newest) is conservative and safe.
- `check` in the prompt is "sample suite"; graded suite is larger, so I should implement the pseudocode exactly, not just satisfy samples.

Plan: implement TODO 3/4, then journal boot/reserve/next, run check, then twin. No hints unless twin diverges from spec.

## Block 1, run 1 (~min 39)
Doing: implemented TODO 3 (v3 header, SipHash EID domain 0x45 over epoch||sector, MAC key mask and tag over bytes 0..19), TODO 4 (strict header/flags/epoch check, constant-time compare of EID+MAC), TODO 5 (scan both pages until first erased slot, pick highest generation valid record, track torn/invalid slots after newest and page1 slot0 on last-slot boundary, skip 32 epochs and recover, reserve lease) and TODO 6 (reserve when epoch==lease_end, emit, advance epoch and ratchet once). `check` is not available in this lab ("use run-twin"), so the sample suite will run as part of the first twin run.
Expect: native sample suite passes all areas (SipHash/ratchet, payload, journal checkpoints, torn recovery, rollover, endurance); twin swarm passes fleet, replay, energy <=80; if anything fails I read logs.
Note: my first draft was 8 typed lines over the 160 allowance (typing-left), condensed blank lines/statements to 156; block costs 39 min. Realism note: having no `check` terminal in this lab despite problem.md telling students to run it is a minor mismatch worth fixing.

Result: run-twin passed everything on the first try. Native suite: 113/113 wire/SipHash, 8/8 recovery, 6/6 torn writes, 3/3 corruption, 5/5 rollover, 4/4 endurance, failures=0. Twin: 11/11 points, GHOST_VALIDATION passed=1 tags=6/6 rotated=6/6 valid=527 rogues=56 replays=28 recovered=1 energy=75/80, boot 2 at epoch 1728, end record page1 slot0 gen99 resume1744 erase_count1. Exactly the reference energy (32+40+3=75) and the expected journal dump.
Feeling: confidence 5/5, frustration 1/5. Clean spec, no ambiguity that bit me; the only friction was the missing `check` command and the typing allowance forcing me to condense code I had already written.
Next: session solved; write mentor feedback.

BLOCK DONE

