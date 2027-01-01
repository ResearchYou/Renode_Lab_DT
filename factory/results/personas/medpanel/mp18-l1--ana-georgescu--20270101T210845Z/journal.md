# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md completely in one pass. Level 1 is a straightforward
polled panel: five pure functions, encoder decode, 30 ms key debounce, plant snapshot,
display formatting. Two unused keys (silence, ack) at this level.
Plan: implement mp_pure.c from the statement's sign table and thresholds, then medpanel.c
with edge-callback encoder decode (poll at 10 ms could miss two quarter steps between
samples) and mp_debounce_step for the push switch. Run the host check first.
Note: the starter is only a stub, no realism issue yet; no hint needed.

## Block 1, check 1
Doing: wrote mp_pure.c (debounce 30 ms window, signed quadrature, thresholds, priority
lowest active index) and medpanel.c (edge IRQ accumulates encoder quarter steps, 10 ms
poll, whole-row writes only on change, push debounced with mp_debounce_step).
Expect: host cases build and pass.
Result: 21/21 passed, exit 0. Typing 130 lines this block, so the block is charged 32.5 min.
Next: run the twin once to see the panel log and checks.

## Block 1, run 1 (~min 33)
Doing: no code change; first twin run of the complete implementation.
Expect: all checks green if edge IRQ and 10 ms poll sit inside the 400-500 ms limits.
Feeling: confidence 4/5.
Result: build/host/trusted/run/status/alarm/priority green; encoder and step red. Rate only moved
+4 over turn 1 4 -> encoder decode is right, but step stayed 1, so push never toggled. Also my
step logic was level-based (1 on release) instead of toggle-on-press. Changed to poll PC4 directly
in the main loop and toggle the step only on the debounced press transition.
Next: run the twin again.

## Block 1, run 2 (~min 32)
Doing: PC4 read directly in the 10 ms loop; toggle step on debounced 0->1 only.
Expect: R15 green and rate moves by 10 per quarter step after the push.
Result: 17/17, all 9 checks green. Fixed 2, broke 0.
Feeling: confidence 5/5. Solved in 2 runs, no hints. Note for mentors: the trap is the step
being a toggle on press, not a level; my first version reverted to S=1 on release. Also the
push switch's bounce was visible in the log and the 30 ms window handled it cleanly.
Realism notes: PC2/PC3 (silence, ack) sit unused at level 1; that is fine but students may
wonder. Encoder A/B bounce matches real mechanical switches; IRQ decode with bounce summing
needs both-lines-changed=0. No blocked items.
BLOCK DONE