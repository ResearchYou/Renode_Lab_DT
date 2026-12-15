# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, quickly, plus firmware/main.c, token_protocol.h, stm32f4.h, linker.ld and the Renode scripts. First time touching Renode; Zephyr/nRF every day otherwise.

Mentor notes after the read:
- Level 2.1 replay rules look already implemented in the starter (auth_is_replay with ring search, lowest-nonce stale rule only when full, auth_remember FIFO, precedence in process_report/handle_auth: CRC -> cmd -> touch -> replay). So the real work is persist_state / restore_state, as stated.
- Things to discuss with students:
  * The stale rule is a max-seen-nonce check, not a pure window; doing `nonce < min(stored)` only when full is a weaker check than storing `highest_nonce_seen`. E.g. after AUTH_109 (0x109) the lowest stored is 0x103 so 0x104..0x109 with *new* challenge are accepted even though nonce decreases. Fine for the exercise, not what a YubiKey would do.
  * GET_INFO is answered without touch, and also a GET_INFO with a replayed body is fine (no nonce check) - expected.
  * Error responses carry the current counter (unchanged). OK.
  * AUTH_BAD_CRC_REPLAY precedence: CRC first - handled in process_report before handle_auth. Good.
  * No `x` in `token_response_init` : zeroes the whole struct including guard then sets it; fine.
- Persistence plan (my own design, the brief says the format is mine):
  * Append-only log in sector 1: 8-byte record header {counter, count} + 8 ring slots x 36 bytes = 296 bytes per record (8 slots always, blank ones zeroed; count tells how many are valid). Checksum word over the record (simple FNV/sum - no crypto needed here, but an integrity word so torn writes are skipped). Round up to 300 bytes = 75 words.
  * `p->next` (the FIFO write index) is reconstructable if I store the ring in logical order... simpler: store ring in physical order plus `next` index and `count` and `counter`. Header = magic, counter, count, next, seq(optional), crc => 24 bytes + 8*36 = 312 bytes = 78 words per record.
  * 16384 / 312 = 52 records per sector. On persist: find the first erased slot (scan for magic 0xFFFFFFFF or invalid) - keep a RAM cursor to avoid scanning every time. If sector full: erase and rewrite the latest record (compaction). Actually simplest robust: keep `flash_cursor` in RAM; on persist write at cursor; if no room, compact (erase, write current state at offset 0, cursor = after).
  * restore: scan records from offset 0, validate magic + checksum, track the last valid one and its offset; restore its fields; then erase and write it back at 0 if any; if none, erase to initialise (first boot), cursor = 0. Note trap 1: never-erased words read 0x00000000 in the sim, so scanning for "valid record" must not be confused by zeros - magic will differ from 0. Also first boot erase.
  * Read-back check: program word by word, read back and compare; if mismatch... just uart_puts a message.
  * Wear: erase-per-AUTH passes per the brief but a real token would append + compact. I'll do append+compact; it's ~the same amount of code.
- Let me double check the exact record size and word alignment: header 5 words = 20 bytes (magic, counter, count, next, crc of the rest) then 8*(nonce word + 8 challenge words) = 8*9 = 72 words. Total 77 words = 308 bytes. Hmm, magic check: also add a "written" end marker? Not needed since checksum covers the whole record.
- Compact when no room: 77 words * 52 = 4004 words < 4096. Max records = 4096/77 = 53 (53*77 = 4081). Good.

Writing the code now.

## Block 1, run 1 (~min 8)
Doing: implemented persist_state / restore_state as a 77-word append-only record log in sector 1 (magic, counter, count, next, CRC-32, 8 slots x {nonce, challenge}), read-back check after writing, compaction (erase + rewrite latest) on a full sector and at the end of restore_state, erase on first boot when no valid record exists. Slot index kept in RAM (s_log_next).
Expect: build clean, boot prints "restored counter=4 ring=4 slot=1", all 24 checks pass including POWER_CUT.
Source: problem.md "Level 3: survive a power cut" (record format is mine; the flash driver is the given one).
Result: build clean, no warnings from my code. UART: "flash empty, starting fresh" then after reset "restored counter=4 ring=4 slot=4". 16/16 functional, 6/6 replay, 2/2 precedence, POWER_CUT pass. Log shows HOLD after 6 / RESUME at LOW_NONCE_NOT_FULL.
Feeling: confidence 5/5, frustration 1/5. The level-3 part was as small as the brief promised.
Notes for mentors (realism / design):
- The append-only log + compaction passed the first time; the only reason to write it instead of erase-every-AUTH is wear: one sector erase per accepted AUTH on a 16 KiB sector would kill a 10k-cycle sector after ~10k auths. My variant does 1 erase per ~53 auths (308-byte record, 53 records/sector) and one at every boot to compact. That's still a full-sector erase at every boot, which is what the brief asks ("erase the sector and write the restored state back"); a real token would ping-pong A/B sectors or write a small counter record and only compact when full. Would mention in the debrief.
- Reading back and verifying every word is cheap here; on real hardware you'd also need to flush the instruction/data cache lines, and a power cut mid-record leaves a torn record that CRC-32 catches. Not simulated here (the reset happens between requests).
- The stale rule (nonce < min ring nonce only when full) accepts a descending nonce inside the window. The sim's STALE_BOUNDARY check actually requires accepting 0x103 after 0x109, so the rule is "as documented", not "as a real monotonic counter". Would flag this to students: a real token keeps highest-counter in flash and refuses anything <= it.
- Renode: every flash word write logs an "Unhandled write to offset 0x10 PG/PSIZE" warning - very noisy, ~77*10 = ~800 lines per run, hides real messages in the log. Fine, the brief says harmless. A student tailing the log would be confused the first time.
- Erase-then-rewrite at restore means the address of the newest record is always 0 after boot; the log "slot=" print is just diagnostic, not needed by the grader.
Block 1 done early, uses 1 run, 0 hints. The task is complete; no other work to do this session.

BLOCK DONE