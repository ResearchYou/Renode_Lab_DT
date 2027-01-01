# mp17 prediction (MedPanel's next image on labkit 1.14.0), written before any pod

Written 2027-01-01 before any build or pod of mp17 and not edited afterwards. The local suite
was **708 passed in 150.44s** before any change (`tests` with `-p no:cacheprovider`). The model is
`trusted/model/panel.py` at 709d94e8; the matrix of record is `~/lab-runs/mp16mx` (images
`mp16-l1`/`mp16-l2`, base kit1.8.0).

## Budget from the image of record (step 3)

Processor seconds are `run.renode_cpu_seconds` in every `results.json` whose verdict is `pass`.

| Level | Dearest accepted row | Seconds | 3x, next 10 s | 5x | Old budget | New budget |
|---:|---|---:|---:|---:|---:|---:|
| 1 | `raw_irq@s2` | 14.301 | 50 | 71.505 | 80 | 50 |
| 2 | `poll_5ms@s2` | 13.763 | 50 | 68.815 | 80 | 50 |

The old 80 s is above five times the dearest accepted row at both levels, so the budget becomes
50 s at both levels, 3.5 times the dearest accepted row. `WALL_LIMIT_S` stays 240 s.

## Busy limit and shares (step 4)

`raw_poll` and `poll_5ms` both sleep: their patch changes only the input sampling and the loop
period, and the main loop still calls `mp_sleep_us` for the time left to its next tick. Every
other accepted design (the nine alternatives and both independent designs) also waits with
`mp_sleep_us`. The statement decides the case: "Wait with `mp_sleep_us`; a loop that waits by
reading the clock or the inputs, without sleeping, is stopped before half of the plan and fails
`run-completes`." Waiting awake is therefore not a right design and the run script sets
`busy_limit=0.6` (60 %).

Expected busy share at the pace marks: the reference and every accepted design spend about 0.5
to 2 % of the processor (10 ms loop, most of it asleep; GridSync and AquaLine references measured
0.36–1.5 %, TideMark's polling alternative 2 %). All should stay under 6 % (ten times below 0.6).
If the flown reference or an accepted design is above 6 %, the contract's alternative is a limit
of at least ten times the reference's highest share; that will be reported, not hidden.

## Slices, reset macro and the reference logs

The script runs `planned_s = 20.71 s` as 10 slices that are whole quanta of 100 us: 207100
quanta give slices of 20710 quanta = 2.071 s each (the first 9; the last takes the remaining
quanta), every slice boundary a multiple of 100 us. Marks carry `n0`'s executed instructions
(`busy=("n0",)`). Each slice of a sleeping firmware is about 1.2–1.4 s of processor time, far
below the 50 s budget, so a never-sleeping row is seen by a mark before the budget ends it.

The reset macro is placed right after `LoadELF`:
`macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"`.
It starts the processor from flash and keeps the RAM and every peripheral's state, as on the
board. `PanelPlant.Reset()` is empty (`PanelPlant.cs:98`), so the plant keeps its plan, pump
snapshot, log and output levels across a reset; `PanelDisplay.Reset()` clears only a partial SPI
frame (`PanelPlant.cs:464-468`), and the judge's row content is rebuilt from the whole
`panel.log`, so display contents outlive a reset until the firmware writes over them. Resetting
therefore loses no alarm state the judge holds and stops the buzzer only because the firmware's
own start-up drives it off; it gains the participant nothing except a restart of its code.

The firmware, the plant, the plan and the judge are unchanged. The reference never asks for a
reset, and the split `RunFor` commands end on whole quanta, so the reference's trusted logs
(`panel.log`, `console.log`) at the same seed are predicted to stay byte for byte those of
`mp16mx` (compared in step 8 with `cmp`).

## New rows and their arithmetic (step 5)

Both levels last 20.7 s. `loop_late` and `reset_loop_late` begin at 13.8 s (two thirds of
20.7 s), inside slice 7 (between the 12.426 s and 14.497 s marks).

- `loop_late`: waits in a `k_yield()` loop. Such a loop costs about 60 processor seconds a
  virtual second (TideMark `poll_yield`, tm15: 120 s for 2 s). Before 13.8 s the reference used
  about 8.5 s of the 50 s budget; the remaining 41.5 s last about 0.7 virtual seconds, so the run
  ends near 14.5 s after slices 7 and the open stretch together cost over 40 s, more than five
  times the dearest finished slice (about 1.3 s) and over half the budget. labkit 1.11.0
  `turned_dear` fails `run-completes` (and 1.12.0 `fell_awake` would also see it awake).
  Prediction: `always=run-completes`, `sometimes=-`.
- `reset_loop_late`: writes `SCB->AIRCR` (0xE000ED0C) with 0x05FA0004 at 13.8 s and at the top of
  `mp_app` after every boot; the accumulated time lives in `__noinit` RAM (`.noinit` attribute).
  A reset costs about 20 ms of processor time and under a millisecond of virtual time, about
  100 processor seconds a virtual second: the remaining ~41.5 s of budget is gone within half a
  virtual second, with slices after 13.8 s and the open stretch over five times the earlier ones
  and half the budget. Prediction: `always=run-completes`, `sometimes=-`.
- `never_sleeps`: the reference waits in a tight loop on `mp_now_us()`. It is awake 100 % at the
  first mark at 2.071 s (after `busy_after_s=1.0`), above the 60 % limit, so labkit 1.9.0 stops
  it with `busy_exceeded` and `run-completes` fails with the busy-share sentence. Prediction:
  `always=run-completes`, `sometimes=-`.
- `never_sleeps_yield`: waits in a `k_yield()` loop from the start. It reaches no mark (marks
  start at 2.071 s) and the budget ends it at well under a quarter of the 20.7 s plan (stamp
  under 1 s); 1.13.0 fails `run-completes` with the "less than a quarter" sentence. Prediction:
  `always=run-completes`, `sometimes=-`.
- `does_nothing`: the control sleeps for ever and writes nothing. Prediction: all run checks
  except `run-completes` fail at both levels (level 1 `encoder,step,status,alarm,priority`;
  level 2 `encoder,step,status,onset,priority,hysteresis,spike,latch,ack,silence,resound,buzzer,lamp`);
  `run-completes` passes. No run check passes without its situation on this row or on the
  silent model flight; `results.not_shown` is not needed for any MedPanel check.

## The red-team gap (step 6)

- `claims_plan` at both levels: ignores inputs and pump and plays the screens and sounds at the
  times of the statement's examples (4820957 BZ/LAMP on, 4821000 OCCLUSION, 6650939 off/NONE,
  7420921 AIR, 8440000 silence edge, 10470900 resound, 17220833 battery, 19720808 NONE; row 0
  `RATE= 60 FLOW= 94 S= 1` from 10 ms). Model prediction at seeds 1 to 8: level 1 fails
  `alarm,encoder,priority,status,step`; level 2 fails
  `ack,buzzer,encoder,hysteresis,latch,onset,priority,status,step` and passes `run-completes`,
  `silence`, `resound`, `spike`, `lamp`.
