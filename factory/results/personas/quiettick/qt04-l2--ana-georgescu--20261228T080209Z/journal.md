# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md once, skimmed meter.h, meter_io.c and the starter app.c.
Starter is the level 1 ticked-kernel design: k_poll with a k_timer per grid instant. Level 2
needs tickless kernel (app.conf), a constant-time ISR (existing atomic_add on meter_pulses_take
looks fine, ~80-100 instructions), a grid change that keeps the next old instant as new origin,
and the period command handler in app.c rescheduling the timer. Also suspicious: starter ignores
METER_CMD_PERIOD in answer(). Arg is in ms, so multiply by METER_TICKS_PER_MS.
Realism note for the debrief: the "empty loop free" note is an emulator artifact; on nRF52 a
WFE/SEV or k_cpu_idle would be needed, and 2300 instr/s asleep is not a real current figure.
Next: implement, run host tests via run-twin/check.

## Block 1, check (~min 2)
Changed: meter_grid_change sets origin = meter_grid_next(g, now), period = period_ticks;
app.c handles METER_CMD_PERIOD after sending the answer: meter_grid_change with now =
k_uptime_ticks(), arg * METER_TICKS_PER_MS, then k_timer_start(abs grid.origin).
app.conf: CONFIG_TICKLESS_KERNEL=y.
Result: check 23/23 PASS. Good.
Next: run-twin to see idle-cost, pulse-cost, period-change, answer-deadline.

## Block 1, run 1 (~min 6)
Result: run-twin seed 837989410, 12/12 checks, 26/26 points, PASS in one go.
Idle cost, pulse cost, period change and answer deadline all passed; host test 53/53.
Feeling: confidence 5/5, frustration 1/5. Task was straightforward for anyone who knows Zephyr
tickless k_timer/k_poll; the only trap is forgetting to reschedule the timer on command 2 or
using relative instead of absolute ticks. Realism: tickless + k_timer ABS is exactly how I would
do it on nRF52. The meter_io "pulse line masked until meter_pulses_take" is a bit artificial
(the IRQ handler expects the callback to call take synchronously), but documented. A novice
could easily put a k_sleep/work item in the pulse callback and blow pulse-cost. The "make at
least half the reads" wording in idle-cost is vague; here it passed with full grid reads.
Mentor notes: explain absolute timeouts (K_TIMEOUT_ABS_TICKS) vs k_timer relative periods,
why tickless needs no periodic tick, and why command 2 must be answered before/while changing
the grid and must reuse the next old-grid instant as new origin. Also note "empty loop not
counted" is an emulator quirk; real firmware must block. Done early; no hints used.

BLOCK DONE