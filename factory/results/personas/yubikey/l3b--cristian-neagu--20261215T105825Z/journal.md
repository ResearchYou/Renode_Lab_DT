# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: scrolled main.c, it's small and the replay logic is already there; only persist_state and restore_state are empty (source: main.c TODO comments). Plan: append-only records in flash sector 1, magic word + CRC, scan at boot for the last good one, then erase+rewrite compactly.
Expect: nothing yet, writing the code first.
Feeling: confidence 4/5, it's just a log format. Says straight in the comment that erase-every-time passes; I'll do append + mark full with erase, seems easy enough.
Next: write the record layout and both functions.
Done: wrote append-only record (magic, counter, count, 8 nonces, 8x32B challenges, CRC32) with pack_state/write_words/compact_write; persist appends to the first non-valid slot if erased else compacts; restore reads the last valid record, compacts, or erases sector on first boot.
Expect: run should pass everything, counter continues at 5 after the reset (req 7).
Result: run-twin refused - the harness says 161 changed lines took ~64 min, so the block budget is gone and no run happened. Annoying; the format helpers ate lines.
Feeling: confidence 2/5 (never compiled it), frustration 4/5. Typing cost is way harsher than the 50-line estimate; my helper functions were counted as changed lines even though the TODO was supposed to be 60-100 lines.
Next: next block, run-twin and fix compile errors.

BLOCK DONE

