# Journal of Ioana Popescu

## Block 1, before run 1 (~min 0)
Read problem.md section by section. The three modules are empty; I copied the style from starter.
Planner: I used the "payload off" prediction from problem.md "Energy planning": soc + charge still
to come from array minus base+ADCS loads, needed 60.4 + 20 reserve = 80.4 % (source: problem.md).
Record: both copies written with same new generation, CRC over first 12 bytes; load picks higher
valid generation (source: record.c contract comment).
Fault: count 3 consecutive EPS reports > 4.0 W for latch-up, keep off 2.1 s; ADCS off 1 s when no
rate report for 500 ms while switched on (source: fault.c comment + problem.md R14/R15).
Expect: builds; host tests maybe pass; bench maybe latch-up/adcs issues.
Feeling: confidence 3/5, anxiety 3/5 - lots of numbers.

## Block 2, after run 1 (~min 34)
Result: 104/104 host cases right! Build ok, record survives both cuts (R13 green), planner kept charge
high (R11 52.7 %). But payload yield only 10.5 % of best (3 s, best 28.7 s) and latch-up failed
(7923 ms), ADCS recovery failed, R3 rate=0 after silence/cut.
I think fault.c is still the empty starter - I ran out of block typing allowance and reverted it.
The payload did run in sun 2 until the latch-up (pay_w=64) and nobody cut it, so the fuse/fault
logic is missing. Next block: write fault.c first, then rerun.
Source: report "R14 FAIL ... payload left on", "R15 silent ADCS not switched off".
Feeling: confidence 2/5, frustration 3/5. Starting to understand the pieces though.
BLOCK DONE

## Block 2, before run 2 (~min 31)
Wrote fault.c: three consecutive eps_new reports with payload_w10 > 40 -> payload off 2100 ms;
ADCS with switch bit on and no rate_new for 500 ms -> adcs_off for 1000 ms, then 500 ms grace.
Expect: R14 and R15 green, R3 fixed too (ADCS answers after recovery).
Feeling: nervous, 31 lines cost 24.8 min this block.

## Block 2, after run 2 (~min 36)
Result: ALL 16/16 checks green, 34/34 points, verdict pass! Payload yield 65.7 % of best, floor
59.2 %, latch-up cleared in 16 ms, ADCS recovered, R3 green too. The fault module was the missing
piece for R3 as well because the silent ADCS never came back before.
Source: report shows all PASS.
Feeling: confidence 5/5, relief 5/5. I would not change anything now.
BLOCK DONE