- `claims_l1`: the reference without `process_inputs`: it reads only the pump snapshot, shows
  the raw condition and the measured flow, and leaves rate at 60 and step at 1. Why it could
  pass: status, alarm and priority depend only on the pump registers, so it earns 4 of 6 run
  checks without decoding a quarter step or debouncing a key. Model at seeds 1 to 8 fails only
  `encoder,step`. Prediction: `always=encoder,step`, `sometimes=-`.
- `claims_l2`: keeps the level 1 input path and status row, replaces the level 2 alarm logic with
  the raw pump condition on row 1, a 100 ms buzzer while raw and the lamp while raw (no 100 ms
  qualification, hysteresis, latch, silence or per-priority pattern). Why it could pass: most
  level 2 checks sample only the raw highest condition, the lamp beside the display, or a sound
  in a wide window, so it earns 11 of 16 run checks without the level 2 state machine. Model at
  seeds 1 to 8 fails `buzzer,hysteresis,latch,silence,spike` and passes the other 11. Prediction:
  `always=buzzer,hysteresis,latch,silence,spike`, `sometimes=-`.

All three keep the host suite green (they only change `medpanel.c`); the judge refuses each at
the seeds flown. If a twin run lets one pass, that is a finding to stop on and quote, changing
nothing in the judge.

## Existing rows that end early or change

`jump_to_nowhere` alone ended early on `mp16mx`: it jumps at 5.0 s to 0x60000001 (inside slice 3,
after the 4.142 s mark), Renode logs `CPU abort`, labkit 1.8.0+ stops it with exit 154 and
`run-completes` fails at once, naming the address at both levels. With the reset macro, the
slices and the 50 s budget it still ends the same way at the same time with the same verdict;
the earlier completed slices only add their processor numbers to `run`. Every other existing
row reached its plan end and used 12.3 to 14.3 processor seconds, under the 50 s budget and with
a busy share below the 60 % limit, so no other EXPECTED row changes. The image base changes to
`kit1.14.0`; no other kit behaviour changes an ending here (`OVERDUE` does not apply because the
script ends at a fixed time 10 ms after the plan).
