# uv08 prediction (written before any uv08 pod and before the reference's C)

Read for it: SPEC 1 to 5 and 7, `corridor.py` (`Controller`, `evaluate`), uv06/uv07 reports, `TRUSTED.md`.
Host model, `Plant(seed, level=1)` seeds 1..20, worst over the 80 controller-runs (measured today):

| metric | host | limit | twin c3 (on time), predicted | twin c0..c2 (late), predicted |
|---|---:|---|---:|---:|
| startup_latency ms | 10.5 | 500 | <= 2 | <= 2.5 |
| startup flash ms | 1500.4 | 1000..2500 | 1499.0..1501.0 | 1499.0..1501.0 |
| startup all-red ms | 500.1 | 300..800 | 499.5..500.5 | 499.5..501.0 |
| yellow_dev ms | 0.09 | 15 | <= 0.15 | <= 0.6 |
| allred_dev ms | 0.03 | 10 | <= 0.1 | <= 0.5 |
| min green ms | 1593.5 | >= 1000 | 1593 +- 1 | 1593 +- 1 |
| split_dev ms | 0.98 | 30 | <= 1.2 | <= 1.6 |
| cycle_dev ms | 2.90 | 20 | <= 3.0 | <= 3.5 |
| ped delay, cycles | 0.536 | 1.0 | 0.54 +- 0.01 | 0.54 +- 0.01 |
| walk_dev ms | 0.09 | 15 | <= 0.15 | <= 0.6 |
| clear_dev ms | 0.31 | 10 | <= 1.0 | <= 1.4 |

- Where the twin differs: the 500 us tick and 1 ms control loop quantise in local time (under 1 ms);
  lateness on c0..c2 adds up to 0.4 ms to one edge of an interval and does not accumulate (absolute
  sleeps); Renode's SysTick 10 ppm is 0.1 ms per 10 s; bounce moves only the accept time (25 ms window
  in both). The crystal error (150..300 ppm) dominates cycle_dev as in the host.
- Tightest limit: pedestrian service delay (0.54 of one cycle, margin 46 %), set by the draw and the
  placement, not by the platform. Tightest platform-affected one: clearance, margin about 85 %.
- Presses served equal presses drawn. The smallest gap the firmware sees between two interrupts:
  >= 600 us on c0..c2, >= 1000 us on c3; no edges merged, so interrupts equal planned edges.
- All 20 seeds pass on all four controllers.
- Typed lines (non-blank, non-comment) against SPEC 1: `seq.c` 90 (95), `frame.c` 40 (45),
  `plan.c` 18 (15), `control.c` 75 (40); total about 220 (195), the control loop over.
- A 60 s run: wall 80..110 s, peak RSS 2.0..2.6 GiB; ten seeds and one build in a pod under 20 minutes.
