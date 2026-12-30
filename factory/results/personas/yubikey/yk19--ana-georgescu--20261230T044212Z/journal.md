# Journal of Ana Georgescu

## Block 1, pre-run 1 (~min 8)
Read problem.md and main.c completely once. Straightforward append-only log in sector 1:
persist writes the next blank slot, restore scans all 53 slots and loads the highest valid
counter. First boot needs an erase because the simulator reads 0x00000000, so restore erases
when no valid record exists. 15 records in the whole run vs 53 slots -> no compaction needed,
wear well under 2 erases per power-up. Note for realism: a real part reads 0xFF after erase,
and erase+write is not atomic — in a real product I would use two sectors or a journal-idx
header with a CRC over the whole sector; also `flash_program_word` leaves FLASH_SR error flags
uncleared, which on real STM32F4 would make the next operation fail until SR is cleared.
Expect: all 32 checks green on the first run.
Typing check: persist + restore ~65 lines, within the 80-line pace.

## Block 1, post-run 1 (~min 14)
Result: 32/32 green on the first try, verdict pass. Erases per power-up 1, 0, 0.
Wear accounting matches my prediction: one erase at the fresh boot, none afterwards.
Feeling: confidence 5/5, frustration 1/5. Clean, well-scoped exercise.
Mentor notes:
- Starter API misuse/realism: flash_wait_idle reads FLASH_SR error bits but never clears
  them, and flash_program_word never clears EOP; on a real STM32F4 the sticky SR flags
  would make later operations report failure. Also FLASH_CR is assigned wholesale
  (wiping other bits) instead of masked, which a real RM0090 flow avoids.
- The simulator's "never-erased sector reads 0x00000000" is a deliberate trap; students
  who only check record_valid/blank without erasing on first boot will be stuck. Explain
  that real erased flash is 0xFF and that erased != blank in this model.
- Real product: erase+write not atomic, single sector only copy — a power cut between
  erase and write loses the state. Two-sector ping-pong or a boot-count/sequence header
  with compaction would fix it.
- Students will likely struggle with: choosing the newest record (highest counter, not
  last slot), treating invalid non-blank slots as free, and wear counting if they erase
  on every persist.
- Suggest stating in the brief that the 28-request run fits in 53 slots so compaction is
  optional; the hint ladder's "compact at boot" may send students down an unnecessary path.
BLOCK DONE

