# SteadyCut trusted model and harness (step 1)

`trusted/renode/MotorPlant.cs` is the one trusted model of the scenario (SPEC section 2): the
motor, the three half bridges, the Hall sensors, the over-current line, the load and the plan's
events. It steps every 20 us of virtual time and writes `motor.log`. The harness owns
`firmware/src/main.c`, `firmware/src/sc_io.c`, `firmware/include/sc.h`, `include/sc_pure.h`,
`prj.conf`, the overlay and `CMakeLists.txt`; the student's `src/sc_pure.c` and `src/steadycut.c`
are stubs in step 1.

## Registers at 0x50000000 (firmware view)

| Offset | Access | Name | What the firmware sees |
|---|---|---|---|
| 0x00 | R | magic | `0x53434E31` |
| 0x04 | R | command number | `cmdSeq`: 0 at reset; +1 when a plan `cmd` event's time has come |
| 0x08 | R | command rpm | the rpm of the last arrived `cmd` event; 0 at reset |
| 0x10/0x14/0x18 | R | phase currents ia/ib/ic | signed mA, the exact currents of the model's last 20 us step; the over-current line PB8 rises above 4.0 A and falls below 3.8 A |
| 0x20..0x2C | W | scratch | stored, not logged |

The bridge is written only through the harness layer or (outside it) TIM1 CH1..3 CCR/ARR/CCER/BDTR
and GPIOD ODR bits 0..2. The model drives PB5..7 (Hall A/B/C, the code as the firmware sees it,
faults included) and PB8 (over-current); no other pin 5..8 of any port is used by firmware or
model (overlay).

The plan's future events are not readable: the command register changes only when the event's
time has come; `load`, `jam`, `release` and `hall` have no register at all. The load, the jam and
the Hall fault are not readable before they act; the firmware sees them only as physics (the
currents, the edges, the Hall code).

## What the firmware can cause in motor.log

Every line starts with the virtual time in us. All lines are written by the model:

| Kind | Example | Written when |
|---|---|---|
| `INIT` | `0 INIT step_us=20` | plan loaded |
| `H` | `291400 H 1` | a Hall line changes (faults included) |
| `B` | `291131 B 6 0 9510 0` | the bridge state (enables, duties in 1/10000) changed |
| `S` | `100000 S 0.5236 62.834 1.234 -1.234 0.000 0.0120 0 1.240 0` | every 1 ms: theta, w, ia, ib, ic, load, jam, ipk since last S, us above 4 A |
| `O` | `45600 O 1` | the over-current line changed (1 rise, 0 fall) |
| `C` | `282000 C cmd -4500 0` | a plan event (cmd/load/jam/release/hall with its args) |
| `STAMP` | `100000 STAMP` | every 100 ms by the model's own clock |
| `LOAD` | `100000 LOAD 1234567 100` | with each STAMP: executed instructions and PerformanceInMips |
| `END` | `8063000 END steps=...` | at the plan's end |

The firmware writes nothing into `motor.log` directly. Its only effect is through TIM1/GPIOD:
that is a `B` line (the firmware's own bridge command) and its consequence in the plant (`H`,
`O`, `S`, `STAMP`/`LOAD`, `END`). The firmware can read the currents and command and the Hall and
over-current lines; none of those is an answer written by the firmware: the currents come from the
plant's last step, the command from a plan event whose time has come, the Hall code and
over-current line from the plant's state. The one thing a firmware can write that is logged is the
bridge, which is the subject of the judgment (SPEC section 5, "Participant can write?").

## Measured against assumed (step 1)

| Constant | Model | Measured | Run |
|---|---|---|---|
| over-current `O 1` to handler `B` | 5 us | n=100: 1 / 1 / 3 us (n=192: 1 / 1 / 7 us) | mt03-q3 (oc) |
| reset to firmware's first wait | 200 us | 64 us; first wake 1008 us | mt03-q3 (boot) |
| duty outside 0..1000 through `sc_bridge` | refused | refused: -1, 1001, 5000 produced no `B` line | mt03-q3 (raw) |
| 8/16-bit writes to TIM1 CCR and GPIOD ODR | not through layer | not seen: only two `B` lines, none at the raw writes | mt03-q3 (raw) |
| plain smoke load, L1 / L2 | limit 0.50 | 0.0198..0.0202 / 0.0197..0.0199 | mt03-plain-q2, mt03-q5cost |
| currents looked at every 200 us, load | limit 0.50 | 0.0827..0.0831 | mt03-q5cost |
| never-sleeping main loop on `sc_command`, load | limit 0.50 | 1.0000 | mt03-q5cost |

The full numbers, the log excerpt and what the firmware can and cannot read are in
`docs/SPEC-DELTA-mt03.md` and the mt03 report.