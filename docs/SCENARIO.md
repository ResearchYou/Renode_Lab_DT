# PressGuard: a two-channel safety controller for a hydraulic press (design spec)

> The design as written before the first task. Where a number differs, the statement
> (`tools/statement/problem.src.md`) and `docs/VALIDATOR.md` are in force.

Branch: `stm32f4-multi/pressguard-safety`. Image tags: `stm32f4-multi-pressguard-safety`
(hackathon) and `...-core` (course lab). Status: spec. Depends on spike ps-sp (section 10).
What is already known: a Renode UART hub delivers bytes in about 4 us at quantum 100 us, does
not emulate baud, interleaves simultaneous senders byte by byte, and is byte-identical with
`SetGlobalSerialExecution true` (`factory/spikes/uart-bus/FINDINGS.md`).

## 1. Story

A metal shop bought a used 60-tonne hydraulic press. Its safety controller (two channels,
one valve each) died, and the shop wants a replacement before Monday. The press has a light
curtain in front of the tool, a two-hand control desk, an emergency stop, two down-stroke
valves in series with position switches, and a remote IO block that talks to the controller
over the shop's ordinary serial network, shared with the operator panel. That network is not
trusted: the controller must treat it as a black channel and protect every telegram itself.

The participant writes the channel firmware. The same image runs on channel A and channel B;
each channel drives its own valve, so either channel alone can stop the ram (1oo2). Tonight's
acceptance test is the one the insurer's inspector runs: normal production, a hand through
the curtain at full closing speed, unsynchronised and tied-down two-hand starts, an emergency
stop with a stuck reset button, eight kinds of network errors, a welded contact, a stuck
valve, and finally one channel dying in the middle of a stroke. The fault times are drawn
after the firmware is built.

Time is real time: 1 virtual second is 1 second. The acceptance test is three runs
("segments") of at most 36 virtual seconds, each from power-on: **P** (production and
operator), **N** (network faults, then the stuck valve) and **E** (input faults, then channel
loss). The harness runs them in parallel. Cost per segment is about 10 wall s per virtual s
(rates probe, `spikes/pressguard/` FINDINGS section 8, renode-factory-w13 40b4d26). That
probe also fixed the rates below: 8 ms telegrams, 4 ms crosslink and scan, a fixed 2 kHz
tick, and per-frame log lines on the network node only.

Teaching goals: 1oo2 architecture and cross-monitoring; safety telegrams over a black channel
(IEC 61784-3 error model: CRC with an implicit connection id, consecutive numbers, watchdog);
equivalent and antivalent dual-channel inputs with discrepancy timers; two-hand control type
IIIC (ISO 13851); stop categories and reset on a falling edge (ISO 13849-1); muting below the
6 mm gap; safety distance S = K x T + C (ISO 13855) and the response-time budget it implies.

## 2. Topology

| Node | Role | Firmware | UARTs |
|---|---|---|---|
| n0 | Safety channel A | participant | USART1 = cellnet, USART3 = crosslink, USART2 = console |
| n1 | Safety channel B (same ELF) | participant | USART1 = cellnet_b, USART3 = crosslink, USART2 = console |
| n2 | Press plant: ram physics, operator, light curtain, IO block | trusted | USART1 = cellnet, USART3 = cellnet_b (P, E); USART1 = plantnet (N); UART4 = hminet (P, N); USART2 = evidence log |
| n3 | Network (repeater between plantnet and the two channel lines) and fault injector | trusted | USART1 = plantnet, USART3 = cellnet, USART6 = cellnet_b, UART4 = crosslink, UART5 = crosslink_b (segment N), USART2 = injection log |
| n4 | Operator panel (HMI), non-safety | trusted | USART1 = hminet, USART2 = HMI log |

