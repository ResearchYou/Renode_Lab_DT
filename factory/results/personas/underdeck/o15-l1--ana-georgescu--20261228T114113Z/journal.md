# Journal of Ana Georgescu

## Block 1 (~min 0–37)
Read `problem/problem.md` once and the three module headers/sources. `fusion.c` and `health.c` are complete; `control.c` is just the stub. The task is a textbook cascade: outer altitude P -> vertical-speed command, inner velocity PI -> throttle, with conditional integration against saturation, a 100 us/10 ms slew limit, and latching failsafe/landed modes. I kept the inner loop at Kp=0.30, Ki=0.50 with a 20 ms low-pass on vz for throttle smoothness, outer Kp=1.5, climb clamped to 2.0 m/s and sink to -1.0 m/s, and 0.58 hover feed-forward.

Wrote `control.c` in one pass (135 typed lines). `check`: 15/15 sample tests PASS. `run-twin` on seeds 1616757105/1616757106: 30/30 points, 16/16 checks PASS first try. Flight 1 (missing baro) landed 47.7 s, flight 2 (stuck baro) 46.5 s; touchdown ~0.34 m/s; throttle TV 0.58/0.56 vs 3.5 limit; brownout recovery overshoot 0.010 m and 31–32 s mean error -0.107 m (closest margin besides stuck-barometer detection at 0.096 s of 0.14 s).

Realism notes for mentors:
- The dual-loop structure and every numeric limit are spelled out in the brief; the main trap is conditional integration during the brownout and reading "slow barometer is not a fault" carefully. The given `health.c` already implements all stuck/missing detection, so students only need to honour the latched flags and the descent command.
- `health.c` has a `#undef`/`#define` of `DESCENT_LOW_VZ` mid-file to override the earlier macro; works, but looks like a hastily patched file and may confuse students who grep the define.
- The comment in `health.c` mentions the velocity loop overshooting a new command by about 0.10 m/s; that assumes a particular inner-loop tuning and is a hint about expected gains, not hardware.
- The baro's "drifts up to 0.4 m from 32 s" is not in the hardware table (the table only gives 4 Pa noise and 20 ms latency); worth documenting explicitly for students comparing sensor specs.
- Host suite compiles with `-Werror`; students who leave unused variables in `control_step` will fail the build before seeing flight results.

Feeling: satisfaction 5/5, confidence 5/5. Everything behaved like a clean first-order cascaded plant; I would drop the outer/inner gains onto real hardware only after adding derivative/rate filtering and checking the baro dropout behaviour, but for this lab it is consistent.
Next: none; task passed. BLOCK DONE