# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom, then the three stub files and their headers. Ran check on the untouched starter: 12 pass, 12 fail. The failures are exactly in twohand, valvemon, crossmon, plus the stroke/scan tests that depend on them. I recognise the C sintax fine; the CRC and XSTATE parts feel a bit much.
I wrote twohand first: window 500 ms from the first press, both latched, started flag cleared on release with need_release until both buttons released. I guessed that count of lines; typing-left says 43 typed lines already (34.4 min?! I did not expect that many, the code looked short).
Expect: twohand tests and maybe normal cycle tests go green.
Result: 18 pass, 6 fail. Twohand and the normal cycle tests now pass! Left: valvemon (2 tests) and crossmon (3), plus scan valvemon.
Feeling: confidence 3/5, relief that twohand worked first try. I did not expect typing 43 lines to cost 34 min though. Next block: read valvemon and crossmon expectations and write them compactly.

BLOCK DONE

## Block 2, valvemon (~min 58)
Doing: wrote valvemon.c: switch must equal !valve_cmd, disagreement timer from first disagreeing scan, fault after >30 ms, cleared on reset edge only if switch agrees. I used fault_ms as a flag for "already disagreeing" before the latch; a bit confusing but the struct had no spare bool.
Expect: valvemon tests and scan valve monitor pass.
Result: 21 pass, 3 fail. Only crossmon tests remain.
Feeling: confidence 4/5, but typing 30 lines cost 24 min; the pace is much tighter than I thought. Maybe I write too spread out.
Next: crossmon.c, need to build XSTATE, check CRC and sequence, compare valve decision and silence 20 ms.
BLOCK DONE

## Block 3, crossmon (~min 96)
Doing: wrote crossmon.c: build XSTATE with own connection id and incrementing seq; rx accepts when CRC/length/seq okay (resync on bad seq like the spec says); compare tracks 20 ms valve-decision conflict and 20 ms silence, latches fault; reset edge clears both. I had to squeeze lines because I hit the 50-line allowance at 53 and then 51, which felt silly — the IDE counted lines I rewrote too.
Expect: all 24 sample checks pass.
Result: pass=24 fail=0! The sample suite is green.
Feeling: confidence 4/5, happy but worried the hidden/emulated checks may find something the sample does not test. Time is already past 90 min (I was slow typing).
Next: run the full twin test on the harness and read the report carefully.
BLOCK DONE

## Block 4, first full run (~min 100)
Doing: running the twin on the complete three modules (0 typed lines this block).
Expect: sample tests passed; maybe some emulated checks fail and show what I missed.
Result: full twin passed 17/17, score 100/100, all three segments finished. Hidden native suite 31/31 too. I am honestly surprised it worked first full run; the sample tests matched the spec well. My only real struggle was the typing-line allowance and the confusing valvemon fault_ms flag.
Feeling: confidence 5/5, relieved.
Next: done, session passed.
BLOCK DONE

