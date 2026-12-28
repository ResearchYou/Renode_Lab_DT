# Journal

## Block 1 (~min 40)
Skimmed problem.md once, looked at starter and sample test. Wrote the codec from the frame format: CRC-8 reflected 0x81 start 0xFF, CRC-16 reflected 0x8408 start 0xFFFF, build with inverted checks, and a receive state machine that counts long frames, keeps short gaps and drops after 60 ms. Also wrote tk_run: on token send at most one outbox report then pass token to successor; answer polls; read point and answer requests.
Expect: host sample tests green.
Result: ran `check` straight away, 18/18 passed. Typing was 99 lines so the block got charged ~40 min instead of 20, ouch. Feeling: 4/5 confident, 3/5 annoyed at block time. Next: run the twin and read the first failing check in its order.

## Block 2, run 1 (~min 44)
Doing: ran the twin on the code from block 1, no edits.
Expect: codec passes; maybe timing or frame-gap issues on the real bus.
Result: all 14 checks green, 32/32 points, task 12/12, passed. 2% CPU idle check. Feeling: 5/5 happy, glad the one-shot pattern-match worked. Next: done, collect feedback.