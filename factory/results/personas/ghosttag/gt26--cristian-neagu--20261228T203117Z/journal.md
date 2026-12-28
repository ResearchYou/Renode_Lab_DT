# Journal of Cristian Neagu

## Block 1 (~min 0-20)
Did: skimed problem.md, focused on packet layout and journal pseudocode. Implemented build_with_epoch_key (EID dom 0x45, MAC via mac_key) and ghost_verify_payload (header, epoch <= 1e6, flags check, constant-time drag over EID+MAC). Wrote the whole journal logic too but typed 170 lines, over the 100-line block allowance, so reverted the journal part to carry to next block.
Result: check compiled clean. SipHash/wire contract 70/70 green including exact 28-byte vector, tamper flags rejected. Journal areas all red because boot still returns -1.
Feeling: confidence 3/5, annoyance 3/5 — the typing-left limit caught me; should have checked before writing everything.
Next: paste journal boot/next_payload back in next block and run check.

## Block 2 (~min 20-60)
Did: re-added journal boot/reserve/next_payload; compacted lines to fit the 100-line allowance. Fixed no-valid-record case so journal_next skips corrupt slots and lands on first erased slot (offset 40 / page0 slot2 in checkpoints 1/3).
Result: check passes, all sample areas green 70+11+8+5+5+6+4, failures=0.
Feeling: confidence 4/5, good. 99 typed lines cost ~39.6 min but worth it to get the whole suite green.
Next: run the twin to see the swarm/report.

## Block 3 (~min 60-80)
Did: ran the twin first try, no code changes.
Result: GHOSTTAG FLEET SURVIVED THE APOCALYPSE, 11/11 checks, energy 75/80, recovered=1, replays rejected, rogue rejected, flash recovery correct.
Feeling: confidence 5/5, very happy — green on the first full run.
Next: nothing, done.

BLOCK DONE