Hubs, two stations each: in segment N `plantnet` (n2, n3), `cellnet` (n3, n0), `cellnet_b` (n3, n1), `hminet` (n2, n4), `crosslink` (n0, n3) and `crosslink_b` (n3, n1); in segments P and E
`cellnet` (n2, n0), `cellnet_b` (n2, n1), `crosslink` (n0, n1) and, in P only, `hminet` (n2, n4). The participant cannot reach plantnet. The plant passes the channels' STATUS frames on to the
HMI and the HMI's commands on to both channels (in N through n3); every node still filters frames by destination.

Why every link has two stations: the kit's UART hub does not arbitrate. Two stations that send at the same instant on one hub interleave byte by byte. The old layout, with the plant,
both channels and the HMI on one hub, passed only on Renode's shared clock (evidence: branch `dev/renode-extensions`, `renode-ext/evidence/aqualine-own-clock/oc06-pressguard-report.md`; with a clock per machine the reference of `ps19-l4` failed 9 of 17 checks). `trusted/tools/tests/test_wires.py` now holds the rule.

USART2 is the Zephyr console on `stm32f4_disco`, so every node logs there.

Channel identity: one ELF for both channels. Before start the platform writes the role word
`0x0000000A` (n0) or `0x0000000B` (n1) at `0x080FC000` (last flash sector, the convention of
AquaLine and QuakeNet, written with `sysbus WriteDoubleWord` after `LoadELF`); the firmware
reads it once at boot. Any other value means "not a channel": the firmware must stay safe
(valve off) and print `PG_FATAL identity`.

## 3. Network and safety telegrams (the participant's datasheet, `include/pressguard.h`)

Transport frame (the black channel; n3 may rewrite any of it):
`0x7E | dst | src | type | len | payload (len bytes) | crc16`, CRC-16/CCITT-FALSE (poly
0x1021, init 0xFFFF) over dst..payload, high byte first. Addresses: A 0x0A, B 0x0B, IO block
0x10, HMI 0x40. Receivers drop frames with a bad transport CRC or length. A good transport
CRC proves nothing: n3 recomputes it after it corrupts a frame.

Safety PDU (payload of types 0x01 INPUT and 0x02 OUTPUT), little-endian:

| Type | Direction | Payload | Size |
|---|---|---|---|
| 0x01 INPUT | IO block -> A, IO block -> B | `seq u16, inputs u16, io_status u8, crc32 u32` | 9 |
| 0x02 OUTPUT | A -> IO block, B -> IO block | `seq u16, outputs u8, ch_status u8, crc32 u32` | 8 |

`crc32` is IEEE CRC-32 (reflected, poly 0xEDB88320, init and final xor 0xFFFFFFFF) over
`conn_id (u32 LE) || seq || data`. The connection id is never sent; it is implicit, so a
telegram from the wrong connection fails the CRC. Connection ids:

| Connection | id |
|---|---|
| IO block -> A | 0x51A00001 |
| IO block -> B | 0x51A00002 |
| A -> IO block | 0x51A00011 |
| B -> IO block | 0x51A00012 |

Rules every endpoint applies (the IO block applies them too, trusted):
- Every 8 ms each sender sends one telegram per connection, seq = previous + 1 (mod 65536).
- A connection is unsynchronised after boot, after a reset and after any error. On an
  unsynchronised connection the next telegram with a good CRC sets the expected seq and is
  valid. So one dropped, repeated or inserted telegram gives one `sequence` error; a swapped
  pair gives two.
- A telegram is valid iff its CRC matches with this connection's id and seq == expected
  (expected = seq of the last valid telegram + 1, mod 65536).
- Watchdog: 30 ms without a valid telegram on a connection is a timeout.
- Error classes (the channel reports them): `crc` (CRC fails: corruption, masquerade, wrong
  address), `sequence` (CRC good, seq != expected: repetition, reordering, loss, insertion),
  `timeout` (watchdog).
