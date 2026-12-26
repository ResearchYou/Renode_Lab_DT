# Detector bench (qn18 part 2)

The bench is a second short Renode run in the same pod, on one stm32f4_disco board, with no
`QnAccel` and no radio. It links the participant's `src/quakenet.c` and `include/` headers exactly
as the station firmware's `CMakeLists.txt` does (`src/quakenet.c` plus the headers), and its
`main()` replaces the participant's `main.c`. It calls what the station's `process_sample()` calls
on every sample: the two band-pass sections `qn_biquad_step(&dn.bp2, qn_biquad_step(&dn.bp, z_mg))`,
`qn_health_step`, `qn_pd_step` (level 2) and then `qn_detector_step(&dn, z_bp)`. It prints one line
per trace with the sample index of every pick (`detector.pick_n`) and `BENCH done traces=8`:

    BENCH trace=0 picks=none
    BENCH trace=1 picks=3073
    ...

`trusted/tools/bench.py` builds a host model of the same loop (`trusted/bench/host_driver.c` plus
the participant's `quakenet.c` with `__arm__` -> `QN_SIM_ARM`, so the target branches are taken as
in `tests/sim`). `fly.py` uses it as the same check; `tests/bench/test_bench.py` compares the host
model with the bench firmware's own loop at seeds 1, 2 and 3 both levels, and the ARM bench run
`qn18-bench-eq` (level 1 seed 1 to 3 and level 2 seed 1 to 3) printed the same lines as the host
model in all six cases.

## Traces (`trusted/gen/bench_traces.py`)

The traces are drawn after the build from the run's seed (`quakenet-bench-<level>-<seed>`) and
cannot be known when the participant writes the firmware:

| | |
|---|---|
| count | 8 traces |
| rate and length | 100 Hz, 60 s each (6000 samples, 14-bit steps, i16) |
| kinds | 4 event + disturbance, 2 disturbance only, 2 event only |
| P arrival | 15.0 to 50.0 s (end minus 10 s); at least one event-only trace has its P before 28 s |
| disturbance (level 1) | truck (F1, 14-18 Hz 10 mg), pump (F9), lid (F10); cycles 2 each |
| disturbance (level 2) | truck (F1), knock (F8 0.5 s 2-3 Hz); cycles 3 each |
| event + disturbance | ends 11 to 40 s before the P; the lid ends in 5 to 9 s before the detector compares (10 s), the other kinds start after 10 s |
| noise | level 1 draws `NOISE_FLOORS_G` (0.60 to 1.20 mg); level 2 draws a site gain 0.4 to 2.0 and noise 1 mg x gain, as the network draw does |

A candidate trace is used only with the margins `draw_run.py` asks for: an event trace needs the
specified detector's answer to have exactly one pick, within `QUALIFY_MS` (75 ms) of the P; at level
2 the P holds the ratio at or above 4.0 for at least `MIN_P_RUN` (187) samples and no pre-P run is
above `MAX_KNOCK` (105); a disturbance-only trace needs no pick at all, and a level 2 knock must
hold the ratio for at least `MIN_KNOCK` (97) samples so level 1's 51-sample rule would pick it.
The check tolerates 100 ms (10 samples) against the model and fails any extra or missing pick.

## How the traces reach the firmware

Chosen: a generated binary loaded into the board's flash by the Renode script
(`sysbus LoadBinary @bench_traces.bin 0x080E0000`), read at `BENCH_DATA_ADDR`. Format: u32 magic
`0x514E4243`, u32 ntrace; per trace u32 n, i16 steps[n], padded to 4 bytes. For the measured
level 1 seed 1 traces that is **96,040 bytes**, inside the free flash window
`0x080E0000..0x080FC000` (114,688 bytes; the role word is the last 16 KiB). The bench ELF is
**26,220 B** of flash and 24,256 B of RAM (`west build` size output of `qn18-spike3`). The flash
route needs no feed protocol or pacing; a UART feed was not built, and the measured cost below
includes the LoadBinary.

## Measured cost (spike)

`qn18-spike2`/`qn18-spike3` (level 1 reference, seed 1, `qn18-spike3` with run_for 5 s and
`qn18-spike4` with run_for 2 s):

- Build of the bench ELF with `west build -p always` and an unused cache dir: **18.4 s** wall.
- Renode wall with `RunFor 5` virtual seconds: **9.5 s**, all 8 trace lines and `BENCH done`; with
  `RunFor 2` it stopped after 5 traces (6.5 s), so the loop needs between 2 and 5 virtual seconds.
  The grader uses `RunFor 6` (about 10.6 s measured by the same slope; under the 60 s limit).
- The six equality runs of `qn18-bench-eq` (three seeds per level, after two builds) took 100.3 s
  of command time in one pod; the reference level 1 seed 1 Renode run was 9.5 s wall, timings
  include Renode start-up.

The trace count and lengths were not shortened: 8 traces of 60 s are the minimum the brief names
and the Renode run stays well under 60 s.

## Final measured cost on the rows

The Renode bench run in the graded rows (reference at seed 1, both levels, `RunFor 6`) took
**10.628 s** (level 2) and the reference level 1 row of the l1 batch (see `qn18.md`) about the same;
all 8 trace lines and `BENCH done` printed (10 lines of log with the Zephyr boot banner), 96,040
bytes of trace data loaded to flash, with the 26,220 B bench ELF. The network Renode run in the
same level 2 row took 359.614 s wall.
