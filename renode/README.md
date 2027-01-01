# The emulated hardware

One STM32F4 Discovery (Cortex-M4F, Zephyr 4.4.1, 168 MHz) and the trusted bench `StagePlant` on the
system bus at `0x50000000` (interrupt line 62). StagePlant is the sample stage and the bench: it
holds the rotor and the true position, the home switches of x and y with their bounce, the
reference mark on x, the drawn slip, the plan and the request registers. It watches STEP, DIR and
ENABLE of both axes on port D and drives the switches on port C, writes its own side to `stage.log`
and grades nothing the firmware prints on the console.

The bench's register window (`firmware/src/ss_bench.c` holds the same offsets):

| Offset | Access | Meaning |
|---|---|---|
| `0x00` | write | `OP`: 1 move to (`X_UM`, `Y_UM`), 2 home both axes; ignored while busy |
| `0x04` | read | signed micrometres of the move target on x |
| `0x08` | read | signed micrometres of the move target on y (level 2) |
| `0x0C` | read | `STOP`: 1 while the bench asks for a stop during a move |
| `0x10` | write | answer status (`enum ss_status`: 0 done, 1 refused, 2 fault) |
| `0x14` | write | signed micrometres of the position held at the answer on x |
| `0x18` | write | the same for y (level 2) |
| `0x1C` | read / write | request number; write it to commit the answer, write 0 to acknowledge |

The pins: x STEP PD0, DIR PD1, ENABLE PD2; y STEP PD3, DIR PD4, ENABLE PD5; home x PC6, home y
PC7, reference mark x PC8. A step is the rising edge of STEP. Every timer and model GPIO
interrupt is seen with the 20 us quantum the script sets; the timer clocks are the board's
(84 MHz on APB1, 168 MHz on APB2).

## The report

After a run, `/workspace/output/results.json` and `/workspace/output/report.html` show the score
and one row per check (`build`, `host-tests`, `trusted-inputs`, `run-completes`, then the run
checks of the level). `build.log` holds the compiler output, `host_tests.log` the pure-function
cases, `plan.txt` the drawn plan, `stage.log` the bench's event log; `renode.log` and `console.log`
are Renode's and the firmware's console output.

## Reading `stage.log`

Each line is `<t_us> KIND ...` in virtual microseconds; `0 MODEL slidestage 1 level= seed=` is the
first line and `END` the last. The events:

- `REQ n= i= op= x= y=` -- a request is offered; `i` is its index in the plan.
- `ANS n= st= x= y=` -- the firmware's answer: `st=` is `done`, `refused` or `fault`, with the
  position the stage held at the answer.
- `EN axis= val=` and `DIR axis= val=` -- an ENABLE or DIR output change.
- `STEP axis= dir= en=` -- a rising STEP edge; `en=1` moved the true position, `en=0` is a pulse
  without ENABLE.
- `LOST axis= reason= dir=` -- a lost step (`start`, `speed`, `accel`, `stop`); `back=1` when an
  abrupt stop undoes the last step.
- `SWITCH axis= name= val=` -- a home or mark switch edge, bounce edges included. The pins
  change with the rising edge of the STEP pulse that moved the stage.
- `SLIP axis= steps=` -- the drawn slip shifted the true position.
- `STOP n= phase=` -- the bench asserted STOP during move n (`accel`, `cruise`, `decel` or `missed`).
- `GIVEUP` -- three requests in a row were unanswered, or the virtual run limit was reached.
- `STAMP` every 100 ms from the bench's clock, `END` -- the run is over.

The run is judged only from `stage.log` and the plan: an absent `MODEL`, `END`, `STAMP`, `REQ`,
`SLIP` or `STOP` makes the run void, an absent or wrong answer fails its check.
