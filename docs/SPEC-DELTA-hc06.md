# SPEC-DELTA hc06: where the grader reads the SPEC differently or finds it silent

1. **No busy limit** (SPEC sections 3 and 5, `hc.h`). Neither text says that a design has to sleep
   between two looks: "loop period from 1 ms to 100 ms" is free and `hc_tick` is "one look at the
   plant". A right design may wait awake, so no mark-by-mark busy limit is set; the processor budget
   alone ends such a firmware, and `labkit.completion` names the busy share. A loop that polls the
   clock (`hc_now_us`) for ever costs 82 processor seconds a flight and comes to its end (`hc06-g4`,
   `e21`), so such a design has room under the budget; `k_yield()` alone does not (`e22`), and a
   plain counting loop costs no more than sleeping (`hc06-g3`, `p9spin`).
2. **Processor budget** 200 s and wall limit 600 s for each flight (not in the SPEC).
3. **A limit on what the firmware can make the plant write**: 100000 `OUT` lines and 100 `BADWRITE`
   lines a run; after that the plant counts on and writes the counts once (`OUTDROPPED n`,
   `BADDROPPED n`). The flown accepted designs write at most 25 `OUT` lines. A run with dropped
   `OUT` lines fails `run-completes` (the judge would read a stale pin state); dropped `BADWRITE`
   lines are not judged.
4. **The second flight is not flown** after the firmware ended the first; the sentence names the run.
   When the platform ended a flight the run is void.
5. **A Zephyr fault** (console) is named in `run-completes`' detail and decides nothing: the
   run completes and the checks judge the plant's log.
6. **The smoke is not byte for byte `lean`.** Its pure functions live in another translation unit and
   the harness's `main.c` calls it, so a few instructions differ, a duty or enable write lands 1 us
   earlier or later and the noise sequence of the samples diverges (`docs/TRUSTED.md`, "Calibration").
