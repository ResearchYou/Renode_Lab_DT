# Journal of Sofia Martins

## Block 1 (~min 0)
Read problem.md carefully. I wrote down the important equations/facts before coding:
- persist_state(): called after each accepted AUTH; must leave a valid record with current counter and ring in sector 1.
- restore_state(): at boot, load newest valid record (highest counter), or empty state if none; then sector 1 should have blank slots for future records.
- A slot is free only if `record_is_blank` (magic 0xFFFFFFFF). A new chip reads 0x00000000, so erase at boot when there is no valid record.
- Erases: at most 2 per power-up (one at boot, one when full). The worked example says restore_state "may compact": erase and write the newest record to slot 0. I will compact at boot so there is always only one record and 52 blank slots; this costs one erase at boot, and the full-sector erase in persist_state costs at most one more.
- When no slot is blank in persist_state, erase sector then write to slot 0 (power never cuts between erase and write here).

Wording I noted: "replay_count", "replay_next" are not in the Glossary but the record format comment explains them. "slot" and "compact" are defined only by the worked example; "compact" is not in the Glossary but the meaning is inferable from the example. "CRC-8" and "MAC" are in the Glossary. I did not know flash slot/wear concepts before.

Plan:
1. persist_state: build record from state, find first blank slot; if none, erase sector and use slot 0; write; print failure with uart_puts.
2. restore_state: scan all 53 slots, keep valid record with highest counter; if found, load it; else zero counter/ring. Then erase sector (always, to get clean blank slots) and if found write the saved record back to slot 0.
Expected: first run should turn STATE_IN_FLASH green and requests after power cuts should pass.

## Block 1, run 1 (~min 35)
Doing: implemented persist_state (find first blank slot via record_is_blank, erase sector 1 and use slot 0 if none, then record_write) and restore_state (scan slots for valid record with highest counter, load it or zero state, erase sector, write the saved newest record back to slot 0).
Result: ALL 32/32 checks passed on the first run. STATE_IN_FLASH, FLASH_PROGRAM and FLASH_WEAR all green (erases per power-up 1, 1, 1).
Feeling: confidence 5/5, frustration 1/5. I was surprised it worked first time; the worked example clarified "compact" and the power-cut timing warning saved me from worrying about erase+write.
Next: nothing; session done. Language note: "replay_count"/"replay_next" are used in comments but not defined in the Glossary; "compact" only appears in the worked example. The definitions in the record comment were enough.

BLOCK DONE