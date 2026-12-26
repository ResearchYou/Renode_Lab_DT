# Journal of Sofia Martins

## Block 1, start (~min 3)
Reading: problem.md, firmware/main.c, token_protocol.h, stm32f4.h, startup.s, linker.ld.

What I understand (writing it down before touching anything):
- A record is `RECORD_WORDS = 4 + 8*9 + 1 = 77` words = 308 bytes.
- `SECTOR_SLOTS = 16384 / 308 = 53` (integer division). `RECORD_SLOTS = 106`.
- Slot `s` is in sector 1 for `s < 53`, sector 2 for `53 <= s < 106`.
- Flash write order is first word (magic) to last word (`check`). A power cut in a word leaves earlier words written, that word half written, rest blank -> record invalid because magic/CRC/check incomplete. A cut in erase leaves first 1 KiB blank and the rest damaged.
- Persist invariant: before the new record is complete, a valid record with the old counter must still exist. So I must never erase the sector that holds the newest valid record.
- Restore invariant: find the valid record with the highest counter across BOTH sectors, or empty if none. Do not erase/rewrite in restore (if power fails during that erase, the only valid record is gone).

Abbreviations/terms I had to look up or that are not defined in the text:
- HID, nonce, MAC, CRC-8, guard byte, sector, torn: defined in the glossary.
- NOR flash: not defined; the table tells me the behaviour I need.
- `BSY`, `FLASH_SR`, `RM0090`: only in code comments/driver, not defined in problem.md (I will treat the driver as given).
- Wording I find ambiguous: "Erase a sector only when it is full or when the other one is." Does "the other one is" mean "the other one is full"? I read it as: erasing sector X is allowed if X is full OR the other sector is full. Also "the repetition of an erase that was interrupted" is allowed. I will keep that in mind.

Equations/plan for later:
- Keep writing records into blank slots of the sector that holds the newest valid record.
- If that sector has no blank slot (full), erase the OTHER sector (safe: newest record is in the sector I am not erasing), then write slot 0 of the other sector.
- At first boot both sectors read 0x00000000, so no slot looks blank and no valid record exists -> persist must handle "found no valid record" by erasing one sector (first erase is allowed) and writing slot 0.
- Restore scans both sectors, picks max counter.

Before changing code, doing the untouched baseline run as problem.md step 2 says.

## Block 1, run 1 (baseline, ~min 12)
Result: 13/16 as problem.md said. Failed:
- CUT_TWICE: "no valid record held counter 24" (report hint: what does boot do with the only good record before the first request?)
- CUT_IN_ERASE: "no valid record held counter 41" (report hint: which record is safe while a sector is being erased?)
- ALWAYS_A_COPY: "sector 1 was erased while it held the only record with counter 12" (report hint: write the new record before you give up the old one).

What I see in those UART logs: around counter 12 the flash write fails (cut), then after reboot restore_state() erases sector 1 and writes slot 0; the cut hits during that erase/write and the counter resets to 1. So restore_state is the main danger: it erases the only copy and then rewrites it.

Feeling: confidence 3/5 in understanding the invariant, frustration 2/5 at the ambiguous erase rule. The report hints point to the same things I wrote down, which is reassuring.

Next: implement the plan in persist_state and restore_state:
- restore_state: scan all 106 slots (both sectors), choose valid record with highest counter, load it; if none, empty state. No erase and no write at boot.
- persist_state: find highest valid record across both sectors -> its sector is current. If none, erase sector 1 and write slot 0. Else find first blank slot in current sector; if found write it; if not, erase the other sector and write slot 0 there.

Still unsure about one point of wording: at first boot a never-erased sector reads 0x00000000 so "not blank", so my "if none" branch must not look for blank slots. It just erases sector 1 (first erase is allowed).

BLOCK DONE

## Block 2, editing (~min 28)
Doing: added `find_newest(&slot)` scanning `RECORD_SLOTS` (106) slots across both sectors and keeping the valid record with the highest counter. Rewrote `restore_state` to use it: load newest if found, else explicitly set counter/count/next to 0 (empty state). No erase, no write in restore.
Source of idea: problem.md "The task" (restore must leave the highest-counter valid record in flash while it runs) and report hint 3 from run 1 ("what does your boot do with the only good record before the first request?").
Expect: boot no longer destroys the only valid record. Haven't changed persist_state yet, so I did not run the twin this block.
Feeling: confidence 4/5 about restore, still need to write persist carefully. Typed 22 lines this block.
Next block: rewrite persist_state to append to the current sector, and erase only the other sector when the current one is full.

BLOCK DONE

## Block 3, run 2 (~min 45)
Doing: rewrote `persist_state`. It calls `find_newest`; if no valid record (first boot), erase sector 1 and write slot 0. Otherwise `sector = newest / SECTOR_SLOTS`, find first blank slot in that sector and write the new record there. If no blank slot in that sector, erase the other sector and write slot 0 of the other sector. Source: problem.md rules ("Erase a sector only when it is full or when the other one is") and my block 1 plan.
Expect: all 16 checks green: old record stays valid while erasing the other sector, torn records use up their slot and the retry goes to the next blank slot, boot no longer erases.
Result: 16/16 PASS. All three failures fixed (CUT_TWICE, CUT_IN_ERASE, ALWAYS_A_COPY), no regressions. The seed changed so timing numbers differ, but all checks are green. Run 2 (logs/run-02.log, output/report.html).
Feeling: confidence 5/5, relief 4/5. The key was that each sector is a safe backup for the other: append until full, then erase only the other sector after the new sector already has the newest valid record; boot only scans and never erases.
Next: nothing required to pass; ready for feedback.

BLOCK DONE