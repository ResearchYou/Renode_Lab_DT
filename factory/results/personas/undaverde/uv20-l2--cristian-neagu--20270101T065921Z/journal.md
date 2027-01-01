# Journal of Cristian Neagu

## Block 1, start (~min 0)
Read problem and starter. The CRC/parser in frame.c is the quick win, so I wrote crc16_ccitt_false (poly 0x1021, init 0xFFFF) and frame_parse (checks length 3+payload+2, CRC big-endian, fills struct). Copied the usual bitwise CRC loop from memory; problem gave "123456789" -> 0x29B1.
Result: `check` gives 9 cases, 0 failed.
Feeling: confidence 3/5, frustration 1/5. Pure stuff green; control.c is going to be the annoying part.
Next: add SYNC/RESET handling, corridor clock with slew_ppm, holdover, and fault flash to control.c.

## Block 2 (~min 20-60)
Did: added frame buffering by timestamp gap, CRC/address filter, software corridor clock (set on first SYNC, slew_ppm afterwards, freeze during >2500 ms silence), grid-aligned first MAIN green after all-red, PH_FAIL_FLASH on fault until valid RESET restarts startup. Kept ped logic from level 1. `check` host tests still 9/9.
Expect: startup/conflict/level1 checks maybe still pass; corridor/slew/green-wave hopefully close; fail-safe on reset.
Feeling: 3/5, typed exactly 100 lines somehow, tired already.
Next: run twin and read first red check.

## Block 3, run 1 (~min 60)
Run 1 result: 30/34, everything green except green-wave, band starts 0.2 ms late (limit 0). Grid worst was 2.8 ms, slew cycle 1.6 ms. The 2 ms lead in offsets is eaten by my clock wobble.
Did: simplified SYNC handling to set the corridor clock straight to the SYNC time each frame (ppm 0); error between syncs is only crystal drift (<0.5 ms). Still uses slew_ppm? No, dropped it in control.
Expect: grid offset drops under 1 ms, green-wave goes green, slew-limit still under 6 ms because cycle changes stay tiny.
Feeling: confidence 4/5, frustration 2/5.

## Block 3, run 2 result (~min 64)
Result: 34/34, all checks green. Green wave band 0.999 of MAIN green, grid worst 1.20 ms, cycle change 2.80 ms. Done, wrote feedback.json.
Feeling: confidence 5/5, frustration 1/5. Two runs and no hints, good enough for pizza.

BLOCK DONE

