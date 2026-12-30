# What the first half of step 1 measured against the SPEC (mp03)

No sentence of the SPEC or of `panel.py` was changed and no limit was tuned. Runs are under
`~/lab-runs/mp03/`; the report is `~/lab-reports/20261226/mp03.md`. `docs/mp03-prediction.md`
(mtime 2026-12-30 06:06:55 +0200, copied to the report directory before the first pod) was not
edited afterwards.

## Calibration (before any flown log was judged; `~/lab-scratch/mp03/calibration.txt`)

On `panel.py`'s own log for seed 1, `judge.py` gives:

- level 1 `reference`: `twin pass: -`
- level 1 `silent`: `twin fail: encoder step status alarm priority` (every check but
  `run-completes`)
- level 2 `reference`: `twin pass: -`
- level 2 `silent`: `twin fail: encoder step status onset priority hysteresis spike latch ack
  silence resound buzzer lamp` (every check but `run-completes`)

## First risk (SPEC section 9): it serves

42 rows in `mp03-matrixA/B/C` (plain both levels, each of the six switches at level 2, seeds
1..5, plus two repeats); every log judged by `judge.py` beside `panel.py`'s own flight of the
same variant on the same plan. The table is in the report. Every failed-check set is equal
between twin and model except one `key_poll_nodeb` seed (below). Plain, `raw_irq` and `raw_poll`
pass every check on every seed on both sides; `edge_a_rising` fails `encoder` on every seed on
both sides; `key_edge_nodeb` fails `encoder step` on every seed on both sides; `no_hysteresis`
fails `priority hysteresis ack buzzer` on every seed on both sides; no other check fails on any
row. `key_poll_nodeb` fails `encoder step` on seed 5 on the twin (1 of 5) and on seeds 3 and 5
on the model (2 of 5).

## Where the twin and the model differ

`panel.py`'s log and the twin's log have **identical model lines** (`S`, `EV`, `IN`, `STAMP`,
`END`, timestamps included) on all 42 rows; the twin's `IN` count of seed 1 level 2 is 181, equal
to `len(plan["edges"])`. They differ only in firmware lines (`D`, `BZ`, `LAMP`) and in one
`key_poll_nodeb` seed:

1. **Firmware loop phase (every row).** The first log line at which the two part is line 2
   (0-based index 1): the first display write, twin `10505 D 0 0 24 ...`, model
   `<fphase+10000> D 0 0 24 ...` (10100..10400 us). The smoke firmware sleeps with
   `mp_sleep_us(10000)` on the 500 us tick; measured, each `k_usleep(10000)` wake lands 21 ticks
   (10500 us) after the previous one, so its ticks are on a 10.5 ms grid starting at 10505 us,
   while `panel.Policy` ticks on a 10 ms grid at `fphase + 10ms`. `D`/`BZ`/`LAMP` contents are
   equal as a sequence for plain, `raw_irq` and `raw_poll`; their timestamps differ by up to
   10 ms, and a `D` write and a `BZ` edge that share a model tick can land on adjacent twin
   ticks (e.g. `l2s1-plain`: model `5720300 BZ 0` then `5720300 D ...`; twin `5722500 D ...`
   then `5732948 BZ 0`). All judged limits pass; observed buzzer edge spacings in the plain rows
   were 94473..105000 us for H (limit 100000, band 75..125 %), 188998..251998 us for M (250000),
   493495..503995 us for L (500000). Wrong side against SPEC sections 2 and 3: **neither**; the
   SPEC gives the reference a 10 ms loop and the limits are deadlines, not the loop, and no
   limit is near.

   Observation for step 3/4: at `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`, `k_usleep(10000)` in
   this image wakes every 21 ticks (10.5 ms), not 20; recorded by `mp03-matrixa`.

2. **`key_poll_nodeb`, seed 3 (`l2s3-key_poll_nodeb`): twin pass, model `encoder step`.** First
   differing lines: at 600000 the push press starts, `600000 IN 4 1`, `608200 IN 4 0`,
   `619800 IN 4 1` (a drawn press bounce low for 8.2 ms). The model's 10 ms poll at 600100 and
   620100 samples two rising edges with a low sample at 610100 in between, so it toggles the
   step twice: `600100 D 0 0 24 RATE= 60 FLOW=133 S=10` then `620100 D 0 0 24 RATE= 60 FLOW=133
   S= 1`; its later turn shows the wrong rate. The twin's 10.5 ms poll has no tick between
   600000 and 619800, sees one rising edge at 630000 and writes
   `630000 D 0 0 24 RATE= 60 FLOW=133 S=10`. Wrong side against SPEC sections 2 and 3:
   **neither**. SPEC section 6 makes `key_poll_nodeb` the `sometimes` row and section 3 names
   the mechanism: a 10 ms raw poll without key debounce samples some bounce closures depending
   on the poll's phase. The model's phase is `plan["fphase"]` (100..400 us); the twin's is its
   500 us tick grid. On seeds 1..5 the twin fails 1/5 and the model 2/5; when caught both fail
   `encoder step`.

No other row differs: for the other 41 rows the failed-check sets are equal and the logs differ
only as in item 1.

## `PanelPlant.cs` repairs and changes

1. **Event order at one instant (after `mp03-smoke1`, before `mp03-matrixA`).** The first pod's
   log had `200000 IN 2 1` before `200000 EV key silence 300000`, while `panel.Sim` inserts
   `EV turn`, `EV key` before `IN` edges (`200000 EV ...` then `200000 IN ...`). The plan
   loader had given edges earlier sequence numbers than keys/turns; repaired to collect turns,
   keys and edges separately and assign sequence in `panel.Sim`'s order (`S`, `STAMP`, turns,
   keys, edges, `END`). The first pod still passed every check; from `mp03-matrixA` on the
   model lines are identical to `panel.py`'s, order included.
2. **Buzzer and lamp pins (before the first pod's matrix, wiring only).** Chosen PB5 (buzzer)
   and PB6 (lamp) instead of PB0/PB1 so that pins 0..4 of ports other than C are not driven by
   the firmware (the input lines use PC0..PC4); the display chip select stays PA4 as in TM24.
   No model behaviour depends on the pin numbers.

No repair was needed after the matrix; `PanelPlant.cs` was not the side that differed in item 2.