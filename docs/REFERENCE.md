# PartiSafe references and starters (build step 3)

| Tree | What it is |
|---|---|
| [reference/firmware-l1/src](../reference/firmware-l1/src) | level 1 reference: the wall, a thread per job, the report, a 10 ms restart, the held command |
| [reference/firmware-l2/src](../reference/firmware-l2/src) | level 2 reference: the same plus a 70 ms deadline, range check, 80 ms back-off, quarantine and release |
| [firmware/src](../firmware/src) | level 1 starter: stubs, with comments naming what is missing |
| [levels/2/firmware/src](../levels/2/firmware/src) | level 2 starter: the level 1 reference with `TODO(level 2)` comment lines |

`levels/*/LEVEL` hold the level numbers.

## Design

- One partition of `ps_region_size(PS_SCRATCH_LEN)` bytes on `ps_scratch` beside
  `z_libc_partition`. Before the domain is made, `ps_layout_ok` is asked once with that grant and
  the supervisor's own data (one struct) as the kept range; a refusal or a failed domain call panics.
- The thread is aborted as soon as the supervisor wakes, before the result is read: nothing can
  change the box or give the semaphore after that. The value goes into a local once.
- The fault handler notes the fault and gives the semaphore; the supervisor reports.
- Level 1 waits for ever for the signal or the fault; level 2 waits 70 ms.

## Numbers

Seeds 1..40 of each reference passed every check (run `pb05-seeds`); one graded run each scored
25 of 25 and 39 of 39, and each starter stopped at its host suite (run `pb05-grade`).

| A level (40 runs, 1 CPU) | wall s | processor s | peak MB |
|---|---|---|---|
| 1: least, middle, most | 13.9, 14.5, 15.4 | 13.9, 14.4, 15.4 | 712, 725, 771 |
| 2: least, middle, most | 30.1, 31.1, 31.7 | 30.0, 31.0, 31.6 | 832, 854, 888 |

The nearest limit is the heartbeat gap, 10207 us of 15000 (32 %); the whole margin table comes
from `trusted/tools/flown_margins.py` ([SPEC-DELTA-pb05.md](SPEC-DELTA-pb05.md)).

[typed_lines.py](../trusted/tools/typed_lines.py) `STARTER REFERENCE` counts the non-blank lines,
comments included, that the reference adds: level 1 `ps_pure.c` 50, `supervisor.c` 89 (139);
level 2 15 and 33 (48). Both are under 250.

[tests/test_reference.py](../tests/test_reference.py) holds the clean sources, the starter against
the reference, the line caps and the host suites of both reference `ps_pure.c` files.
