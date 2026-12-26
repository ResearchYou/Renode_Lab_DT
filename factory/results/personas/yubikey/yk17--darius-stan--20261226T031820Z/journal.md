# Journal of Darius Stan

## Block 1, before run 1 (~min 10)
Skimmed the problem, looked at the record helpers. Seemed pretty straightforward like a Python dict problem: find a free slot, save the record; at boot scan slots and take the max counter, then erase and put it in slot 0 so the rest stay blank. First boot has nothing valid so erase and stay at zero. Hopefully compiles first try.
Expect: STATE_IN_FLASH green, requests after power cuts maybe green.
Feeling: confidence 3/5, tired 3/5.
Result: 32/32 green on first run! Even FLASH_WEAR says 1 erase per power-up. No compiler errors, no hints needed.
Feeling: confidence 5/5, actually proud, still tired.
Next: done, write feedback.
BLOCK DONE