# Journal of Andrei Ionescu

## Block 1, pre-check (~min 8)
Read main.c, header and tests first, skimmed problem.md (source: problem.md "Fixed 28-byte packet" and "Persistent journal contract").
Did all four TODOs in one go: built v3 payload with EID domain 0x45 and MAC via mac_key, constant-time verify (16 bytes), journal boot scan with per-page used slots / generation / uncertain detection, reserve_lease appending 36-byte body + 4-byte commit, rollover erase on full page.
Expect: check sample suite passes; if not, first compiler or fixture error will tell.

## Block 1, check 2 (~min 12)
Doing: added forward declaration for encode_record (source: compiler error). Check 1 then showed commit=missing everywhere: encode_record leaves bytes 36..39 as 0xff, so my 4-byte commit write wrote 0xff. Set raw[36..39] = 0xC01117ED before writing the commit word (source: fake flash journal dump).
Expect: all sample checks green now.
Result: check 3 green, all areas pass (PROTOCOL_TESTS failures=0). Good, the commit bug was obvious once the dump showed commit=missing.
Feeling: confidence 4/5, frustration 2/5. Renode/Zephyr is new to me, but the protocol logic was straightforward once I read the pseudocode.
Next: run the twin to see the Renode swarm and tag 1's power cut.

## Block 1, twin run 1 (~min 16)
Doing: ran the full Renode twin on the first try.
Result: all 11/11 checks passed. Graded suite 139/139 checks (the log shows 113+8+6+3+5+4=139), fleet 6/6 rotated, clone and replay rejected, boot 1 epoch 1680 -> boot 2 epoch 1728, end record page 1 slot 0 generation 99 resume 1744 erase_count 1, energy 75/80.
Feeling: confidence 5/5, frustration 1/5. Renode was slow (290 s wall), which is annoying compared to a quick on-target debug session, but the actual protocol work was clean. The starter's encode_record leaving the commit word as 0xff tripped me for one compile-check cycle.

BLOCK DONE

