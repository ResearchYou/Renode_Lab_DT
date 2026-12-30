# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md (level 3: TODO 3 inputs.c and TODO 8 pg_scan in scan.c). Read all module headers and the given .c files. Wrote the pair truth tables in my notes:
- ESTOP/OSSD equivalent: healthy = (1,1); open = (0,0); disagreement = bits differ.
- Two-hand antivalent: pressed = (NO=1, NC=0); released = NO=0 (NC 0 or 1); disagreement = both 1.
- Discrepancy condition: (now - t0) > 50 ms; exactly 50 tolerated. Stop immediately when !(ESTOP1 && ESTOP2) or !(OSSD1 && OSSD2).
- Reset clears a latched pair only on falling edge (prev=1, now=0) after open then closed valid.
Some words I looked up in the glossary: OSSD, PDU, spool switch, antivalent, passivation, reintegration. "Type IIIC" is not explained anywhere; I assume it just means the ISO two-hand rule in the glossary.
Baseline `check`: 16 pass, 8 fail (inputs 3, stroke/scan 4, scan valve monitor 1).
Next: implement inputs.c first, then scan.c.

## Block 1, check 2 (~min 20, typed 60 lines)
Doing: implemented inputs.c (equivalent/antivalent pair evaluation, 50 ms discrepancy with strict >, immediate stop for ESTOP/OSSD, latch + open/closed clearing on RESET falling edge).
Result: `check` now 19 pass, 5 fail. All three input checks now PASS. Remaining fails are all in pg_scan/stroke/crossmon/valvemon.
Feeling: confidence 3/5, frustration 2/5. I typed 60 lines, which already costs 40 minutes of my session; I need to be more economical in the next block. The pair logic feels solid.
Next: implement pg_scan() in scan.c, keeping it compact.

## Block 2, check 6 and run 1 (~min 60)
Doing: implemented pg_scan() (watchdog poll, inputs, two-hand, reset edge to all modules, valve monitor armed after spool/down, stroke input, outputs, crossmon compare, send_due). `check` 24/24 PASS. Ran `run-twin`: 15/17 checks passed (89/100). Failed E1-E3 and X1 in segment E: after the first stuck-input fault the press never restarted ("reset after the fault before it moved nothing"). Native temporary replay of an input fault recovered fine, so I looked at the ignored two-hand start: I called pg_twohand_init when a start arrives while LOCKOUT/SAFE or partner locked, so the ignored start is not consumed and a held start can take effect after reset. Sample check still 24/24.
Feeling: confidence 3/5, frustration 3/5. I lost time debugging E; I should have inspected the report evidence (`output/report.html` has all logs) earlier. Reading the logs also calmed me: P and N are fully green.
Next: run the twin again to see if the two-hand-start/rearm change fixes E.

## Block 3, four twin runs (~min 80)
Doing: tried several variants of the two-hand start that arrives while the channel is LOCKOUT/SAFE. Read `output/report.html` node logs (P tail showed locked_start pressed 35.305 s released 35.553 s, reset pulse 300 ms). Variant `pg_twohand_init` on ignored start fixed E1-E3 in two runs (16/17, 95/100) but X1 still failed: plant log at X1 showed the ram stopping from p~289 mm, valves off before the halt. With no `pg_twohand_stop` on `aborted`/`faulted` and `pg_twohand_stop` on ignored start now in place.
Feeling: confidence 3/5, frustration 4/5. I have spent many runs on the same E/X1 interaction; I should verify the next run carefully against the exact recovery timing.
Next: run `check` then the twin with the current `pg_twohand_stop` variant (no extra stop on aborted/faulted).

## Block 4-5, runs 2-13 (~min 120)
Doing: many twins. Best was always the variant that re-arms the two-hand module with `pg_twohand_init` when a start arrives while LOCKOUT/SAFE: E1-E3 all PASS, X1 still fails because at X1 time the plant log shows RETURN upstroke (p~264 or 84 mm, v=-300) not closing. Tried stop instead, conditional TDC, extra stop on abort, fault-type hybrid: each either broke E recovery or still failed X1. One run failed native-suite because of unused variable; fixed and `check` 24/24.
Current code: on ignored locked start, init twohand only when TDC bit is off, otherwise consume; removed unused th_fault; sample suite green.
Feeling: confidence 2/5, frustration 5/5, only 3 runs left. The X1 failure is a timing/phase problem after E2 recovery, not a safety-reaction problem.
Next: run the twin with the current TDC-conditional variant.

## Block 6, last three runs (~min 140)
Doing: restored the `pg_twohand_init` on ignored LOCKOUT/SAFE start variant; also tried TDC-conditional and TH-fault STOPPED variants.
Result: best result remains 95/100 (16/17): everything passes except `channel-loss` X1, except some seeds where E recovery also misses. Seed 1486733495 gave 89/100 with E1/E3 and X1 missing closing strokes. No twin runs remain.
Feeling: confidence 2/5, frustration 5/5. The remaining failure is a two-hand recovery timing interaction after the E faults, not a logic error in the pair checks (native suite 167/167 and sample 24/24 both green).
BLOCK DONE

