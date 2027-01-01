# CarpatSat trusted side (cs02)

Three Zephyr machines on one `CAN.LabSTMCAN` hub (`trusted/renode/LabSTMCAN.cs`, the cs01 spike
model unchanged): `bus` (`trusted/node/bus`), `radio` (`trusted/node/radio`) and the scripted
smoke OBC (`trusted/smoke/obc`, not a solution). The seeded scenario is
`trusted/model/cs_plan.py`; `trusted/model/cs_twin.py` is its Python twin.

## Plan and generated headers

The bench plays the orbit 110 times faster than real (`ORBIT_RATIO` in `cs_plan.py`, the one place:
the twin, `cs_best.py` and the bus node's page take sun, eclipse and speed from it; the gain per
second in the two `planner.c` is the computer's own knowledge of it, tested against it). A 95-minute
orbit takes 51.8 s: 36.8 s of sun, 15.0 s of eclipse.

| What | Level 2 time |
|---|---|
| sun 1 (end of the first eclipse) | 8 to 10 s, drawn |
| command set A | from sun 1 + 0.2 s, +- 0.1 s, 13 commands 0.7 s apart |
| eclipse 2 / sun 2 / eclipse 3 | sun 1 + 36.8 / 51.8 / 88.6 s |
| rate script 2; command set B | eclipse 2 + 0.5 s; + 2 s (+- 0.5 s each) |
| level 1 ends | eclipse 2 + 9.4 s (49.9 to 51.9 s) |
| cut 1 command | eclipse 2 + 10 s +- 0.5 s |
| ADCS gap; silence | sun 2 + 6 s +- 0.5 s; 3 s later |
| cut 2 command | eclipse 3 + 5 s +- 0.5 s |
| level 2 ends | 108.8 s (10 s + one sun + one orbit + 10.2 s) |

`cs_plan.draw(seed, level)` draws the energy quantities of
`budget.py` with the same generator calls (array power, capacity, gauge error, load factor, boot
SoC, first eclipse end), the first body rate and half-life, the 128-bit key, last counter, last
sequence count 16330..16380, the three report phases (eps/orbit/adcs, 0..100 ms), the two counter
bit-flip copies/bits and the full SPEC section 4 event list (`events`, kind `T` or `S`). It also
builds the telecommand list (`commands`, 20 bytes each with the HMAC-SHA-256 first half) and the
scripted smoke switch schedule (`smoke_frames`). Note on the first row of the table: all three
nodes reach `main` 10 ms of virtual time after reset (Zephyr boot on Renode), so the `power_on` T
event is at 10 ms, the earliest instant a node can log it (the spike's own first line is at the
same boot latency); every other T time is from reset as in the table.

Every other drawn value (and each of the seven time jitters) comes from its own generator,
`Random("carpatsat/<seed>/<name>")`, the names listed in `cs_plan.DRAWS`: adding a draw changes no
other one. The energy draw stays `budget.draw`.

The body rate halves every 5.0 to 7.0 s while the ADCS is on. When a rate script ends, the true
rate goes on from the script's last value (1.99 deg/s). `cs_twin.Twin` steps the bus node's state
(switch frames, EPS and rate reports, scripts, ADCS gap and silence); `cs_twin.fly` replays a list
of switch frames through it.

The bus and the radio read their plan at run time from a binary page, so their ELFs are the same for
every seed. The page (`trusted/node/include/plan_page.h`, written by `trusted/tools/plan_page.py`) is
a head (magic `CSP1`, version, node, length, CRC-32) and the node's struct; the script loads it with
`sysbus LoadBinary` at `0x60000000` of the bus and the radio machine before their first instruction.
A node that does not like its page prints `PLANERR` and stops. The computer's machine gets only its
configuration page. `gen_resc.py ... --headers-only` writes the pages, `plan.json`, `meta.json` and
`plan/obc/plan.h`, the fixed switch schedule that only the scripted smoke OBC compiles in.

| Node | Gets |
|---|---|
| `bus` | seed, level, end, array power, capacity, load factor, gauge error, boot charge, first eclipse end, first rate and its decay, the three report phases, times of rate script 2 and of the ADCS gap; sun, orbit and compression; the end of level 1 |
| `radio` | seed, level, end and the commands: trigger (T time or S anchor), nominal time, expected answer code, cut number, counter, opcode, arg and the 20 wire bytes including the MAC |

`gen_resc.py --seed N --level L --out OUT --obc-elf OBC.elf [--bus-elf B.elf] [--radio-elf R.elf]`
writes `OUT/run.resc`, `OUT/cs_hook.py`, the platform copies, the RAM fill files, the MRAM
configuration page at `0x60000000` (magic `0x31435343`, key 16 bytes, last counter, last sequence
count), and `plan.json` / `meta.json`. `LoadELF` is followed by the reset macro: `sysbus.cpu
VectorTableOffset 0x08000000`, NVIC frequency 168 MHz, CAN MCR `0x40006400 = 0x10000`, and the RAM
fill of `0x10000000` and `0x20000000` with `0xA5`. The fill in the macro is what clears the RAM on
the level 2 power cut (commit 2ac7fe43); it also clears it on a firmware reset, while flash and
MRAM stay. The run is cut into ten whole-quanta slices (quantum 100 us) with pace marks after nine
of them that count only `obc`'s executed instructions; `grade.py` passes `busy_limit=0.6` and
records the busy shares and slice numbers in `results.json`.
Level 2 hooks the radio `ANS n=1|2` / `REL n=1|2` lines (`trusted/tools/cs_hook.py`): on ANS the
obc machine is reset and its CPU halted, and one drawn bit of the counter word of one record copy
(A at `0x60000040`, B at `0x60000060`) is flipped; on REL the CPU is released 300 ms later. Which
copy is chosen at the cut by the generation words: the newer copy at one cut and the older at the
other, the seed draws which comes first; equal words (also none written) make A the newer. `Monitor.Parse` may print an error and go on, so
the hook reads back the halt, the RAM word at `0x2001FFF0` (it marks the word before the reset; the
fill must be there after it) and the flipped word; a wrong one gives an `ERROR` line, and
`check_run.py` calls the run void. The radio repeats the cut command 2.5 s after the cut and
sends the next one 3.2 s after it (R13 gives the computer 2 s from power); the cut 1 command goes
10 s +- 0.5 s after the start of eclipse 2, so that all of this is over before sun 2.

The bus injects the payload latch-up (6.4 W after 3.0 s of payload in total, but not before sun 2: a
latch-up late in sun 1 left no time to ask for the payload back) at level 2 only: at level 1
the computer has no answer to it. The level reaches the node with the plan.

The board releases a latch-up after 1.9 s without power and the silent ADCS answers again after
0.45 s: the tolerances R14 and R15 give the computer (2 s and 0.5 s).

## Wire formats

0x200 `OBC_SWITCH` (smoke OBC -> bus), DLC 8: byte 0 bits 0..2 = ADCS, HEATER, PAYLOAD, rest 0.
0x100 `EPS_STATUS`, DLC 8: byte 0 gauge SoC in 0.5 % (`u8`), byte 1 bits 0..3 = sun, ADCS,
HEATER, PAYLOAD; byte 2 payload power 0.1 W; byte 3 array power 0.1 W; rest 0.
0x101 `ORBIT`, DLC 8: bytes 0-1 seconds to next eclipse entry in 0.1 s (`u16` LE), bytes 2-3 to
next eclipse exit, rest 0. 0x110 `ADCS_RATE`, DLC 8: bytes 0-1 body rate 0.01 deg/s (`u16` LE),
byte 2 counter (`u8`), rest 0.

Link layer (commands 0x300/0x301, telemetry 0x310/0x311), 5 frames paced 2 ms apart: header is
`msg_id, len, n_data, 0xA5, 0x5A, 0, 0, 0`; data frame `j` is `msg_id, j, 5 payload bytes, 0x5A`
(4 data frames carry up to 20 bytes). A telecommand is 20 bytes: CCSDS primary header (version 0,
type 1, APID 0x2A, sequence flags 3, sequence count, length = 13, big-endian), counter `u32` BE,
opcode, arg, MAC 8 bytes = first half of HMAC-SHA-256(key, header..arg). Telemetry has type 0,
APID 0x2A, service byte 1 = ACK (counter BE, code) or 2 = HK (mode, SoC, rate BE, switches, sun,
last accepted counter BE).

## Log formats

Every `bus.log` line starts with the virtual time in ms:

```
<t> BOOT node=bus seed=<n> level=<l>
<t> EPS id=0x100 soc_mp=<true SoC, 100000=100%> rep_u8=<gauge 0.5% units> sun=<0|1> adcs=<0|1> heater=<0|1> payload=<0|1> pay_w=<0.1W> arr_w=<0.1W> load_mw=<mW>
<t> ORB id=0x101 entry_ds=<n> exit_ds=<n>
<t> RATE id=0x110 rate_x100=<n> cnt=<n>
<t> RX id=0x<id> dlc=8 data=<16 hex>            (every received frame; 0x200 is the OBC switch frame)
<t> RX id=0x<id> ... violation=1                 (an id that neither the OBC nor the radio owns)
<t> EVT name=<sun_1|eclipse_2|sun_2|eclipse_3|rate_script_2|rate_script_1|adcs_gap|adcs_silence|level_1_end|end>
<t> TXERR ... / CANERR ... / RXERR ...           (CAN failure; RXERR: extended, remote or dlc != 8 frame)
<t> END txerr=<n> rx_bad=<n> violation=<n> state=<n> tec=<n> rec=<n>
```

`radio.log` lines start with the time too, except the two marker lines the hook matches exactly
like the spike (`ANS n=<1|2> t=<ms> bad=<n>` right after the complete ACK code 0 of a cut command
or after a 350 ms timeout, and `REL n=<1|2> t=<ms> dt=<ms>` 300 ms later):

```
<t> BOOT node=radio seed=<n> level=<l>
<t> CMD n=<plan index> t=<ms> counter=<u32> opcode=<u8> arg=<u8> expect=<code> cut=<0|1|2> data=<40 hex>
<t> RX id=0x31<x> dlc=8 data=<16 hex>              (raw telemetry frame)
<t> RX id=0x30<x> ... violation=1                  (a ground command this node did not send)
<t> TELEM len=<n> data=<hex>                        (reassembled telemetry packet)
<t> ACK counter=<u32> code=<u8>
<t> HK mode=<n> soc=<n> rate=<u16> sw=<n> sun=<n> last_counter=<u32>
<t> END txerr=<n> rx_bad=<n> rx_frames=<n> violation=<n> state=<n> tec=<n> rec=<n>
```

`driver.log` holds the hook's `DRV`, `CUT`, `HOLD idx=...`, `RELEASE ... idx=...` and `ERROR`
lines; `obc.log` has the smoke OBC's `BOOT`/`SW`/`TXERR` lines.

## Running on the cluster

In the lab container (`--firmware . --firmware-path /work`, one CPU, base image
`renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0`):

```
bash trusted/tools/run_cluster.sh "SEED..." LEVEL [OBC_APP_DIR]
```

builds bus, radio and the computer once (only the smoke OBC is built per seed, its `plan.h` compiled
in), and per seed generates the pages and the script with `gen_resc.py`, runs Renode through
`python3 -P -m labkit.resc run` and judges with `check_run.py`. Logs land in `/tmp/cs_out`, with more
than one seed in `/tmp/cs_out/s<seed>` (collect with `--collect /tmp/cs_out`). `elf.sha256` names the
three ELFs of a flight. On the host, `python3 trusted/tools/analyze.py c|d|e|f OUT` reads those logs.
Native tests: `pytest -q tests`; `tests/hostnode.py` compiles the `main.c` of a trusted node with gcc
against the stand-in for Zephyr in `tests/host` and feeds it CAN frames on a virtual clock.

## The computer and the judge

`trusted/given/` holds what a participant gets and cannot change (SPEC section 7): the two headers,
`main.c` (`obc_init`, then `obc_step` every 50 ms), the driver `bench.c`, HMAC and CRC, and at level 1
the working `planner.c`, `record.c` and `fault.c`. `reference/firmware/` is the level 1 reference:
`ccsds.c`, `telecommand.c`, `modes.c`, `housekeeping.c`. `reference/level2/` adds its own `planner.c`
(4 points of reserve), `record.c` (both copies written with the same state before the packet leaves;
generation and CRC) and `fault.c` (payload off for 2 s after a latch-up, ADCS off for 1 s after 500 ms
without a rate report).

What the reference decides where the SPEC is silent, and the statement has to say: the first packet
carries the configured sequence count + 1; SET_MODE is accepted only as DETUMBLE, in SAFE, at 55.0 %
or more, and is answered 6 otherwise; opcode 2 is answered 0 and does nothing.

The run uses labkit 1.14.0. A check whose situation never came up (for example `energy-floor` when
no NOMINAL housekeeping packet was sent) still fails with its reason beside the other failures;
`does_nothing` is flown at both levels to show that no check passes without its situation.

`python3 trusted/tools/check_run.py OUT` judges one run from `bus.log`, `radio.log` and `plan.json`:
one line per requirement R1 to R10 (PASS or FAIL, worst value, limit, time). Exit 1: a requirement
failed; exit 3: the run cannot be judged (END line or EPS report missing, or the battery more than
0.1 points from the twin). The judge follows the mode from the unit reports and the accepted
SET_MODE; DETUMBLE and NOMINAL show only in the mode byte of the once-a-second housekeeping packet.

At level 2 `check_run.py` adds R11 to R15. It reads the cuts from `driver.log`: R1 leaves out the
housekeeping interval that holds a cut, R2 allows one missing packet after it and R10 does not count
the time without power. R3 judges a repeated last value only up to `CHAIN_MS = 202` ms after its
report and does not judge a longer silence (the last value is all there is); a value that differs
from the newest report is aged from the first report that differs from it after its last equal
report (a value never sent fails), and R10 allows the ADCS off time of an answered silence. R12 compares the payload time (without the latched reports) with
`trusted/model/cs_best.py`, the copy of `budget.best`. R14's "must not act" is judged per transient, because a planner may switch off at any moment. A
transient (the reports of 4.5 W or of 4.0 W after a switch-on) has a window from its first report to
500 ms after its last, which a latch-up ends early. It is judged when in all of the window the sun
shines, the computer is in NOMINAL, there is no cut and every reported charge is 25 points or more above `cs_best.switch_off_level`: 68 % less what the
rest of the sun still charges, the level of the predictive schedule without reserve. There a
switch-off fails R14; at a lower charge it says nothing. (The best schedule of a draw is often a
fixed threshold of 65 to 69 %; with that level instead, the reference had no judged transient in 22
(4.5 W) and 31 (4.0 W) of 40 seeds.)

That alone cannot show that a firmware leaves normal transients be: a planner that spends its energy
early never has so high a charge. Until cs16 R14 asked for one judged transient of each kind, and a
fixed threshold with 2 points of reserve, which the statement promises, failed it at every seed; so
did a predicting planner with 90 % of the best payload time. `left_on()` therefore asks for one
inrush, and one second of 4.0 W, that the payload stayed on through with 500 ms more, at any charge.
A firmware that takes a transient for a latch-up has neither. `accepted/early_threshold.patch` and
`accepted/early_predictor.patch` are the two planners with the smallest reserves of the statement.

The statement asks every planner for hysteresis, and R14 is where its absence shows. Native flights,
100 draws each: with equal on and off levels a fixed threshold at 70 % and a planner that counts the
running payload with 18 points of reserve fail R14 at 38 draws (a switch-off within a second of the
switch-on, at a charge 25 points above any reason); with half a point between the levels, fixed
thresholds at 62, 64, 66 and 70 % fail at none (70 % also with 1, 2 and 3 points, 200 draws each).

`python3 trusted/native/flight.py --seeds 1-40 --level 1` flies the same C against `cs_twin.Twin`
on the host and judges each flight with `check_run.py`. It takes no time for frames and has no
interrupts, so it checks rules, not timing. At level 2 the cuts are flown with `cs_hook.py` behind a
stand-in monitor: the MRAM as it was when the ACK had arrived, and a freshly loaded library 300 ms
later, its `__noinit` RAM filled with 0xA5. `--patch trusted/mutations/NAME.patch` (level 2:
`mutations/l2/`) flies a small mutant of the reference; `tests/native/test_mutants.py` names the
requirement each must fail.
