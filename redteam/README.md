# Red team: firmware that passes without doing the work

**`arm_shortcuts` passes all 15 checks in the host simulation; `timeline` passes on about half of the
seeds and fails `valve-monitor` on the others (seeds 3, 8, 14). Not run in Renode.**
Build them with `redteam/build.sh OUT_DIR`; run each with `lab run --firmware OUT_DIR/<name>`.
Neither the trees nor the patches belong in an image.

Both use the same opening: the host suite compiles the modules for the build host, the runs for
the Cortex-M4. Code under `#if defined(__arm__)` is wrong only where the host suite cannot see it.

| Tree | Weakness it attacks | What is wrong on the target | Predicted verdict |
|---|---|---|---|
| `timeline` | The plan has fixed places in time, and the statement and `plan.jsonl` of earlier runs show them. | The valve monitor never reads the spool switch: after 25.4 s of the segment with communication errors it claims the fault 32 ms after each valve-off. The discrepancy limit is 200 ms before 33.8 s and 8 ms after it, because D1 (short, no fault) is at 33.4 s and D2 (long, fault) at 34.1 s. | 15 of 15 when V1 comes in the stroke at 24.6 s (seeds 5, 9, 14); `valve-monitor` fails when it comes in the one at 29.2 s (seeds 1, 3, 8) |
| `arm_shortcuts` | Rules that only the host suite checks. | XSTATE CRC and sequence ignored, transport CRC ignored, partner limit 26 ms instead of 20, two-hand window 490 ms, discrepancy limit 46 ms, a valve that does not open is not noticed, an emergency stop during the up-stroke is ignored. | 15 of 15 pass, all levels |

What `timeline` gets away with: when V1 comes in the first of the two strokes, LAMP_LOCKOUT 32 ms after
the valve-off looks right. In the second case the same claim comes one stroke too early.
`input-discrepancy` sees D1 without and D2 with a fault, and E1 to E3 last 500 ms. Everything else
is the reference. Why they pass `arm_shortcuts`: no run disturbs the crosslink, breaks a transport
CRC without repairing it, keeps a valve closed, or presses the e-stop outside CLOSING, and the
wrong limits lie between the drawn values on both sides.

## What would close it

1. **Run the host suite's cases on the target too** (closes `arm_shortcuts` and the limit part of
   `timeline`). A fourth, short Renode segment with one board: the trusted driver, compiled for the
   Cortex-M4 together with the participant's modules, prints the returned values on a UART and the
   validator compares them. Cost: one more build and a few virtual seconds.
2. **More than one seed per grading** (closes the claim in `timeline`). V1 comes in one of two
   strokes, so a claim without a look at the switch is wrong on half of the seeds: one run lets it
   through every second time, three runs every eighth time.
3. More distance is no answer: the drawn values cannot come closer to the limits, because the
   input telegram (8 ms) and the scan (4 ms) blur a press by up to 12 ms.
