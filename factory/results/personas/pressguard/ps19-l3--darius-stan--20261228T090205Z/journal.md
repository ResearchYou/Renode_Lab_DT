# Journal

## Block 1, start (~min 0)
Did: skimmed `problem.md` (mostly the examples/checks table — too much text), looked at `inputs.c`, `scan.c` and the fixed headers, ran `check`.
Result: 16 pass, 8 fail: `inputs` resting/discrepancy, normal cycle stroke, O8 e-stop, scan crossmon, scan valve monitor.
Feeling: confidence 2/5, confusion 3/5 — C header/struct stuff is new but the structs look like Python records. The sample test prints clear verdicts like an online judge.
Next: write `inputs.c` (the pair checks + 50 ms timer + reset clearing).

## Block 1, after inputs.c (~min 36)
Did: wrote `inputs.c` with bit checks for equivalent/antivalent pairs, 50 ms discrepancy timer, open-then-closed tracking, reset falling-edge clearing. Ran `check`.
Result: inputs checks now all PASS; 19 pass, 5 fail (stroke/O8, scan crossmon, scan valvemon — because `pg_scan()` is still the stub).
Feeling: confidence 3/5, good to see green lines. Typing 36/40 lines this block, so block costs 36 min; no room left to write scan.c now.
Next: write `pg_scan()` in `scan.c`.
BLOCK DONE

## Block 2, scan.c (~min 75)
Did: wrote `pg_scan()` in `scan.c`: watchdog, inputs, two-hand, reset falling edge to sup/inputs/crossmon/valvemon, valve monitor armed on spool/down, stroke inputs with partner LOCKOUT/SAFE gating, output bits, crossmon compare.
Expect: all sample checks pass and full twin run maybe green or shows hidden failures.
Result: sample suite 24/24 PASS. Typing was 46 lines at first, cut to 39/40 by joining lines. Full twin run next.
Feeling: confidence 4/5, surprised it worked first try on the sample. Still worried hidden suite tests edge cases.
Next: run the twin and read the report.

## Block 2, twin run 1 (seed 145812775, ~min 75)
Did: submitted `run-twin` after sample suite went 24/24.
Result: PASS all 17 checks, 100/100, 7 strokes in P, 167/167 hidden native tests. First full run worked.
Feeling: confidence 5/5. Honestly surprised since C is new; the report was huge text but the PASS lines were clear.
Next: done, write feedback.
BLOCK DONE