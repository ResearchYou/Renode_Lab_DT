# Journal of Ana Georgescu

## Block 1 entry 1 (~min 8)
Read problem.md fully and the starter. Level 2: only TODO 5/6 are mine; crypto/packet/record helpers are given. The journal contract is clear enough (two 4096-byte pages, 102 slots of 40 bytes, 36-byte body + separate 4-byte commit, CRC over bytes 0..31). Implemented ghost_state_boot (scan both pages, pick highest generation, detect uncertain invalid slot after newest / slot 0 of other page when newest is at slot 101, skip 32 epochs on uncertainty, reserve lease) and ghost_state_next_payload (renew at lease_end, emit, advance epoch and key). Used journal_next for the next slot offset and a high-bit rollover flag.
Expect: check should pass most sample areas; torn/rollover/recovery are the areas to watch.
Feeling: confidence 4/5, frustration 1/5. Straightforward contract, the tricky part is the "uncertain slot" wording.
Next: run check.

## Block 1 entry 2 (~min 20)
Doing: fixed three issues from check - uninitialized `best` warning, forgot to write the commit word into the record buffer (encode_record leaves bytes 36..39 as 0xff), and forgot the uncertain-slot check on the no-valid-record path. Sample suite now passes all 44 checks including torn body, rollover and 2000-epoch endurance.
Expect: twin should build; tag 1 recovery/energy and flash dumps are the risk areas.
Feeling: confidence 4/5, frustration 2/5. The commit-word bug was my own oversight in reusing the helper; the CRC/commit split is a bit of a gotcha for students.
Next: run-twin.
BLOCK DONE

## Block 2 entry 1 (~min 38)
Doing: running the full twin simulation on the now sample-passing firmware, no code changes.
Expect: build succeeds; tag 1 flash dump/energy and gateway verification are what to check.
Result: full twin run passed 11/11 checks, GHOST_VALIDATION passed=1, energy=75/80, flash dumps and power-cut recovery matched. Grader suite 139 checks passed too.
Feeling: confidence 5/5, frustration 1/5. Once the contract is read carefully the journal logic is deterministic; the only real traps were the commit word not being filled by encode_record and the uncertain-slot rule when no valid record exists. Realism note for mentors: flash write callback returning -1 on a torn write while the state is then discarded matches a power cut, but on real nRF52840 a flash write interrupted by brownout can leave the write cache/controller in a different state; the twin models torn slots more cleanly than hardware. The lease/erase-count protocol is realistic for wear-leveled two-page logs.
Next: write feedback.json.
BLOCK DONE

