# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the header. Level 2, TODOs 5 and 6: `ghost_state_boot` and `ghost_state_next_payload`. The record helpers and crypto are given. I wrote the equations down:
- scan each page slot 0..101, stop at first all-erased slot; valid = magic+CRC+commit; newest = max generation.
- uncertain = invalid slot after newest up to first erased (or slot 0 of other page if newest is slot 101); if no record, any invalid slot before first erased on either page.
- E = base resume (or 0) + 32 if uncertain; erase count +1 on any page erase; boot writes record at J6 slot with gen+1, resume E+16, key at E+16.
- next_payload: epoch < lease_end -> emit, epoch++, ratchet; epoch == lease_end -> write renewal record first, then emit.
Words I had to look up in the table: EID, MAC, CRC, SipHash, ratchet, lease, uncertain slot, torn slot. "Uncertain slot" wording is dense; I re-read J8 three times. Confidence 3/5.

## Block 1, end (~min 18)
Wrote small helpers (`jread`, `jwrite` with body-then-commit, `ratchet_n`, `next_slot`) into `ghost_protocol.c`; marked them unused until the TODOs call them. Tried to write TODO 6 too but the harness said 95 typed lines > 60 allowance, so I reverted TODO 6 to its stub and kept the helpers. `check` compiles cleanly (object accepted) and the journal areas fail because boot still returns -1. Note for next block: typing budget is tight; keep code compact.
Feeling: a bit frustrated by the typing limit, but the helpers are ready. Prefer writing TODO 6 next, then TODO 5.
BLOCK DONE

## Block 2, end (~min 45)
Implemented TODO 6 (`ghost_state_next_payload`): renewal only when `epoch == lease_end`, writes body then commit with `jwrite`, updates generation/erase_count/lease_end/journal_next, then emits via `build_with_epoch_key`, increments epoch and ratchets once. `check` compiles cleanly with no object complaints; journal tests still fail because boot returns -1. 38 typed lines, block cost 25.3 min.
Feeling: code is simple enough to follow; eager to see TODO 5 pass.
BLOCK DONE

## Block 3, before run (~min 80)
Added TODO 5 (`ghost_state_boot`) with the scan, uncertain-slot skip of 32 epochs, J6 slot choice, erase count, recovery record and `journal_next`. Expected: journal checkpoints, torn body, rollover and endurance pass. `check` passed all 107 sample checks with zero failures. Next: run the twin to check the full swarm. 52 typed lines, block cost 34.7 min.

## Block 3, run 1 (~min 80)
Ran `run-twin`. The graded native suite passed 139/139 checks and the twin passed all 11 checks: `GHOST_VALIDATION passed=1 ... recovered=1 energy=75/80`, fleet survived. I did not need a hint.
Feeling: relieved and satisfied, confidence 5/5. The maths link (ratchet key at E, skip two leases on an uncertain slot) was the part I understood best; the flash slot rules J6/J8/J9 were the hardest to read.
BLOCK DONE

