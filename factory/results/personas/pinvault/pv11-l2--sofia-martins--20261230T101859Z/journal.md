# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md carefully. Things I looked up / do not understand yet:
- "CRC-32" is not defined in the text; the starter has a `crc32` function, so I will treat it as that checksum over the first 3 words.
- "NV" seems to mean the non-volatile store (`HUB_NV_*`), "HUB" is the vault hub, "PIN" is the six-digit code.
- "torn" and "cut" are defined in the table, good. "turnover" = journal moves to other page. "record" = 4 words.
- Abbreviations not spelled out: `REC_*` record types, `MS` milliseconds (obvious), `CRC` itself, `IRQ` interrupt (in main.c), `K_MSEC`/`K_FOREVER` Zephyr things (given code only).

What must survive power: `struct state { wrong; tampered; pin[16] }`. Record has only 2 "yours" words = 48 bits of payload (word1 low16 + word2 32), because seq and type/slot take bits.
I wrote the maths of the store:
- program: new = old & value (bits only go 1 -> 0)
- word torn: only low 16 bits written
- page erase: all 128 words become 0xFFFFFFFF; torn erase: words 0..63 erased, 64..127 old.

Record CRC word is written last. To make a torn CRC word never look right, write it in two steps: first low16 (keep high16 = 0xFFFF), then high16. A cut in either step leaves high16 = 0xFFFF unless CRC high16 is 0xFFFF.

Wait: a record needs seq (32) + type/slot (16) + yours16 + yours32 + crc32 = 5 words? No, record is 4 words: w0=seq, w1=type<<24|slot<<16|yours16, w2=yours32, w3=CRC(w0..w2). So payload is 48 bits, not enough for 16 PINs (16*24=384 bits) in one REC_COPY.
Idea for turnover: copy state over 9 REC_COPY records: 8 records for 16 PINs (2*24 bits each) and 1 for wrong+tampered. 9 records leave 23 record slots for events per page, so about >= 23 entries per erase >= 15 wear. A page is active only if its first 9 records are a complete snapshot (or page 0 is the initial factory page with no snapshot). Old page is erased before writing the snapshot to the other page, never after, to keep 1 erase per turnover.

Result of check: samples pass, journal test fails exactly at record 1: tampered=0 and pin[3]=123456 instead of 987654. Matches the starter TODO.
Feeling: confidence 2/5, frustration 2/5. The maths is clear but fitting 16 PINs into 48-bit records and surviving torn pages is the hard part.
Next block: rewrite journal.c with the 9-record snapshot scheme and two-step CRC write.

## Block 2 (~min 20-34)
Doing: wrote helpers for journal.c: encode/decode PIN (0xFFFFFF for empty), write_rec with two-step CRC (low16 then full), read_rec, snap_load (checks 9 copy records, sequence contiguous, magic 0x5A00) and snap_write (8 records with 2 PINs each + 1 for wrong/tamper).
Typed 51 lines, cost 34 min this block (over the 30-line pace).
Not yet compiled: journal_open and journal_append still missing, so file is incomplete.
Feeling: confidence 3/5, frustration 3/5. Careful with bit shifts: PIN digit0 is bits 23..20, so 24-bit code fits 0..0x999999; empty 0xFFFFFF cannot clash.
Next: write journal_open (choose page: snapshot with larger base seq, else initial page 0; scan events; skip torn record) and journal_append.

## Block 3 (~min 54-92)
Doing: added journal_open and journal_append (turnover erases target page first, writes 9-record snapshot, then switches; torn record gets skipped by next). Ran `check`: all samples passed and journal test kept 200 records, a PIN and tamper mark.
Typed 57 lines this block (cost 38 min).
Feeling: confidence 3/5, relief 4/5. I still need to test torn writes/page erases with cuts myself, but later; first lock.c is still level 1 and lacks lid, PIN change, tamper.
Next: lock.c: use state.pin (PIN in force), add HUB_OP change, tamper lid timer with bounce, manager exception, and tamper durability.

## Block 4 (~min 92-127)
Doing: rewrote most of lock.c: save() writes capped wrong state; lock_boot resets lid/bolt; entry uses state.pin; read_new_pin builds 0x00abcdef from HUB_NEW; mark_tamper sets state.tampered and journals REC_TAMPER; lock_entry checks lock-out first, then tamper (manager open exception), then pin_equal; right change updates state.pin, journals REC_PIN, answer CHANGED, no bolt; right open resets wrong, clears tamper for manager, journals REC_OPEN, opens bolt. Added lock_next_ms with lid 25ms deadline.
Still missing lock_tick and lock_lid (file does not build yet).
Typed 52 lines this block (cost 34.7 min).
Feeling: confidence 3/5, careful about manager wrong entry while tampered answering WRONG (treated as always).
Next: add lock_tick (bolt close + mark tamper at 25ms) and lock_lid (duration >=25ms marks, <=5ms bounce ignored), then run check and twin.

## Block 5 (~min 127)
Doing: added lock_tick and lock_lid. `check` passed samples and journal test. Ran `run-twin` once: all 14 checks PASS, 29/29 points, 406 entries with 16 erases = 25.4 entries per erase, constant-time difference 0.00 instructions, battery/journal/tamper/pin-change all pass.
Feeling: confidence 5/5, relieved 5/5. The snapshot/erase order and two-step CRC write held up on the first twin run. I would still like to test cuts in the host test myself, but the twin says all checks pass.
Next: session passed; write feedback.json.

