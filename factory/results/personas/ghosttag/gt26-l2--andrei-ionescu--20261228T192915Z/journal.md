# Journal of Andrei Ionescu

## Block 1, check (~min 10)
Doing: read starter code and header first, then skimmed problem.md (source: firmware/ghost_protocol.c, problem.md "Persistent journal contract"). Filled TODO 5 and 6 in ghost_protocol.c: scan both pages for newest valid record, uncertain-slot detection including last-slot/other-page case, lease reservation with page rollover. Wrote one big chunk (source: problem.md pseudocode), got hit by the typing allowance (224 lines, over 140) and had to compact it down to 130 typed lines. Annoying, the IDE would not care how many lines I paste.
Expect: check passes; journal checkpoints, torn recovery, rollover, endurance all green.
Result: check passed, 70/70 + 11/11 + 8/8 + 5/5 + 5/5 + 6/6 + 4/4, failures=0. Object inspection accepted.
Feeling: confidence 5/5, frustration 2/5. Easy protocol compared to CAN/AUTOSAR, but I hate artificial typing limits and Zephyr/Renode I have never seen.
Next: run-twin to see the Renode swarm.

## Block 1, run 1 (~min 37)
Doing: ran the full Renode twin unchanged from the check-passing code.
Expect: graded native suite green and the 6-tag/3-gateway swarm passes all 11 checks; tag 1 recovery should show the two-lease skip, tag 2 clean resume around epoch 3504, fresh clone at 0, replay/rogue rejected, energy 75/80.
Result: pass. Native contract 139 checks failures=0; Renode reached 8 s; GHOST_VALIDATION passed=1 valid=524 rogues=60 replays=26 recovered=1 energy=75/80; all 11 checks pass, score 11/11. Tag 1 boot 1 epoch 1680, boot 2 epoch 1728, end record page 1 slot 0 generation 99 resume 1744 erase_count 1.
Feeling: confidence 5/5, frustration 1/5. Nice, first try. The line-count meter is still annoying but whatever.
Next: done; wait for feedback form.
BLOCK DONE

