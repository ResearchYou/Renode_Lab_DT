# Journal of Cristian Neagu

## Block 1, start (min 0)
Read problem and datasheet once, skimmed. Wrote the CRC loop, the 64-bit compensation formula straight from section 9, and the driver: reset write, 3 ms sleep, poll CHIP_ID, one 25-byte PROM frame, CRC check, then single-shot OS8 every 100 ms with a 7-byte raw read 5 ms later. Used absolute sleep_until for the 100 ms period.
Expect: host compile check passes; twin maybe some red on timing/values.
Feeling: confidence 3/5, frustration 1/5. Two AM, let's see green checks.
Result: check compile error, forgot #include "tm24_regs.h" (source: compiler error). Added it.
Next: rerun check.
Result: host suite all checks passed.
Next: run twin.
## Block 1, run 1 (~min 23)
Doing: full driver, check host suite green.
Expect: maybe all green or timing red; report only read first red.
Feeling: confidence 4/5, frustration 1/5.
Next: run-twin.
Result: 18/18, all green first twin run. T error 96 us, period dev 36 us, no busy reads, run B FAULT PROM clean.
Feeling: confidence 5/5, frustration 1/5. Nice, done before pizza gets cold.
Next: none, task passed.
BLOCK DONE

