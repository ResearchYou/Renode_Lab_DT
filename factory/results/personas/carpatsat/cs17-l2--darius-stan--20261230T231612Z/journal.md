# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed the problem for the examples/check names. First time seeing this C firmware, lots of text. I get that planner.c, record.c, fault.c are the three empty ones I need to fill (source: problem.md "What to write").
Wrote planner.c: predict charge at eclipse with payload off, reserve 20 points (need 80.4 %, switch on at 84.0 % for hysteresis) (source: problem.md "Energy planning"). Used the array power and seconds of sun left.
Wrote record.c: both copies same generation, CRC over first 12 bytes; load picks valid higher generation (source: problem.md "The record over a power cut"). Did a compact version to stay near the typing pace.
Still need fault.c (latch-up and ADCS silence). Did not run yet, expect host tests to fail until fault.c is written.
Feeling: confidence 2/5, energy 2/5. Tired, mostly skimming.
Next: write fault.c and submit to the twin.
BLOCK DONE

## Block 2, run 1 (~min 32)
Wrote fault.c with a counter for 3 EPS reports over 4.0 W, payload off 2 s, and ADCS off 1 s after 500 ms without rate report (source: problem.md "Faults" and fault.c comments).
Submitted. Most checks green, 104/104 host tests. Two red: R15 ADCS off only 50 ms, and R3 rate=0 at end. Figured the bug by reading the report: my ADCS off timer got cleared when the EPS report showed the switch actually off (source: run-01 report). Changed one condition so the timer isn't cleared while active.
Result: run 2 all 16 checks green, 34/34, payload 53.1% of best, floor 60.9%.
Feeling: confidence 5/5, relief 5/5. Cool sim, not bad for first C.
Next: done.
BLOCK DONE