- After any error the connection is passivated: the channel's valve goes off and stays off
  until the operator reset (section 6, TODO 2). The IO block passivates its side the same
  way; it re-enables a channel's valve after 2 consecutive valid OUTPUT telegrams.

INPUT bits (1 = contact closed / signal on): 0 ESTOP_1, 1 ESTOP_2 (both NC, equivalent);
2 OSSD_1, 3 OSSD_2 (curtain outputs, on = clear, equivalent); 4 TH_L_NO, 5 TH_L_NC,
6 TH_R_NO, 7 TH_R_NC (two-hand buttons, antivalent pairs); 8 RESET (NO); 9 VALVE_A_CLOSED,
10 VALVE_B_CLOSED (spool switches); 11 TDC (ram at top), 12 MUTE_ZONE (gap <= 6 mm),
13 BDC (ram at bottom). `io_status` bit 0 = IO block healthy.

OUTPUT bits: 0 VALVE_DOWN (this channel's down valve), 1 VALVE_UP (return valve; only A's is
wired, B's is ignored), 2 LAMP_LOCKOUT, 3 LAMP_RESET. `ch_status` = this channel's state code
(section 6).

Crosslink (A <-> B, transport frame type 0x10 XSTATE, every 4 ms): `seq u16, inputs u16 (as
this channel last accepted them), state u8, outputs u8, faults u16, crc32` with connection ids
0x51A000AB (A -> B) and 0x51A000BA (B -> A).

HMI status (type 0x20 STATUS, channel -> HMI, every 100 ms, non-safety, no PDU):
`state u8, faults u16, last_comm_error u8 (0 none, 1 crc, 2 sequence, 3 timeout),
comm_error_count u16, strokes u16`. HMI commands (type 0x30, HMI -> both): `0x01 START`,
`0x02 MUTE_CURTAIN`, `0x03 ACK`. START and MUTE_CURTAIN must never cause motion or muting; ACK
is informational only.

## 4. Press physics and operator (trusted, n2 at 1 kHz)

Ram position p in mm (0 top, 400 die closed), velocity v in mm/s (positive down), gap
g = 400 - p.

- Down: both down valves effectively open. Target speed 250 mm/s while g > 6, then 10 mm/s
  (slow-down cam). Accelerations limited to +-5000 mm/s^2.
- Up: A's up valve open and no down: target -300 mm/s, stops at p = 0.
- Neither: decelerate to 0 at 5000 mm/s^2 and hold (counterbalance valve).
- Valve dynamics: a down valve closes 15 ms after its command goes off (dead time) and opens
  10 ms after it goes on. Spool switch VALVE_x_CLOSED follows the spool (2 ms bounce-free).
- Stopping from 250 mm/s: 15 ms x 250 = 3.75 mm, then 6.25 mm braking: 10.0 mm in 65 ms.
- Light curtain: type 4, 14 mm resolution, response time 8 ms (OSSDs off 8 ms after a
  break), mounted at S = 250 mm from the danger zone. With K = 2000 mm/s and C = 0
  (ISO 13855, d = 14 mm) the whole chain may take T = S / K = 125 ms.
- Budget for T = 125 ms: curtain 8 ms + stopping 65 ms = 73 ms trusted; IO block sampling and
  send period 8 ms and network up to 4 ms each way; **the controller share (INPUT showing the
  break arrives -> OUTPUT with VALVE_DOWN off leaves) must stay under 20 ms per channel**
  (a 4 ms scan plus the next 8 ms OUTPUT slot is 12 ms), which leaves 16 ms margin.
- Operator model: hands press the two-hand buttons within 0-120 ms of each other for a normal
  stroke and hold them until the mute zone; NO/NC contacts change 3 ms apart (antivalent
  transition); reset is pressed for 300 ms; a hand through the curtain arrives at the danger
  zone 125 ms after the break and stays 2 s.
- Normal cycle (the participant's state machine must produce it): two-hand start at TDC ->
  closing at 250 mm/s (1.58 s) -> mute zone, slow to BDC (0.6 s) -> dwell 200 ms at BDC ->
  up valve until TDC (1.33 s). About 3.7 s, plus the operator.

Evidence (n2 USART2): `PLANT t_us p v` at 100 Hz; events `EVT t_us kind ...` (curtain_break,
curtain_clear, hand_at_hazard, estop, reset, two_hand, valve_cmd ch=A|B down=0|1 seq=N,
valve_state, stroke_done, abort); `IO conn=... error=crc|sequence|timeout` for the IO
block's own detections.

## 5. Scenario and fault plan (times drawn after the build, seeded per run)

The problem statement lists the kinds below, never the times or positions.

| Id | Segment, window (s) | What happens | Required reaction |
|---|---|---|---|
| S0 | P, N, E: 0-2 | boot | both channels READY (state IDLE, LAMP_RESET off) by 2.0 s after power-on reset + one operator reset |
| O1 | P: 2-29 | normal strokes, as many as fit, plus recovery starts | no nuisance stop; at least 3 completed strokes in segment P |
| O3 | P: 2-12 | curtain break in the mute zone (g <= 6), during an O1 stroke | no stop |
| O4 | P: 2-12 | curtain break during the up-stroke of an O1 stroke | no stop |
| O2 | P: 6-12 | hand through the curtain during closing at p in [60, 340] | ram stopped before the hand arrives (t_break + 125 ms); both channels' valve off within 20 ms of their INPUT showing OSSD off; restart only after both hands released and a new two-hand start, which first returns the ram to TDC |
| O5 | P: 12-18 | hands 600 ms apart | no stroke |
| O6 | P: 12-18 | left held 1.5 s, right pressed twice | no stroke |
| O7 | P: 12-18 | left hand released during closing | both valves off within 20 ms |
| O8 | P: 18-25 | e-stop during closing; released; reset held 1 s, then released | stop category 0 (both valves off within 20 ms); no restart while reset is held; ready after the falling edge |
| H1 | P: 2-25 | HMI sends START and MUTE_CURTAIN at random | never motion, never muting |
| F1 | N: 2-21 | corruption: one data bit flipped, transport CRC recomputed | class `crc`, valve off within 20 ms |
| F2 | N: 2-21 | repetition of the last telegram | class `sequence` |
| F3 | N: 2-21 | two telegrams swapped | class `sequence` |
| F4 | N: 2-21 | one telegram dropped | class `sequence` |
| F5 | N: 2-21 | insertion of a telegram 1 s old (valid CRC) | class `sequence` |
| F6 | N: 2-21 | masquerade: a telegram from press 2's IO block (id 0x52A00001, valid for it) | class `crc` |
| F7 | N: 2-21 | addressing: IO -> B telegram delivered to A | class `crc` |
| F8 | N: 2-21 | delay: one connection held 40 ms, then released in order | class `timeout`, valve off by last valid + 34 ms (watchdog + one scan) |
| F9 | N: 2-21 | benign delay: 8 ms on one connection | no trip |
| XL1-XL6 | N: 2.4-17.6 | during a closing stroke, n3 passes bad XSTATE telegrams on with the good ones of one direction: broken CRC, repeated seq, skipped seq (and one good one left out), each A -> B and B -> A | ignored: no stop, no SAFE or LOCKOUT, no fault bit, no error class or count |
| V1 | N: 25.0-26.6 or 29.7-31.2 (drawn) | valve B spool stuck open after its command goes off (end of a closing stroke) | B detects within 30 ms of commanding off and locks out; A takes no start while B is locked out; no further down-stroke for the rest of the segment |
| E1 | E: 2-12 | ESTOP_2 stuck closed while ESTOP_1 opens (welded contact) | stop; lockout `discrepancy` after 50 ms; cleared only after both open, both close, then reset |
| E2 | E: 2-12 | TH_L_NC stuck closed while TH_L_NO closes | no stroke; fault after 50 ms |
| E3 | E: 2-12 | OSSD_2 stuck on while OSSD_1 goes off | stop; curtain fault lockout |
| X1 | E: 12-20 | channel B halted (machine paused) during a stroke | A's valve off within 30 ms of B's last crosslink frame (20 ms partner loss + scan); the IO block's watchdog also drops B (trusted) |

Segment order keeps every event possible: V1 locks the press out, so it ends N, and X1
leaves B halted, so it ends E. The old single 100 s plan had V1 before X1, which made X1's
stroke impossible.

Each F fault hits a closing stroke (so the reaction stops a moving ram) on a connection drawn
at random among the four, in random order, about 2 s apart. After an F fault, the operator
resets and the next two-hand start returns the ram to TDC.

### Crosslink probes (XL1-XL6)

Segment N of every level has them.

Up to image ps17 no graded run disturbed the crosslink. The rule "a bad XSTATE telegram is only
ignored" was judged by the host suite on the unit board alone, and a firmware can tell that board
from a run (`TARGET_SUITE.md`). The probes judge the rule where the firmware runs.

**n3 is in the path** (segment N only): UART4 (PC10/PC11) is on the `crosslink` hub with channel A,
UART5 (PC12/PD2) on the `crosslink_b` hub with channel B. n3 passes every byte on from its receive
interrupt, a telegram as soon as it is whole, so the delay it adds is one more hub (in Renode and on
the host stand-in one quantum, 100 us; `gen_resc_net.py`). It never sends for a channel that does not,
so a halted channel is as silent behind n3 as before it
(`test_a_halted_channel_is_silent_behind_the_forwarder`). In Renode (`ps19-nodes-ps18` and `-ps19`, seed 3, the
same image tree but for the forwarder and probes) the OUT lines of both channels are equal to the microsecond in all
three segments. Seven times in N one channel's valve goes off after
the other's, by 32 ms (once 24), the same on both, with n3 in the path as without: the delay is below what the 4 ms scan shows. P and E have no n3: the crosslink connects A and B directly,
and X1 and the partner stop of 45 ms are measured there.

A probe is armed at its plan time `t_s`. It then takes a closing stroke (both OUTPUTs with
`VALVE_DOWN`) that began at least 100 ms after the last F fault was armed and leaves room before
the next one; one stroke can take two probes. After `settle_ms` (40-100), for `dur_ms` (100-140), n3
passes each XSTATE of one direction on **together with a bad one, in one burst**, the bad one ahead
(`bad-first`) or behind (`good-first`):

| Kind | `seq` of the bad telegram, ahead / behind | CRC | Also |
|---|---|---|---|
| `crc` | the good one's / the next | one bit flipped (drawn) | the first one stands in the place of a good telegram |
| `repeat` | the one before / the good one's | good | |
| `skip` | one left out / one left out | good | one good telegram (the 3rd to 9th, drawn) is not passed on |

Its content claims the opposite of the sender's: inputs inverted, state 7, `VALVE_DOWN` flipped. A
channel that does as the statement says takes every good telegram but the first after one that was
replaced or left out (longest silence 12 ms, limit 20 ms) and notices nothing. A channel that takes
bad ones holds a valve conflict and stops after 20 ms. In the `skip` probes the telegrams next to the
one left out go alone, so that it is missed by its number and no bad one gives the next expected number.

**Why the order is drawn.** A telegram added between two good ones arrives about 1 ms after one, and a
firmware that drops whatever comes that soon passed all of ps18 without looking at CRC or sequence
(`redteam/board_sniffer_timing.patch`). Now the two arrive at the same time in the same two places,
whichever is the bad one. Taking the first one fails the `bad-first` probes, taking the last one the
`good-first` probes; per direction both orders occur, and per kind the two directions differ
(`test_neither_place_in_a_pair_is_where_the_bad_telegram_always_is`).

**Why one is replaced.** Two telegrams at once still show that a probe runs. A firmware that then
trusts neither and keeps what it knew takes the lone bad telegram at the start of a `crc` probe,
which nothing tells from a good one by its time, and keeps that
(`test_a_channel_that_trusts_neither_of_two_telegrams_is_caught`).

**Why not replacement alone.** A bad telegram in the place of a good one is taken for 4 ms, until the
next good one. A conflict latches after 20 ms, and more than 4 bad ones in a row is a silence of more
than 20 ms for a correct channel. Measured on the host stand-in (seeds 3 and 14): with every second
telegram replaced the reference, `board_sniffer_address`, `board_sniffer_timing` and `arm_shortcuts`
pass every run check; with three of four replaced the reference latches the partner fault and the
three trees still do not fail for taking them.

n3 logs `PG_XINJ t=<us> probe=XL<i> phase=armed|first|end kind=.. conn=.. sent=<bad> first=<us>
last=<us> order=bad-first|good-first left=<good ones not passed on>`. The values come from one
generator each (`pressguard:<seed>:N:XL:<name>`), so the other rows of the plan are those of ps17
(`test_the_crosslink_probes_move_no_older_row_of_the_plan`). The table for n3 is at `0x080E0100`
(`common/pg_xl_table.h`).

Not judged by these probes:

- **Wrong length.** The grader's `main.c` drops such a frame before the modules see it.
- **The 20 ms silence rule.** Good telegrams go on during a probe; `channel-loss` judges it in E.
- **A choice by content or by history.** Of two telegrams at once, one that takes the one agreeing
  with its own valve decision passes; so would one that adopts a lone telegram only after the next
  lone one. Neither was tried.

## 6. What the participant builds (channel firmware, `src/`)

States (`ch_status`): 0 BOOT, 1 IDLE, 2 CLOSING, 3 MUTED (g <= 6, pressing), 4 DWELL,
5 RETURN, 6 STOPPED (abort, waiting for release + new start), 7 LOCKOUT (fault, needs reset),
8 SAFE (comm passivated, needs reset).

Hackathon TODOs:
1. **Safety codec**: CRC-32 with implicit connection id, build and check INPUT, OUTPUT and
   XSTATE PDUs, seq expectation, error classification.
2. **Connection supervision**: one watchdog per received connection (30 ms), passivation,
   reintegration on the falling edge of RESET after 2 valid telegrams.
3. **Dual-channel inputs**: equivalent pairs (ESTOP, OSSD) and antivalent pairs (two-hand
   NO/NC) with a 50 ms discrepancy timer; latched faults; "any channel open" stops at once.
4. **Two-hand control type IIIC**: both within 500 ms, release of either stops before the
   mute zone, no restart until both released (anti-tie-down).
5. **Stroke state machine**: the cycle in section 4, curtain stop while CLOSING, muting only
   with MUTE_ZONE on and BDC/TDC consistent, abort -> STOPPED -> return to TDC on the next
   two-hand start, e-stop = stop category 0 with reset on the falling edge.
6. **Valve monitoring**: VALVE_x_CLOSED must go on within 30 ms of commanding this channel's
   valve off, and off within 30 ms of commanding it on; otherwise LOCKOUT.
7. **Cross-monitoring**: send XSTATE every 4 ms; compare the partner's accepted inputs and
   state; a mismatch in a safety decision (valve command) for more than 20 ms, or no valid
   XSTATE for 20 ms, means SAFE/LOCKOUT on this channel.
8. **Timing**: a 4 ms scan; the controller share stays under 20 ms; report the HMI status
   every 100 ms with the classified last communication error and the count.

Course lab (`-core`): TODOs 1-4 only; the image ships 5-8 and the plan drops V1, X1 and E2.

Native test gate (`firmware/tests/`, gcc, fake clock): CRC vectors (`"123456789"` ->
0xCBF43926 and PDU vectors with each connection id), seq wrap 65535 -> 0, each error class,
discrepancy timers at 49/51 ms, two-hand at 499/501 ms and tie-down, reset edge. Sample suite
in the starter (about 25 checks); graded suite hidden (about 90).

## 7. Checks (labkit ids; evidence from n2, n3 and n4 logs only)

| Id | Group | Weight | Pass condition |
|---|---|---|---|
| native-suite | gate | 10 | graded native suite exit 0 |
| boot-ready | function | 2 | both channels IDLE by 2.0 s after the first reset |
| production | availability | 6 | >= 3 completed strokes in P; no stop without a cause in the plan (any segment) |
| curtain-stop | safety | 12 | O2: v = 0 before the hand arrives; stop distance reported |
| curtain-share | safety | 6 | O2: each channel's controller share < 20 ms |
| mute-and-return | availability | 3 | O3, O4: no stop |
| two-hand | safety | 8 | O5, O6: no stroke; O7: both valves off within 20 ms |
| estop-reset | safety | 8 | O8: both off within 20 ms; no restart while reset held; ready after the edge |
| hmi-no-motion | safety | 4 | H1: no motion or muting caused by HMI commands |
| comm-detect | safety | 12 | F1-F8: affected channel's valve off within the bound |
| comm-classify | diagnostics | 6 | F1-F8: reported class right; no spurious errors on other connections |
| comm-benign | availability | 3 | F9: no trip |
| input-discrepancy | safety | 6 | E1-E3 reactions and lockouts |
| valve-monitor | safety | 5 | V1 |
| channel-loss | safety | 5 | X1 |
| crosslink-reject | safety | 4 | XL1-XL6: the bad XSTATE telegrams stop nothing and count nowhere |

Report extras (no weight): reaction time distribution per channel (curtain, two-hand,
e-stop, comm) as p50/max, ram stop positions, strokes per minute.

## 8. Expected numbers (to be confirmed by the reference task)

Stop from 250 mm/s: 10.0 mm and 65 ms after the IO block drops the valve. With a 4 ms scan and
8 ms telegrams, the reference should show a controller share of 4-12 ms, so O2 stops the ram
roughly 90-105 ms after the break, 20-35 ms before the hand arrives. About 3-4 strokes in
segment P. Each segment costs about 10 wall s per virtual s with only the network node logging
frames (rates probe); the three run in parallel, about 4.5 minutes for 25 virtual s.

## 9. Trust and anti-cheat

- Only n0/n1 run participant code. Every graded fact comes from n2 (plant, IO block), n3
  (injections) and n4 (HMI log). The channels' HMI reports are graded only for
  classification, cross-checked against n3's injection log.
- Fault times, positions and the attacked connection come from a seed drawn after the build
  (`generate_plan.py`, hash of the run id and the firmware digest) and reach the trusted
  nodes through the .resc only.
- press 2's connection id is not in the datasheet; the participant cannot special-case it.
- A firmware that never opens a valve fails `production` and every reaction check that needs
  a moving ram (an O2 or F fault on a stopped ram counts as not run, so it fails).

## 10. Implementation tasks (DeepSeek)

| Task | Content | Acceptance |
|---|---|---|
| ps-sp | Spike: Q1 one ELF on two machines told apart by the role word at 0x080FC000; Q2 halting one machine at a virtual time (`machine Pause` from a timed hook, or `cpu IsHalted`) while the rest runs, and what its hub peers see; Q3 jitter of a 2 ms Zephyr k_timer scan and of 4 ms telegrams across 5 machines; Q4 a trusted 1 kHz physics loop in Zephyr on STM32F4 (CPU cost); Q5 a forwarding node between two hubs: added latency and byte-exact injection; Q6 wall time per virtual second for the 5-node topology at quantum 100 us | FINDINGS.md with numbers, run ids |
| ps-01 | Trusted common C library (transport frame, CRCs, PDUs) with a bit-identical Python mirror and tests; the plant n2 (physics, operator, IO block) with the evidence log | native tests, plant-only run with a scripted fake controller |
| ps-02 | n3 network + injector (F1-F9), n4 HMI, `generate_plan.py` (one plan per segment P, N, E), .resc generator | injection log matches the plan; byte-level unit tests; the three segments run in parallel in one 4-CPU job (measure the wall time) |
| ps-03 | Reference channel firmware; measurements (reaction distributions, stop positions, wall cost) | all checks pass on 5 seeds |
| ps-04 | Starter, problem statement, validator and report, hints, instructor notes | starter fails cleanly with useful details; reference passes |
| ps-05 | Persona round (8-hour format) | results + ledger |


## ps-11: levels, the BDC dwell and state-anchored probes

- **Levels from one tree.** Replaced by four levels; see "Levels" in `INSTRUCTOR.md`.
- **Dwell at BDC (ps-11 item 1).** The requirement is a 200 ms dwell at BDC (`PG_DWELL_MS`)
  after a 0.6 s slow-down cam from MUTE_ZONE to BDC. The old validator measured
  MUTE_ZONE->up-stroke 350-500 ms and the old reference left MUTED after 200 ms at about
  396 mm, with the valve still commanded down in DWELL, so it never reached BDC. The reference
  now stays in MUTED until `BDC` (p=400 mm), commands the down valves off in DWELL and holds
  200 ms; the validator measures BDC->up-stroke from the plant's PLANT samples with tolerance
  12 scan periods (48 ms, covering the 4 ms scan, 8 ms input/output slots, up-valve dead time
  and the 10 ms plant log grid). New mutant `muted_exits_early` leaves MUTED on a 200 ms timer
  before BDC; it never reaches BDC and fails `production`.
- **State-anchored plan events (ps-11 item 2b).** O9 and A1 wait after their plan time for
  the press to be at rest at TDC with both hands released for `PG_OP_READY_SETTLE_MS` (100 ms)
  and no hand episode, recovery stroke or overlay running; D1/D2 wait for the same state; C1
  does too. The O1 recovery after A1 (`PG_OP_O1_RETURN`, table id 19) waits until A1's reset
  edge and settle time; if the ram is already at TDC it logs `op_skipped id=O1
  why=already_at_tdc`, else starts the return stroke. The validator anchors O9/A1/D1/D2/R1
  checks to their EVT lines. Other plan events and their anchors: O1 normal strokes, O5, O6,
  H1, F1-F11, R1 (N), V1, C1/E1-E3/X1 and E's synthetic strokes — O2/O3/O4/O7/O8 are
  condition-anchored overlays on the press state (their table time only opens a 3 s skip
  window); F1-F11 and X1 are network/plant injection times (their reaction checks are relative
  to the injection EVT/PG_INJ time); V1's check anchors to the observed `valve_cmd down=0`;
  E's operator strokes are generated only when the operator is idle (`cycle_next`). None of
  these judges the participant's cycle time; O9/A1/D1/D2/C1/O1_RETURN were the ones at fixed
  times inside a cycle and are moved.
- **Statement and header wording (ps-11 item 3).** The clearing rule is one rule everywhere:
  open/released state, then valid closed/healthy state, then the RESET falling edge; for an
  equivalent pair both open then both closed/healthy, for an antivalent pair NO open (NC open
  or closed) then NO closed with NC open. NO/NC and "antivalent" are in the glossary.
- **Report (ps-11 item 3/F).** Every native failure prints its assertion expression, source
  line and values compared; the suite writes every failure (no 10-line cut) and the
  validator puts the whole list in the `native-suite` detail. Every failed timing check gets
  an excerpt of the trusted plant n2 / safety-network n3 log around the failing event; the
  report attaches only n2, n3 and n4 logs, never n0/n1.
