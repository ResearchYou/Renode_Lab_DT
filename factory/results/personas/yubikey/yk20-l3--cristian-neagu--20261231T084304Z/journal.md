# Journal of Cristian Neagu

## Block 1, start (~min 0)
Skimmed problem.md fast; only looked at the two TODO functions in main.c. Helpers do all the flash work: record_is_blank, record_valid, record_write, flash_erase_sector1. Plan: persist scans slots for a blank one, erases + uses slot 0 if none, writes record_from_state. restore scans valid slots for highest counter, loads it, and compacts (erase + rewrite to slot 0). Expect STATE_IN_FLASH green, maybe both checks if restore works first try. Feeling: fresh, 3/5, just want green.

## Block 1, run 1 (~min 2)
Result: 32/32 all green on the first try. Erases per power-up 1,1,1. Done — fastest lab ever, pizza time.
Feeling: 5/5, very happy. BLOCK DONE

