# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, registers.h, control.h, actions.c and test_control.c. The glossary defines the abbreviations (PLC, HMI, VFD, RTU, PDU, NTU, EMI, SCADA, FC, T3.5, SPLIT), but there are a lot of them; I wrote the ones I need on paper. "8E1" is not explained, I assume serial format from the context. "unit 2" etc. is clear from the table.

Wrote the equations before coding:
- Level: pump state s in {0,1}, starts 0. If level_valid: if level < 1200 -> s=1; if level > 1800 -> s=0. If pump_valid and motor_fault==3 -> s=0. Output speed = 70*s.
- Chlorine: e = (80 - cl_x100)/100 mg/L; dt = (t - t_prev)/1e6 s; next = I + 12*e*dt; anti-windup: if next + 8*e > 400 and e>0, next=I; if next+8*e < 0 and e<0, next=I; I=clamp(next,0,400); out=round(clamp(I+8*e,0,400)). Invalid -> 180, next valid resets I=190, dt=0.
- Turbidity latch L starts 0, valve starts open. valid and x > 400 -> L=1. When L and valid and x < 200 continuously for 2 s -> L=0. >=200 or invalid restarts the 2 s.
- Alarms: bits 0,5,6 from sched_alarms() & mask, plus bit1=L, bit2 valid level >2200, bit3 valid level <800, bit4 valid cl <50 or >100, bit5 also fault!=0. State 2 if L, else 3 if !cl_valid, else 1.

One ambiguity for me: "first valid reading ... cl_x100 is 0.2 s old" - I do not add any delay myself, I just use the value given and dt between calls. Also in F16 "the analyzer keeps each until it was read once" means two consecutive polls return the two drawn values.

Doing: implement control_level first, run host tests, then the others. Note: I only edit firmware/src/control.c.
Result: typing-left warned I was at 107 of 60 typed lines because I rewrote the whole file with long formatting. I compacted it to 46 lines (still over the 30-line pace, block costs 30.7 min). `check`: test_modbus all pass, all five test_control cases PASS.
Feeling: confidence 4/5, relieved the maths matched the examples (192 then 194, valve 2.00 NTU stays closed, 199 reopens at +2 s). Frustration 2/5 at the typing budget surprise.
Next: one twin run to see the real plant checks.
Run 1 (~min 31): run-twin. All 47 checks PASS, 47/47 points, 12 of 12 task checks beyond starter. Seed draw level 1530 mm, storm 18.338 s, back readings 0.96 and 2.17 mg/L.
Feeling: confidence 5/5, very happy the maths worked first try. Still noted the typing budget (46 lines cost 30.7 min for a 20 min block) was surprising: the long first version nearly got rejected. Also "8E1", "0.2 s old" and the exact wording of F16 took a careful reread.
Next: session passed, write feedback if asked.

BLOCK DONE