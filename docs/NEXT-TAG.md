# For the image after aql29

From the rounds `aql29-l1` and `aql29-l2` (1 January 2027): twelve of twelve passed, **all at the first judged run**, no hint, 28 to 66
minutes at level 1 and 30 to 61 at level 2. The same as on `aql27`. The sample suites already hold every rule, so a green suite is a green run.

1. **The levels no longer separate anybody.** Two sessions ask for more of their own accord. Whether the sample suite gives less away (the
   boundaries, the order of retry and busy) or a level 3 asks for something the suite cannot show is open: a question for the
   scenario, not for a sentence.
2. Level 1, after an over-temperature fault: "it needs a new level below 1200 mm" is read in two ways. Say that the same low reading starts the pump again once the
   fault is gone.
3. The rounding in the PI step: name it (half up, as the example has it).
4. Level 2, `F16`: "190 + 8 * error" has no unit; say error in mg/L and that 190 comes from the integrator after its reset.
5. Level 2: the probe of an offline unit counts from the last request of the probe before; an exception answer, busy included, is an answer for the online
   state.
6. The words: `clt` and `ds` in the list of checks, echo, exception, `F4`/`F10`/`F16`; registers in x100 and x10 units beside one value.
7. "Run `firmware/tests/run.sh`": in the sessions this is `check`; the brief of the next round should say so (not the image).
