# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first: mp_io.c gives us the pins and pump registers, mp_pure.c is just stubs. Skimmed problem.md after: five pure functions (debounce 30 ms, quadrature, alarm thresholds, priority) and a 5 ms poll loop showing RATE/FLOW/S on row 0 and ALARM on row 1. Nothing exotic. Wrote all of mp_pure.c and medpanel.c in one shot: table-based quadrature, 5 ms polling loop, push debounced with the 30 ms helper, step toggles 1<->10, rate clamped 10..250, both rows written only on change.
Expect: host suite green; twin maybe green on first try if the plant's quarter steps are spaced enough for a 5 ms poll.
Feeling: confidence 4/5, frustration 1/5.
Next: run check.
Result (check): 21/21 host cases pass first try. Good.
Next: run-twin.
Result (run 1): 9/9 checks, 17/17 points, passed on the first twin run. Encoder, step, status, alarm, priority all green. The 5 ms poll and table decode were enough; no extra quarter steps, no lost ones. Took ~23 minutes of session time because I typed the whole thing in one block.
Feeling: confidence 5/5, frustration 1/5. Honestly a bit too easy for a "hackathon"; the actual embedded part is 50 lines. Zephyr Kconfig/devicetree never really bit me because mp_io.c hides all of it — I still don't know Zephyr devicetree after this, which defeats my goal of putting it on my CV. In industry I'd want a proper encoder timer or EXTI capture instead of a polling loop, and the host test runner is fine but the shell sandbox in the lab is annoying when you just want to ls.
Next: write feedback. Done.

BLOCK DONE

