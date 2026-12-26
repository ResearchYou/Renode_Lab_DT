# Journal of Cristian Neagu

## Block 1, start (~min 0)
Sat down, skimmed the problem (source: problem.md). It's four small C files with stubs, all the logic spelled out in the headers. I've done enough Go bit packing to knock this out fast: CCSDS header big-endian, TC checks in the listed order with the counter window diff, mode machine with the counters, HK fields from the struct. Typed all four files in one pass, compact.
Expect: build and host tests green first try, maybe one bench check red on the mode timing.
Feeling: confidence 4/5, frustration 1/5. Pizza is getting cold.
Next: run-twin.
Result: PASS all 11/11 checks, 24/24 points, first run. Host suite 66/66. The twin sat in queue for 14 minutes before running, which was the only annoying part.
Feeling: confidence 5/5, frustration 2/5. Done before 3 a.m., back to pizza.

BLOCK DONE