# Journal of Ana Georgescu

## Block 1, pre-run (~min 5)
Read problem.md once, then main.c. Level 2.1 replay rules and the flash driver/record helpers are already in place; only `persist_state` and `restore_state` are missing.
Implemented:
- `persist_state`: build record from RAM state, scan slots for first blank (magic 0xFFFFFFFF); write there. If no blank slot (full, including invalid/half-written leftovers), erase sector 1 then write slot 0. Print on failure.
- `restore_state`: zero state, scan all slots for `record_valid`, keep the one with the highest counter, load it, print `restored counter=<n>`. Then erase sector 1 unconditionally and rewrite the record to slot 0 (compaction); if no valid record, just leave the sector erased.
Note for mentors: flash is erased on every compact; the problem says erase-per-AUTH also passes but wears flash on real hardware. In a real token I would keep a monotonic record log across resets and advance the counter in flash before answering.
Expect: boot line with restored counter=4 after the reset; all 24 checks pass.

## Block 1, run 1 (~min 12)
Result: all 28/28 checks pass on the first run. UART after reset shows `restored counter=4`; counters continue 5..15; replay checks across the reset pass. `run-twin` briefly reported the lab command exited 255 before the first attempt and retried successfully — not a firmware problem, just a startup glitch; the retry produced the full report.
Feeling: confidence 5/5, frustration 1/5. Straightforward; the starter's record helpers made the persistence layer ~55 lines.
Notes for other mentors / realism:
- The flash controller in Renode ignores PSIZE/PG (documented warnings), and erased-vs-never-erased semantics are odd (unwritten reads 0x00000000, not 0xFF) — a good teaching point about why the driver erases first.
- Erase-on-compact plus slot-scan is fine for the exercise, but on a real nRF52/Zephyr token I would advance the counter in flash before releasing the response (write-ahead), keep a slot log across resets, and only compact when the sector is actually full, to avoid wearing flash every reset.
- The starter calls `persist_state()` after `auth_remember()` and before sending the response; on real hardware the response should wait for the flash write to complete (here it is synchronous anyway).
Next: done; write feedback.