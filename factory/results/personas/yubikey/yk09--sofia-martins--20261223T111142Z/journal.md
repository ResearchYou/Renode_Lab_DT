# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and firmware/main.c carefully. The starter already has all the
level 2.1 replay logic and the flash driver; only `persist_state` and
`restore_state` are empty. Good, because I do not know flash, Renode or Zephyr
(never used them back home); the problem says the driver is given and I do not
need RM0090.

What I understand literally:
- Flash sector 1 has RECORD_SLOTS slots. A slot is free when its magic word is
  0xFFFFFFFF; a valid record has magic and matching CRC-8. `record_from_state`
  snapshots counter + ring + replay_count/next, `record_to_state` loads them.
- `persist_state` is called after every accepted AUTH. It must write the new
  state into the first blank slot; if no slot is blank, erase the whole sector
  and use slot 0. On failure print with uart_puts. "Newest state never lost":
  erasing before programming is not atomic, but the problem says the cut is
  never in that window.
- `restore_state` at boot: find the valid record with the highest counter,
  load it into the globals (or leave empty state if none), print counter with
  uart_uint, then erase sector 1 and write that record back to slot 0
  (compact).
- Trap 1: a never-erased flash word reads 0x00000000, so slot blank test fails
  everywhere and we fall into the erase path — I will not assume erased flash.
- Trap 2: linker.ld `.bss > RAM AT > RAM` must stay; I will not touch it.

Words I had to check in the glossary: HID, nonce, MAC, CRC-8, guard, ring,
replay, touch, compact. Abbreviations I did not find explained: "YK-MOCK" is
only in the boot string; "PSIZE x32", "SER", "SNB", "STRT" appear in the
driver table but are hidden inside the given driver functions, so fine. "seq"
= sequence number.

Plan this block: write only `persist_state` (about 25 lines, within my 30-line
pace), run once and look for the "persisted" line after each AUTH OK, as the
problem's "How to work" section suggests. Then write `restore_state` in the
next block.

Expect for the run: firmware builds, the three power-cut checks fail for now
(no restore), but log shows a persist line after every accepted AUTH.

## Block 1, run 1 (~min 20)
Did: wrote `persist_state`: snapshot with `record_from_state`, scan slots with
`record_is_blank` for the first free one, if none erase sector 1 and use slot 0,
then `record_write`; on failure print via uart_puts and return; on success print
"persisted counter=... slot=...".
Result: built with only unused-function warnings (`record_read`, `record_valid`,
`record_to_state` not used yet — expected). 25/28 checks. Log shows
"TOKEN: persisted counter=1 slot=0" after AUTH_FIRST and slot 1,2,3 after
AUTH_101..103, so writing works. After the reset the boot printed nothing about
counter and the next AUTH answered counter=1 and got persisted to slot=4 —
exactly the three failures the problem warned about (LOW_NONCE_NOT_FULL got
counter 1 instead of 5; REPLAY_DISTANCE_2 and REPLAY_SAME_SEQ accepted because
the ring was empty). All other 25 checks pass.
Feeling: confidence 4/5, frustration 1/5. Seeing the slots go 0,1,2,3 and then
4 after reset matches my reading of the code.
Next: write `restore_state`: scan all RECORD_SLOTS for valid records with
`record_valid`/`record_read`, keep the one with highest `counter` (plus its
slot), load with `record_to_state` (or leave zeros if none), print
"restored counter=" with uart_uint, then erase sector 1 and write the record
to slot 0 (compact).

BLOCK DONE

## Block 2, before run 2 (~min 20)
Doing: write `restore_state`. Logic with equations:
- newest = argmax over slots s of { rec(s).counter : record_valid(s) } (no valid
  record -> initial state counter=0, replay_count=0, replay_next=0, ring zero).
- If found: `record_to_state(&newest)` sets auth_counter/ring; print
  "restored counter=" + uart_uint(auth_counter).
- Compaction: erase sector 1 unconditionally, then `record_write(0, &newest)`.
  If no valid record found, I leave flash alone (nothing valid to compact) and
  just print restored counter=0.
Note: I use two local `struct token_record` (~308 bytes each) on the stack;
RAM is large and the problem says struct assignment works (`memcpy` given).
A tie in counter cannot happen among records I write because each accepted AUTH
increments counter, so `>=` vs `>` does not matter; I use `>=` to prefer the
later slot in case of an old equal-counter copy.
Expect: boot prints "restored counter=4" after the reset, requests 7-9 pass
(OK counter 5, ERR_REPLAY counter 5, ERR_REPLAY counter 5), 28/28 checks pass.

## Block 2, run 2 (~min 25)
Result: compiled with no warnings. Boot printed "restored counter=0" before
the reset and "restored counter=4" after it. Compaction worked: after restore
the next persist went to slot 1 (sector had been erased and the restored
record written back to slot 0). Requests 7-9 answered OK counter 5,
ERR_REPLAY counter 5, ERR_REPLAY counter 5. Final counters: STALE_BOUNDARY -> 14,
AUTH_FRESH -> 15. Result: 28/28 checks passed, "ALL TOKEN SECURITY CHECKS
PASSED", 28 of 28 points.
Feeling: confidence 5/5, frustration 1/5. The problem was very precisely
worded for the two functions; the glossary explained almost every term, and
the two "traps" (never-erased flash reads 0x00000000, linker AT > RAM) were
stated explicitly so I did not have to think about RM0090 at all.
Things I noticed as feedback: HID, nonce, MAC, CRC-8, guard, ring, replay,
touch, compact are defined, but "HID" itself is expanded ("USB Human Interface
Device") without saying what it does; "YKMOCK1" and the boot string "YK-MOCK"
are not explained (minor); "PSIZE x32", "SER", "SNB", "STRT" in the driver
table are never expanded (I just trusted the given driver functions). The
phrase "the newest state is never lost even if the sector was full" followed
by "Erase-then-program is not atomic ... the harness never cuts power there"
was a little contradictory at first read; I understood it as: in this harness
the reset only happens between requests, so erasing first is fine.

BLOCK DONE

