# ud22 prediction (written before the image build and before any pod)

## Budget from the matrix of record (ud20mx)

The dearest accepted flight (reference or an accepted design) of each level in `ud20mx`:
level 1 reference@s1 36.136 s (accepted_slow_but_right 31.936 s, accepted_complementary 31.790 s);
level 2 accepted_complementary@s1 33.855 s (accepted_jump_cusum 32.727 s, reference@s1 33.573 s);
level 3 reference@s2 36.268 s (accepted_slow_but_right 32.031 s, accepted_complementary 30.169 s).
The dearest over all levels is 36.8 s (reference, `k19-ud19`). Three times 36.8 s is 110.4 s,
rounded up to the next 10 s it is **120 s** a flight (`RENODE_CPU_S`), down from 300 s.
No row of `ud20mx` ended by the processor budget: every row either reached 60 s or stopped at
its jump to nowhere (`jump_to_nowhere*`, CPU abort). `never_returns`, `never_returns_l2` and
`never_returns_l3` reached 60 s in 32.2 to 39.4 s of processor time a flight, and stay under
120 s. `step_slow` used 37.0 to 47.4 s a flight and reached 60 s before (see below).

## Shares and the busy limit

The reference and every accepted design are busy 1.8 to 2.3 % of the virtual time (ud20mx
`busy_*`, ud19 table): more than ten times below 0.6 (60 %). So `busy_limit=0.6` is set in
`evaluate.py` and the 0.6 limit is written in the statement.
Predicted effect on existing rows: `step_slow` burns 1 ms in each 2 ms control step, measured
60.5 to 60.6 % at 60 s and 61.0 to 61.5 % in the last slice (ud19, `k19-ud19`). The cumulative
share at the 6 s marks is about (t - 1 s) * 0.615 / t, which reaches 0.60 at about 39.5 s: the
run is predicted to stop at the 42 s or 48 s mark with failed `run-completes` ("kept the
processor ... busy 60.x % of the time, the limit is 60 %"), not to reach 60 s and fail
`loop-timing`. `never_returns*` keep the plant flying to 60 s (busy 90.9 % on average, from
5 s on at 100 %): their cumulative share is (5 * 0.022 + (t - 5)) / t, which is 59.3 % at
the 12 s mark and 72.8 % at 18 s, so they are predicted to stop at the 18 s mark with failed
`run-completes`. Both rows leave `loop-timing` without a lone killer; a new level 1 mutant
`step_half_slow` burns 0.47 ms a step (23 % busy, median latency about 500 us) and is
predicted to fail `loop-timing` alone. Every other row stays as in `EXPECTED`.

## Reset of the board

The reset macro `macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency
168000000"` is placed right after `LoadELF`. A reset restarts the firmware from flash with the
RAM kept (`__noinit` words too). In `QuadPlant.cs` `Reset()` only clears `IRQ` and
`pendingStatus`: the plant's 1 kHz clock, its tick counter, the script, the seed's noise
stream, plant.csv and events.log carry on, and `armed`, `RC_ALT_MM` (the set point), the mode
and the last motor pulses stay as they were (the motors keep their last command, as with a
real ESC). The three modules' state is local to `main` or reset by `fusion_init` /
`control_init` / `health_init`, so after a reset it is the initial state; the calibration
samples collected before the reset are gone (an armed reboot calls
`fusion_finish_calibration` with zero samples: bias 0, p0 101325 Pa, calibrated 1). The flight
is judged: the plant log reaches 60 s, so the run is not void, and the silence after the reset
fails the checks it breaks. A reset does not escape a verdict; with labkit 1.15.0 a reset loop
is named by `completion.turned_dear` and fails `run-completes`.

## New rows (step 5), arithmetic

`never_returns_late` (level 1 `control.c`, level 2 `health.c`, level 3 `fusion.c`): from 40 s
of flight time (39 s after ARM, inside the 36-42 s slice) the step never returns. The plant
runs its own clock to 60 s with the last motor pulse kept, as `never_returns*` does; the step
work after 40 s is gone, so processor time is about 30-39 s, far below 120 s: the run reaches
its end and is judged. Its cumulative busy share stays low (the 40 s before it slept: 40 * 0.022
= 0.9 busy seconds, plus at most 20 busy seconds from 40 to 60 s, at most 35 % over the 54 s
mark), so the 0.6 busy limit does not stop it. Predicted failures, from the native model of the frozen pulse: the
failsafe descent continues on the last pulse and lands at about 0.7 m/s (above the 0.5 m/s
touchdown limit) with motors still above 1000 us 1 s after landing (`failsafe-landing`,
`arm-discipline`), and the IMU samples from 40 s on have no LOOP write and no new motor write
(`loop-timing`). `baro-fault` fails only when the flight's drawn fault comes after 40 s: at
level 1 and 3 seed 1 the faults are at 39.019 s (missing) and 37.358 s (stuck), both before
40 s, so `baro-fault` is `sometimes`; at level 2 every seed has a flight whose fault is after
40 s (seed 1 jump at 48.880 s; seed 2 missing at 47.283 s), so it is `always` there.

`reset_late` (same three modules): from 40 s the step writes `SCB->AIRCR` (`0xE000ED0C =
0x05FA0004`) first thing in every call, with the elapsed time kept in `__noinit` RAM over
the reset. A reset costs about 20 ms of processor time and a boot less virtual time, 17 to
100 processor seconds a virtual second (common part, VoltChain/AquaDeck measurements). After
40 s there are 20 virtual seconds left: 17 * 20 = 340 s to 100 * 20 = 2000 s of processor
time against 120 s. The budget is used up after 120 / 100 = 1.2 s to 120 / 17 = 7.1 s of
virtual time, i.e. at 41.2 to 47.1 s, before 85 % of the plan (51 s), so the run stops early
and does not reach its end. With 10 slices of 6 s the loop begins in slice 7 (36-42 s);
labkit 1.15.0 leaves that slice out of both sides of `turned_dear`, and every slice from 8 on
costs more than five times the dearest earlier one (about 1.5 s of clock per slice against
about 0.4 s before), together at least half the budget (60 s): `turned_dear` finds it and the
firmware fails `run-completes`. The shares stay low (few instructions per reset), so neither
the busy limit nor `fell_awake` is expected to fire.

## Trusted logs

The reference's `plant.csv`, `events.log` and `uart.txt` at the same seed are predicted equal
to those of the image of record (`ud20mx`): the changes are timing cut into the same ten 6 s
slices, a reset macro that is never used by the reference, the busy limit (reference 2 %), the
budget (reference 36 s < 120 s) and new result fields; none touches the plant or the
firmware. The reset macro only runs on a reset, which the reference never asks for.
