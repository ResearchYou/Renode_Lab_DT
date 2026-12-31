# Journal of Sofia Martins

## Block 1, start (min 0)
Read problem.md and renode/README.md. Terms I had to look up carefully:
- "quarter step": one line change of encoder; 16 per full turn. "detent" = 4 quarter steps.
- quadrature state = A + 2*B (A bit0, B bit1). Clockwise cycle: 0 -> 2 -> 3 -> 1 -> 0.
- "raw condition" = field at trip now, no memory; trip is >= for high (pressure 450, air 70), <= for low (reservoir 30, battery 15).
- priority: occlusion and air are H, reservoir M, battery L; ties go to earlier index 0,1,2,3. So `mp_priority` just returns first active index in 0..3, else -1.
- "gross edge"/"settle" are about the twin model and 500 ms limit, not something I type.
Undefined-ish terms I noted: "STAMP", "drawn plan", "void" (defined in table), "IRQ context" (I know interrupt vaguely), "SPI1" (not needed). "silence" and "ack" keys appear in input bits but level 1 rules only mention push, so I will ignore bits 2 and 3 for now.

Equations written down before coding:
- debounce: new raw != stable; start timer at first call seeing it; accept when now - since >= 30000 us (exactly 30000 accepted). If raw returns to stable, reset.
- decode: xor==0 -> 0; xor==3 -> 0 (both changed); else +1 if cur == cw[prev] with cw={2,0,3,1,0->...}, -1 if cur == ccw[prev].
  cw[0]=2, cw[1]=0, cw[2]=3, cw[3]=1; ccw inverse: ccw[0]=1, ccw[1]=3, ccw[2]=0, ccw[3]=2.

Plan for this block: write the five pure functions in firmware/src/mp_pure.c and run the host `check`. I am unsure with bit operations in C but the state is only 0..3 so a small lookup table is safer than bit tricks.

## Block 1, check 1 (~min 25)
Doing: wrote all five pure functions with lookup tables cw/ccw for decode, switch for thresholds, first-active loop for priority, and timer subtraction in debounce (unsigned so wrap is fine). Typed 38 lines, which `check` says makes the block cost 25.3 minutes instead of 20 — I went a bit over my planned pace.
Expect: all sample host cases pass.
Result: 21 cases, 21 passed, 0 failed (logs/check-01.log). Good.
Feeling: confidence 4/5, frustration 1/5. The pure functions felt like the maths part and the lookup tables made the bit order clear. I did not like that the test checks `*out` even when the call returns false, but since I leave `*out` untouched after the first acceptance it matched the expected values.
Next: in the next block write `mp_app` in medpanel.c — start by reading the pump, writing both rows with the exact 24-column format, sleeping 10 ms. I must remember `snprintf` writes a NUL so I need a 25-byte buffer and send 24 chars.

## Block 2, run 1 (~min 37)
Doing: wrote `mp_app` in medpanel.c. It polls inputs every 5 ms with `mp_sleep_us(5000)` so it always sleeps; keeps `prev_ab`, calls `mp_decode_step`, adds `delta * step` to rate and clamps 10..250; debounces push with `mp_debounce_step` and toggles step 1<->10 on accepted press only; reads the pump each loop; formats row 0 with `snprintf(buf, 25, "RATE=%3d FLOW=%3d S=%2d  ", ...)` and sends 24 chars; builds row 1 with priority and sends 24 chars; only writes a row when its text changes. Typed 55 lines, so this block costs 36.7 minutes.
Expect: build ok, host-tests ok, run-completes green; maybe encoder/step/status/alarm/priority too, but the 5 ms polling may miss fast quarter steps or my row formatting may be off by a column.
Result: run 1 failed to build: `storage size of 'push' isn't known` in medpanel.c line 9. I forgot that `struct mp_debounce` is declared in mp_pure.h, and medpanel.c only included medpanel.h. In check the host suite only compiled mp_pure.c so it did not catch this. Added `#include <mp_pure.h>` (source: compiler error).
Feeling: confidence 2/5, frustration 3/5. A silly include mistake cost a run; I should have included both headers in medpanel.c from the start.
Feeling after run 2: confidence 5/5, frustration 1/5.
Result run 2: 17/17 points, 9/9 checks passed, verdict pass. `logs/run-02.log`. Build, host-tests (229 of 229 cases), run-completes, encoder, step, status, alarm, priority all green. My 5 ms polling was enough and the row formatting was exactly 24 columns. I passed at about minute 62 of the 180-minute budget without using any hints.

BLOCK DONE