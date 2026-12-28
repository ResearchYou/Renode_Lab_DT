# Journal of Darius Stan

## Block 1, check 1 (~min 5)
Doing: ran check first. 43 failures, mostly journal stuff, but packet example was in the problem text so I could see expected bytes `0df0030129...d2b4...`.
Expect: nothing, just looking.
Result: SipHash and ratchet already green. Packet vector fails because EID/MAC bytes are zero.
Feeling: confidence 3/5, tired 3/5. At least the first one looks like an online judge, input/output given.

## Block 1, check 2 (~min 10)
Doing: filled TODO 3, the EID hash with domain 0x45 and the MAC with mac_key, straight from the crypto contract text.
Expect: packet vector green.
Result: Yep, both packet vector and EID-binding checks went green (69/70). Only "valid payload accepted" left because verify is still `return false`.
Feeling: confidence 4/5, good. This part is just formulas.

## Block 1, check 3 (~min 20)
Doing: TODO 4 verify. Check company ID 2 bytes, version, flags 0 or 1, epoch <= 1000000, rebuild expected packet from payload sector/epoch and XOR-compare bytes 12..27 with no early return.
Expect: SipHash/wire area fully green.
Result: 70/70 in SipHash and wire contract. Journal area still all red, as expected.
Feeling: confidence 3/5, confusion 2/5. The journal pseudocode has a lot of words about torn slots and uncertain slots and pages; that part looks way more "hardware" than the hashes.
Next: implement ghost_state_boot journal scan/recovery.

## Block 2, check 4 (~min 45)
Doing: wrote reserve_lease from the pseudocode: ratchet 16 steps, pick slot from journal_next, erase other page if full, encode record, write 36 bytes then commit 4 bytes, update generation/lease_end/journal_next.
Expect: compiles, but boot still returns -1 so checks stay red.
Result: forgot `static` helper unused warning killed compile. Also tried to sneak in next_payload too and went 15 lines over the 40 limit, so reverted next_payload for next block. Added __attribute__((unused)), then 39 typed lines (that's 39 minutes, ouch) and compiles clean.
Feeling: confidence 2/5, frustration 3/5. The journal logic is many small rules and I'm burning time just typing. Next: write ghost_state_boot scan and call reserve_lease.

## Block 3, check 6 (~min 107)
Doing: wrote TODO 5 boot: scan both pages to first erased slot, decode valid records, pick highest generation, check uncertain slots after newest (and other page slot 0 when newest is slot 101), skip 32 epochs ratcheting the key if uncertain, else resume/ratchet from 0, then reserve_lease. Had to squeeze lines onto fewer lines to fit the 40-line limit.
Expect: journal checkpoints 1-3 and fresh record green.
Result: 19 failures left (was 39). Checkpoints 10/11, normal recovery 6/8, torn body 4/5, fresh worked 40-byte record matches! Everything else fails only because next_payload still `return -1`. Had to retype/merge 3 lines to get under 40, block cost 40 minutes.
Feeling: confidence 3/5, relief 4/5. The page/torn logic seems to actually work first try, just the emit function left.
Next: TODO 6 ghost_state_next_payload (small), then run-twin.

## Block 4, check 7 (~min 112)
Doing: filled TODO 6 next_payload: NULL check, reject epoch>lease_end, reserve when epoch==lease_end, build payload, epoch++, ratchet key once.
Expect: all sample tests green.
Result: PROTOCOL_TESTS failures=0! All 7 areas pass including endurance 2000 epochs. Only 10 typed lines.
Feeling: confidence 5/5, honestly surprised it all went green. Now run the real twin like the problem says.
Next: run-twin and look at report.

## Block 4, run 1 (~min 124)
Doing: run-twin on the digital twin.
Expect: full graded suite maybe passes, journal maybe some edge thing fails.
Result: ALL 11/11 checks passed! GHOST_VALIDATION passed=1 recovered=1 energy=75/80, ">>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<". Took ~2.7 min wall. Protocol contract tests 0 failures, tags 6/6, rogues 57, replays 28.
Feeling: confidence 5/5, very happy, tired but done. The "easy part" actually had a lot of weird flash rules but it worked.
Next: nothing, looks done.

BLOCK DONE