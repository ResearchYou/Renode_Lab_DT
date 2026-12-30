# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then control.c and control.h. There are four stubs to fill.
I know C but the PI and the latched valve are new to me; the formulas are written in the
statement so I will copy them exactly. Starting with control_level, then interlock and
alarms, then the chlorine PI. Expect host tests to show which pieces are still wrong.

## Block 1, check 1 (~min 20)
Typed all four functions. I squeezed some statements onto one line to stay inside the block
budget; it looks less pretty but compiles. `check` shows all frame tests and all five sample
control tests PASS. Feeling: relieved 4/5, confidence 3/5 because the sample tests are small.
Next: run the twin and read the report for timing/fault issues.

## Block 1, twin run 1 (~min 36)
Ran the twin. Result: 47/47 points, 12/12 task checks pass — everything passed on the first
twin run! The report says the valve closed 33 ms after 4.00 NTU, reopened at 28.21 s after
2 s below 2.00 NTU, chlorine settled at 80 x100, and anti-windup held 35 mL/h. Feeling:
very happy and a bit surprised, confidence 4/5. Nothing left to fix.
BLOCK DONE

