# SlideStage: for the next image

What the round of `ss10-l1` (1 January 2027, six of six passed, five at the first judged run, all with `idle`) asks for. Nothing here changes
a check.

1. **TIM2 at a glance** in "What you get" or `renode/README.md` (four of six participants named it as the worst or the longest stop): its
   interrupt is number 28 (`TIM2_IRQn`), its clock is bit 0 of `RCC_APB1ENR`, and a table of the registers a one-tick timer needs (`CR1`,
   `DIER`, `SR`, `EGR`, `CNT`, `PSC`, `ARR`). Say that writing `UG` in `EGR` raises an update event: with the interrupt on, it is pending at
   once, also in the NVIC, and the first pulse comes immediately (one participant lost a run and 15 minutes to it).
2. Define `um` (micrometre) at its first use.
3. The name `tick` stands for the timer's count (1 to 10 us) and for the emulator's step of 20 us: give the second another name.
4. One sentence that `trusted-inputs` compares the given files, in the table of the checks.
5. May `sqrt` of the C library be used on the board: yes or no, in the row of `ss_interval_us`. Two participants wrote an integer square root
   because the statement is silent.
6. Two more sample host tests: a negative tie of `ss_steps_to_um` (-4 gives -42) and `total = 1` of `ss_interval_us`.

## Level 2

The round of `ss10-l2` (1 January 2027): six of six passed, one at the first judged run, 72 to 308 simulated minutes, SUS 52.5 to 75.

7. **The ideal stop distance as a formula**, beside R12 and R13 (asked for by two): `(v^2 - 100^2) / (2 * 20,000)` steps from speed `v`. The
   statement uses the name twice and never says it (`trusted/model/stage.py`, the two `ideal_d`).
8. **A home request has no deadline of its own**: only the 12 s after which any request is dropped. Say it beside R8 or R10.
9. **How to sample the 5 ms**: a look at the start and one at the end can miss an opening between them. The firmware may stand still on the
   first closed step and watch the switch; a pause between two slow steps breaks no rule.
10. **Two events closer than your handler is long** (one participant lost 40 minutes and blamed the emulator's 20 us step). With x and y on
    one timer the next event can be a few microseconds away. A counter that reloads by itself overflows again while the handler still
    computes (3 us here, 12 us with a square root in it): the flag is pending, the handler runs again at once and sends the pulse early.
    An interval of one tick written as `ARR = 0` stops the counter for good. The chip does both as well. Text for the statement: "Stop the
    counter in the handler or clear the flag after you set the new interval, and serve events that lie closer than your handler takes in
    one go."
11. `LOST` names the interval it saw and the shortest one the rotor follows at that speed, and the request (asked for by three).
12. An example of a line move that slips: what the minor axis does while both brake (asked for by one; two lost steps on y there).
13. The report says so when a home began with its switch already closed.
14. Four of six ask for a check that compiles `slidestage.c` without a run. In the IDE a run with a compile error ends within the build; say
    so in "How to run".
15. The processor's instruction count starts again at zero at a reset, and the `LOAD` lines of `StagePlant.cs` carry it as it is: a program that never
   sleeps and resets itself once shortly before the last `LOAD` line passes the check of the processor's idle time. TurnKeeper's
   `BusPeer.Load()` adds up and counts an interval with a reset in it as busy from end to end; do the same, with a row (`reset_hides_loop`).
