<!-- level 1 -->
# PressGuard: two-channel safety controller for a hydraulic press (level 1: two-hand control and monitoring)
<!-- end -->
<!-- level 2 -->
# PressGuard: two-channel safety controller for a hydraulic press (level 2: the black channel)
<!-- end -->
<!-- level 3 -->
# PressGuard: two-channel safety controller for a hydraulic press (level 3: safety inputs and the scan)
<!-- end -->
<!-- level 4 -->
# PressGuard: two-channel safety controller for a hydraulic press (level 4: the stroke state machine)
<!-- end -->

> **PressGuard has four levels.** Each level starts from a finished solution of the level before it, with only that level's modules open, so you write one part of the controller at a time and the rest of the machine already works. The file `LEVEL.md` next to this one names the level of this session.
>
<!-- level 1 -->
> **This is level 1.** You write `twohand.c`, `valvemon.c` and `crossmon.c` (about 150 lines). The other five modules are given complete.
<!-- end -->
<!-- level 2 -->
> **This is level 2.** You write `supervision.c` and the open functions of `pg_codec.c` (about 140 lines). The other six modules are given complete.
<!-- end -->
<!-- level 3 -->
> **This is level 3.** You write `inputs.c` and the function `pg_scan()` in `scan.c` (about 200 lines). The other six modules are given complete.
<!-- end -->
<!-- level 4 -->
> **This is level 4.** You write the function `pg_stroke_step()` in `stroke.c` (about 165 lines). The other seven modules are given complete.
<!-- end -->
<!-- level 1 -->
>
> All 17 checks are graded. The untouched starter already passes `boot-ready`, `hmi-no-motion`, `comm-classify` and `run-completes`; they must still pass at the end.
<!-- end -->
<!-- level 2,3,4 -->
>
> All 17 checks are graded. The untouched starter passes only `hmi-no-motion`, because its press never moves, and `run-completes`; both must still pass at the end.
<!-- end -->

A metal shop bought a used 60-tonne hydraulic press. Its safety controller died, and the shop needs a replacement before Monday. The press has a light curtain in front of the tool, a two-hand control desk, an emergency stop, two down-stroke valves in series with position switches, and a remote IO block. The IO block talks to the controller over the shop's ordinary serial network, which is shared with the operator panel. That network is not trusted: treat it as a black channel and protect every telegram yourself.

There are two safety channels, A and B. Each channel is an STM32F4 board running your firmware. One ELF runs on both boards; a role word in flash tells the board whether it is A or B. Each channel has its own down valve. Both valves must be open for the ram to move, so either channel alone can stop the ram. This arrangement is called 1oo2 (one-out-of-two).

Your job is to finish the channel firmware. The starter builds and boots, and it fails the checks with readable reasons. Time is real time: 1 virtual second is 1 second. The acceptance test is three runs ("segments") from power-on, at most 36 virtual seconds each: **P** (production and operator), **N** (network faults, then a stuck valve) and **E** (input faults, then channel loss). The fault times and positions are drawn from a seed after your firmware is built. They are never fixed constants you can special-case. Each run prints its seed as `PG_SEED=<n>` in the first line of the run log and in the report header; set `PG_SEED=<n>` to replay the same plan.

## Glossary

| Term | Meaning in this task |
|---|---|
| Safety controller | A controller whose outputs are arranged so a fault cannot leave the machine in a dangerous state. Here two independent channels drive two valves in series. |
| 1oo2 | One-out-of-two: two channels each can stop the ram; both must command a valve on for it to open. |
| Black channel | A communication path that may change, drop, repeat, delay or insert any bytes. The safety function must be implemented by the endpoints, not trusted to the path. |
| IO block | The remote input/output block at the press. It samples the press inputs and drives the valves. It is trusted firmware, not yours. |
| HMI | Human-machine interface: the operator panel. Its commands are not safety commands. |
| Telegram | One transport frame on the wire, carrying one PDU. |
| PDU | Protocol data unit: the payload inside a transport frame (INPUT, OUTPUT, XSTATE, STATUS or HMI command). |
| Transport frame | The byte framing around a PDU: sync byte, addresses, type, length, payload and CRC-16. |
| CRC-16/CCITT-FALSE | Transport checksum: polynomial `0x1021`, initial value `0xFFFF`, no reflection, no final XOR, sent high byte first. |
| CRC-32 | IEEE CRC-32: reflected polynomial `0xEDB88320`, initial and final XOR `0xFFFFFFFF`. The safety PDUs fold an implicit connection id into it. |
| OSSD | Output signal switching device: the light curtain's two safety outputs. Both are on when the curtain is clear; both go off after a break. |
| Muting | Temporarily ignoring a curtain break while the ram is in the mute zone (`MUTE_ZONE` on, gap at most 6 mm). |
| NO (normally open) | A contact that is open when its button is released and closed when the button is pressed. |
| NC (normally closed) | A contact that is closed when its button is released and open when the button is pressed. |
| Two-hand control type IIIC | ISO 13851 two-hand control: both buttons must be pressed at most 500 ms apart, releasing either stops the stroke before the mute zone, and the buttons must be released before another start. |
| Equivalent pair | Two inputs that must agree: `ESTOP_1`/`ESTOP_2` (both NC contacts closed for healthy), and `OSSD_1`/`OSSD_2` (both on for clear). |
| Antivalent pair | A normally open (NO) and a normally closed (NC) contact of one button (`TH_x_NO`/`TH_x_NC`). Pressed is NO closed and NC open. A disagreement is the two contacts closed together, for example NC stuck closed while NO closes. Released (open) is NO open, with NC open or closed. |
| Discrepancy time | The time a pair may disagree before it becomes a latched fault: longer than 50 ms. |
| Passivation | Removing the safety output after a communication error: the channel's valve is commanded off and stays off until the operator reset. |
| Reintegration | Returning a passivated connection to service on the falling edge of `RESET`, after two valid telegrams in a row. |
| Stop category 0 | An immediate stop by removing power from the actuators: both down valves off at once, with no controlled braking sequence. |
| TDC | Top dead centre: the ram is at the top of its travel, position 0 mm. |
| BDC | Bottom dead centre: the ram is at the die, position 400 mm. |
| Cross-monitoring | Each channel sends its state to the other every 4 ms and compares the partner's valve decision with its own; a disagreement or silence longer than 20 ms is a fault. |
| Lockout | State 7 LOCKOUT: a latched input or valve fault; the press will not start again until the fault is cleared and the operator resets. |
| Controller share | The part of the reaction time that your channel uses: from the INPUT telegram that shows the curtain off arriving to the OUTPUT telegram with `VALVE_DOWN` off leaving. The IO block measures it at its own end, from sending that INPUT to accepting that OUTPUT, so the network time is inside the measured value. |
| `valve_cmd` | A line of the plant log `n2.log`: the IO block has switched a valve command (`down=1` on, `down=0` off, `up` the same). |
| `stroke_done` | A line of `n2.log`: the ram went from TDC to BDC and back to TDC. |
| STATUS `err`, `count` | `last_comm_error` and `comm_error_count` of the STATUS telegram, as the panel logs them. |
| Connection id | An implicit 32-bit number for each direction of each connection. It is not sent on the wire; it is hashed into the CRC-32 so a telegram from another connection fails the check. |
| Watchdog | A timer that raises a `timeout` error when the last valid telegram on a connection is 30 ms old or older. |
| Spool switch | A position switch on a valve spool (`VALVE_A_CLOSED`, `VALVE_B_CLOSED`). It is on when the valve is closed. |
| Sequence number | A 16-bit counter in each PDU. Each sender adds one (mod 65536) for the next telegram on a connection. |
| Falling edge | A signal changes from on (1) to off (0). `RESET` is a momentary pushbutton: pressing gives a rising edge, releasing gives the falling edge. |
| Role word | The 32-bit word at flash address `0x080FC000`: `0x0000000A` means channel A, `0x0000000B` means channel B. Any other value means "not a channel": keep the valve off and print `PG_FATAL identity`. |

## The cell

Five Renode machines run `stm32f4_disco`. Only n0 and n1 run your code.

| Node | Role | Firmware | UARTs |
|---|---|---|---|
| n0 | Safety channel A | yours | USART1 = cellnet, USART3 = crosslink, USART2 = console |
| n1 | Safety channel B | yours (same ELF) | USART1 = cellnet_b, USART3 = crosslink, USART2 = console |
| n2 | Press plant: ram physics, operator, light curtain, IO block | trusted | USART1 = cellnet, USART3 = cellnet_b (segments P, E); USART1 = plantnet (segment N); UART4 = hminet (segments P, N); USART2 = evidence log |
| n3 | Network repeater between plantnet and the two channel lines, and fault injector (cell network and crosslink) | trusted | USART1 = plantnet, USART3 = cellnet, USART6 = cellnet_b, UART4 = crosslink, UART5 = crosslink_b (segment N), USART2 = injection log |
| n4 | Operator panel (HMI), non-safety | trusted | USART1 = hminet, USART2 = HMI log |

Every serial line has two stations. These are the UART hubs:

| Hub | Segments P and E | Segment N |
|---|---|---|
| `plantnet` | not used | n2 and n3 |
| `cellnet` | n2 and n0 | n3 and n0 |
| `cellnet_b` | n2 and n1 | n3 and n1 |
| `hminet` | n2 and n4 (segment P only) | n2 and n4 |
| `crosslink` | n0 and n1 | n0 and n3 |
| `crosslink_b` | not used | n3 and n1 |

In segment N the crosslink runs through n3, which passes every telegram on (and is where its crosslink faults happen).

Your channel cannot reach `plantnet`. It does not hear the other channel's frames on USART1, and it has no line to the HMI: the plant passes the channels' STATUS frames on to the HMI and the HMI's commands on to both channels (in segment N through n3). Your channel filters frames by destination address.

Traffic in the cell:

| Sender | Receiver | Frame type | When |
|---|---|---|---|
| IO block (n2) | A and B, one INPUT per channel | INPUT (0x01) | every 8 ms per connection |
| A | IO block | OUTPUT (0x02) | every 8 ms |
| B | IO block | OUTPUT (0x02) | every 8 ms |
| A | B, over the crosslink | XSTATE (0x10) | every 4 ms |
| B | A, over the crosslink | XSTATE (0x10) | every 4 ms |
| A and B | HMI (n4) | STATUS (0x20) | every 100 ms |
| HMI (n4) | both channels (address `0x00`) | HMI command (0x30) | at planned times, not periodic |

In segment N the IO block's INPUT goes n2 -> plantnet -> n3 -> `cellnet` (A) or `cellnet_b` (B) -> the channel. In segments P and E it goes from n2 over `cellnet` or `cellnet_b` to the channel. Your OUTPUT goes the same path back. n3 is the black channel: it may forward, hold, drop, repeat, insert, swap, corrupt or rewrite frames, and it recomputes the transport CRC after corrupting a frame.

The IO block applies the same safety rules to the OUTPUT connections that your channel applies to its INPUT connection. It detects OUTPUT errors (crc, sequence, timeout), passivates its side, and re-enables a channel's valve after two consecutive valid OUTPUT telegrams.

USART2 is the Zephyr console on every node. Your console lines are useful for debugging, but the graded evidence comes only from the trusted nodes n2, n3 and n4.

## The telegrams

### Transport frame

Every frame on the wire has this layout:

| Byte | Field | Value |
|---|---|---|
| 0 | sync | `0x7E` |
| 1 | dst | destination address |
| 2 | src | source address |
| 3 | type | frame type |
| 4 | len | payload length in bytes, at most 32 |
| 5 .. 5+len-1 | payload | PDU bytes |
| 5+len .. 6+len | crc16 | CRC-16/CCITT-FALSE, high byte first |

The fixed overhead is 7 bytes (`PG_OVERHEAD`), so the maximum frame is 39 bytes (`PG_MAX_FRAME`). The CRC-16 covers `dst`, `src`, `type`, `len` and the payload (everything after the sync byte and before the CRC). A receiver drops a frame with a bad transport CRC or a bad length.

Addresses:

| Address | Node |
|---|---|
| `0x00` | both channels (used as destination of HMI commands) |
| `0x0A` | channel A |
| `0x0B` | channel B |
| `0x10` | IO block |
| `0x40` | HMI |

Frame types and fixed payload sizes:

| Type | Name | Payload size |
|---|---|---|
| `0x01` | INPUT | 9 bytes |
| `0x02` | OUTPUT | 8 bytes |
| `0x10` | XSTATE | 12 bytes |
| `0x20` | STATUS | 8 bytes |
| `0x30` | HMI command | 1 byte |

A good transport CRC proves nothing about safety: n3 rewrites the transport CRC after it changes a frame. Your code must check the safety CRC-32 as well.

### Safety PDUs

All multi-byte fields are little-endian. Offsets are from the start of the PDU payload.

INPUT (type `0x01`, IO block -> A or IO block -> B, 9 bytes):

| Offset | Field | Size |
|---|---|---|
| 0 | `seq` | u16 |
| 2 | `inputs` | u16 |
| 4 | `io_status` | u8 |
| 5 | `crc32` | u32 |

OUTPUT (type `0x02`, A or B -> IO block, 8 bytes):

| Offset | Field | Size |
|---|---|---|
| 0 | `seq` | u16 |
| 2 | `outputs` | u8 |
| 3 | `ch_status` | u8 |
| 4 | `crc32` | u32 |

XSTATE (type `0x10`, A <-> B on the crosslink, 12 bytes):

| Offset | Field | Size |
|---|---|---|
| 0 | `seq` | u16 |
| 2 | `inputs` | u16 (the inputs this channel last accepted) |
| 4 | `state` | u8 |
| 5 | `outputs` | u8 |
| 6 | `faults` | u16 |
| 8 | `crc32` | u32 |

STATUS (type `0x20`, channel -> HMI, 8 bytes, no CRC-32 of its own; the transport CRC covers it):

| Offset | Field | Size |
|---|---|---|
| 0 | `state` | u8 |
| 1 | `faults` | u16 |
| 3 | `last_comm_error` | u8 |
| 4 | `comm_error_count` | u16 |
| 6 | `strokes` | u16 |

HMI command (type `0x30`, HMI -> both channels, dst `0x00`, src `0x40`, 1 byte): `0x01` START, `0x02` MUTE_CURTAIN, `0x03` ACK. START and MUTE_CURTAIN must never cause motion or muting. ACK is informational only.

`last_comm_error` is one of: 0 none, 1 crc, 2 sequence, 3 timeout. `comm_error_count` is the number of communication errors recorded on this channel's received INPUT connection since boot.

### Connection ids

Every safety PDU has an implicit connection id. It is never sent; it is treated as a little-endian 32-bit number and folded into the CRC-32 ahead of the PDU bytes.

| Connection | Id |
|---|---|
| IO block -> A (INPUT) | `0x51A00001` |
| IO block -> B (INPUT) | `0x51A00002` |
| A -> IO block (OUTPUT) | `0x51A00011` |
| B -> IO block (OUTPUT) | `0x51A00012` |
| A -> B (XSTATE) | `0x51A000AB` |
| B -> A (XSTATE) | `0x51A000BA` |

The CRC-32 of a PDU covers `conn_id (u32 LE) || pdu bytes before the crc32 field`. A telegram from another connection therefore fails as a `crc` error. One example is a telegram from another press's IO block: its CRC is valid for that press, not for this channel's connection id.

CRC check values: CRC-16/CCITT-FALSE of `"123456789"` is `0x29B1`. IEEE CRC-32 of `"123456789"` is `0xCBF43926`. With connection id 0 folded in first, `pg_crc32_conn(0, "123456789", 9)` gives `0x22896B0A`, because the four id bytes are part of the data.

### Worked example

Example INPUT from the IO block to channel A: `seq = 1`, `inputs = 0x2A5F`, `io_status = 0x01`, connection id `0x51A00001` (folded as the four little-endian bytes `01 00 a0 51` ahead of the PDU bytes).

The PDU, then the whole frame:

```
01 00 5f 2a 01 52 b4 e7 33
7e 0a 10 01 09 01 00 5f 2a 01 52 b4 e7 33 c4 f8
```

Byte by byte:

- PDU: `01 00` is `seq = 1` (u16 LE); `5f 2a` is `inputs = 0x2A5F`; `01` is `io_status`; `52 b4 e7 33` is CRC-32 `0x33E7B452` (u32 LE) over `01 00 a0 51 01 00 5f 2a 01` (connection id `0x51A00001` in LE, then `seq`, `inputs`, `io_status`).
- Frame: `7e` sync; `0a` dst = A; `10` src = IO block; `01` type = INPUT; `09` len = 9; the 9 PDU bytes; `c4 f8` is CRC-16 `0xC4F8` (high byte first) over `0a 10 01 09 01 00 5f 2a 01 52 b4 e7 33`.

### Sequence rules and error classes

Rules that every endpoint applies, including the IO block:

- Each sender sends one telegram per connection every 8 ms; `seq` is the previous value plus one, mod 65536.
- A connection is unsynchronised after boot, after a reset and after any error. On an unsynchronised connection the next telegram with a good CRC sets the expected sequence number and is valid. So one dropped, repeated or inserted telegram gives one `sequence` error; a swapped pair gives two.
- A telegram is valid only if its CRC matches with this connection's id and its `seq` equals the expected value (the last valid telegram's `seq` plus one, mod 65536).
- Watchdog: a connection is timed out as soon as its last valid telegram is 30 ms old (exactly 30 ms is a timeout). One silence is one `timeout` error, however long it lasts; the watchdog counts again only after another valid telegram.
- Error classes reported by a channel: `crc` (length or CRC-32 wrong with this connection id: corruption, masquerade, wrong address), `sequence` (CRC good, `seq` not the expected value: repetition, reordering, loss, insertion), `timeout` (watchdog).
- An error clears the `synced` flag, so the next good-CRC telegram resynchronises the connection.
- After any error on its INPUT connection a channel is passivated: its valve goes off and stays off until the operator reset. A `RESET` falling edge that comes before two valid telegrams in a row is lost: the channel waits for the next one. The IO block passivates its side the same way; it re-enables a channel's valve after two consecutive valid OUTPUT telegrams.
- A channel's `last_comm_error` and `comm_error_count` describe its received INPUT connection. The IO block's own error log covers the OUTPUT connections. A fault on one channel's connection must not make the other channel report an error.
- The crosslink is different: a bad XSTATE telegram (wrong length, CRC or sequence number) is only ignored. It passivates nothing and counts in no error counter. After a wrong sequence number the next telegram with a good CRC sets the expected number again. What counts there is the time since the last valid one (see "Cross-monitor" under "Time limits").

## The input word and the output word

INPUT bits (bit 1 means contact closed or signal on):

| Bit | Mask | Name | Meaning |
|---|---|---|---|
| 0 | `0x0001` | `ESTOP_1` | emergency stop NC contact 1 |
| 1 | `0x0002` | `ESTOP_2` | emergency stop NC contact 2 (equivalent pair with bit 0) |
| 2 | `0x0004` | `OSSD_1` | light curtain output 1 (on = clear) |
| 3 | `0x0008` | `OSSD_2` | light curtain output 2 (equivalent pair with bit 2) |
| 4 | `0x0010` | `TH_L_NO` | left two-hand button NO contact |
| 5 | `0x0020` | `TH_L_NC` | left two-hand button NC contact (antivalent with bit 4) |
| 6 | `0x0040` | `TH_R_NO` | right two-hand button NO contact |
| 7 | `0x0080` | `TH_R_NC` | right two-hand button NC contact (antivalent with bit 6) |
| 8 | `0x0100` | `RESET` | operator reset button, NO (on while pressed) |
| 9 | `0x0200` | `VALVE_A_CLOSED` | channel A down-valve spool switch (on = closed) |
| 10 | `0x0400` | `VALVE_B_CLOSED` | channel B down-valve spool switch (on = closed) |
| 11 | `0x0800` | `TDC` | ram at top (position 0 mm) |
| 12 | `0x1000` | `MUTE_ZONE` | gap at most 6 mm |
| 13 | `0x2000` | `BDC` | ram at bottom (position 400 mm) |

`io_status` bit 0 (`0x01`, `PG_IO_STATUS_HEALTHY`) means the IO block is healthy.

INPUT rules:

- `ESTOP_1`/`ESTOP_2` are an equivalent pair: both must be closed. Either one open stops at once, with no 50 ms wait.
- `OSSD_1`/`OSSD_2` are an equivalent pair: both on means clear. Either one off stops at once, with no 50 ms wait. A disagreement that lasts longer than 50 ms latches a discrepancy fault (exactly 50 ms does not).
- The two-hand pairs are antivalent. Pressed is NO closed and NC open. A disagreement is both contacts closed together (the E2 case: NC stuck closed while NO closes). A released button has NO open and is not a disagreement if NC also reads open. The same 50 ms limit applies.
- A latched discrepancy fault clears only on the falling edge of `RESET`, and only after the faulted pair has been seen in its open state and then in its valid closed state: for an equivalent pair (ESTOP, OSSD) both contacts open and then both closed/healthy; for an antivalent pair (two-hand) the button released (NO open, NC open or closed) and then pressed valid (NO closed and NC open). One contact that opens alone is not "seen open". Rising edges never clear a fault. Only a fault-free channel can start a stroke.
- `pg_inputs_stop_now()` is true while ESTOP or OSSD is not in its closed/clear state.

OUTPUT bits:

| Bit | Mask | Name | Meaning |
|---|---|---|---|
| 0 | `0x01` | `VALVE_DOWN` | this channel's down valve command |
| 1 | `0x02` | `VALVE_UP` | return valve command (only A's up valve is wired; B's is ignored) |
| 2 | `0x04` | `LAMP_LOCKOUT` | on in LOCKOUT, not in SAFE |
| 3 | `0x08` | `LAMP_RESET` | on from the moment an emergency stop or a fault is latched until the `RESET` falling edge that ends it |

Channel state codes (`ch_status`, XSTATE `state`, STATUS `state`):

| Code | Name | Meaning |
|---|---|---|
| 0 | BOOT | power-on state before the channel is ready |
| 1 | IDLE | ready, valves off |
| 2 | CLOSING | ram moving down |
| 3 | MUTED | ram in the mute zone (gap at most 6 mm), pressing |
| 4 | DWELL | ram at BDC, 200 ms dwell |
| 5 | RETURN | ram moving up towards TDC |
| 6 | STOPPED | aborted, waiting for release and a new start |
| 7 | LOCKOUT | fault latched, needs reset; `LAMP_LOCKOUT` on |
| 8 | SAFE | communication passivated or partner fault, needs reset; valve off |

Fault bits in XSTATE `faults` and STATUS `faults`:

| Bit | Mask | Name | Set while |
|---|---|---|---|
| 0 | `0x0001` | `PG_FAULT_ESTOP` | reserved, never set |
| 1 | `0x0002` | `PG_FAULT_OSSD` | an input discrepancy fault of any pair is latched |
| 2 | `0x0004` | `PG_FAULT_TWOHAND` | reserved, never set |
| 3 | `0x0008` | `PG_FAULT_COMM` | this channel's INPUT connection is passivated |
| 4 | `0x0010` | `PG_FAULT_VALVE` | the valve monitor's fault is latched |
| 5 | `0x0020` | `PG_FAULT_PARTNER` | the cross-monitor's fault is latched |

An emergency stop that both contacts show is no fault and sets no bit; the state says it.

## The press cycle and the channel states

### Press physics

The ram position `p` is in millimetres, 0 at TDC and 400 at BDC (die closed). Velocity `v` is positive down. Gap `g = 400 - p`.

- Down: both down valves effectively open. Target speed is 250 mm/s while `g > 6`, then 10 mm/s on the slow-down cam. Acceleration is limited to +-5000 mm/s^2.
- Up: A's up valve open and no down valve open. Target speed is -300 mm/s, stopping at `p = 0`.
- Neither: decelerate to 0 at 5000 mm/s^2 and hold (counterbalance valve).
- Valve dynamics: a down valve closes 15 ms after its command goes off (dead time) and opens 10 ms after it goes on. The spool switch follows the spool with a 2 ms bounce-free delay.
- Stopping from 250 mm/s takes 15 ms x 250 mm/s = 3.75 mm, then 6.25 mm of braking: 10.0 mm in 65 ms.
- Light curtain: type 4, 14 mm resolution, response time 8 ms (OSSDs go off 8 ms after a break). It is mounted at S = 250 mm from the danger zone. With K = 2000 mm/s and C = 0 (ISO 13855, d = 14 mm), the whole chain may take T = S / K = 125 ms.
- Budget for T = 125 ms: curtain 8 ms + stopping 65 ms = 73 ms trusted; the IO block sampling and 8 ms send period plus network up to 4 ms each way; **your controller share must stay under 20 ms per channel**. A 4 ms scan plus the next 8 ms OUTPUT slot is 12 ms.
- Operator model: for a normal stroke the hands press the two-hand buttons within 0-120 ms of each other and hold them until the mute zone. NO/NC contacts change 3 ms apart during an antivalent transition. A reset press lasts 300 ms. A hand through the curtain arrives at the danger zone 125 ms after the break and stays 2 s.
- Normal cycle: two-hand start at TDC -> closing at 250 mm/s (1.58 s) -> mute zone, slow to BDC (0.6 s) -> dwell 200 ms at BDC -> up valve until TDC (1.33 s). About 3.7 s, plus the operator's actions.

### Channel states and transitions

The stroke state machine owns `ch_status`, the valve decision and the fault latches. These are the transitions the specification gives:

| State | Meaning | Transitions stated by the specification |
|---|---|---|
| 0 BOOT | Power-on state; valves off. | To 1 IDLE once communication is permitted (synced, not passivated, two valid telegrams) and the E-stop pair is closed. No operator reset is needed. |
| 1 IDLE | Ready; valves off. | A valid two-hand start at TDC enters 2 CLOSING. A valid two-hand start below TDC enters 5 RETURN to bring the ram to TDC first; the following start at TDC closes. While the partner's last valid XSTATE says LOCKOUT or SAFE, a two-hand start is ignored: the partner's valve may be the one that no longer closes. |
| 2 CLOSING | Ram moving down; `VALVE_DOWN` on. | To 3 MUTED when `MUTE_ZONE` is on and the position switches are consistent (not TDC and BDC both on). To 6 STOPPED on a curtain break or on releasing either two-hand button. |
| 3 MUTED | Ram in the mute zone (gap at most 6 mm) on the 10 mm/s slow-down cam, still pressing; from the MUTE_ZONE edge to BDC is about 0.6 s. Time spent in MUTED is not the BDC dwell. | A curtain break does not stop. To 4 DWELL when BDC is on (ram at 400 mm); leaving MUTED earlier stops the ram short of BDC. |
| 4 DWELL | Ram at BDC (400 mm); valves commanded off for a 200 ms dwell (`PG_DWELL_MS`). | After 200 ms at BDC, to 5 RETURN. |
| 5 RETURN | Ram moving up; only A's `VALVE_UP` is wired. | Neither a curtain break nor releasing the buttons stops it. At TDC, to 1 IDLE; a completed full cycle increments the stroke count. |
| 6 STOPPED | Aborted, valves off. | After a curtain break or a released button: no reset is needed. Both buttons must be released, and the next two-hand start enters 5 RETURN; the start after that, at TDC, closes. (Reporting 1 IDLE once both buttons are released is also right.) After an emergency stop: stays here until the falling edge of `RESET` with the E-stop pair closed, then 1 IDLE. |
| 7 LOCKOUT | Latched input discrepancy or valve feedback fault; `LAMP_LOCKOUT` on; valves off. | To 1 IDLE on the falling edge of `RESET`, once the clearing condition is met: an input pair must have been seen open and then closed; the valve switch must agree with the command. |
| 8 SAFE | Communication passivated or partner fault; valves off; `LAMP_LOCKOUT` off. | To 1 IDLE on the falling edge of `RESET`: a passivated connection needs two valid telegrams in a row before that edge; the cross-monitor fault clears on the edge itself. |

**Emergency stop, in every state except LOCKOUT and SAFE:** when either E-stop contact opens, the channel switches all its valves off in that scan (`VALVE_UP` too) and enters 6 STOPPED. The stop is latched: while it is, no two-hand start moves the ram.

**A two-hand start that moves nothing is spent.** In LOCKOUT, in SAFE, during a latched emergency stop and while the partner reports a fault, a start is ignored and not remembered. After the reset, both buttons must be released and pressed again.

**Two faults at once:** LOCKOUT wins over SAFE.

## Time limits

| Limit | Value | Where it applies |
|---|---|---|
| Scan period | 4 ms | `pg_scan()` is called every 4 ms; all timers use the time passed in |
| INPUT / OUTPUT telegram period | 8 ms | each sender, per connection (`PG_TELEGRAM_MS`) |
| XSTATE period | 4 ms | crosslink between A and B (`PG_XLINK_MS`) |
| STATUS period | 100 ms | channel to HMI (`PG_STATUS_MS`) |
| Communication watchdog | 30 ms since the last valid telegram | INPUT connection (`PG_WATCHDOG_MS`); 29 ms is tolerated, exactly 30 ms is a timeout |
| Reintegration run | 2 valid telegrams in a row | `PG_VALVE_RUN`; valve may run again only after this and the `RESET` falling edge |
| Input discrepancy | longer than 50 ms | `PG_DISCREPANCY_MS`; exactly 50 ms is tolerated, 51 ms faults |
| Two-hand simultaneity window | at most 500 ms | `PG_TWOHAND_MS`; exactly 500 ms starts, 501 ms does not |
| Valve feedback limit | longer than 30 ms | `PG_VALVE_LIMIT_MS`; exactly 30 ms of disagreement is tolerated, 31 ms latches a fault |
| Cross-monitor | conflict or silence longer than 20 ms | `PG_CROSS_LIMIT_MS`; exactly 20 ms is tolerated, 21 ms latches |
| Dwell at BDC | 200 ms | `PG_DWELL_MS` in `stroke.h`; judged from the plant's truth at BDC with ±48 ms (12 scan periods) tolerance |
| Down valve close dead time | 15 ms | valve physics after `VALVE_DOWN` goes off |
| Down valve open dead time | 10 ms | valve physics after `VALVE_DOWN` goes on |
| Spool switch delay | 2 ms | `VALVE_x_CLOSED` follows the spool, bounce-free |
| Stopping from 250 mm/s | 10.0 mm and 65 ms | ram physics; includes 15 ms dead time and 10.0 mm travel |
| Curtain OSSD response | 8 ms | OSSDs go off 8 ms after a break |
| Hand travel from curtain | 125 ms | a hand through the curtain reaches the danger zone 125 ms after the break and stays 2 s |
| Controller share | under 20 ms | `curtain-share` check |
| Mute zone gap | at most 6 mm | `MUTE_ZONE` input bit, gap `g <= 6` mm |
| NO/NC contact separation | 3 ms | antivalent transition in the operator model |
| Normal hands apart | 0-120 ms | operator model for a normal two-hand start |
| Reset press length | 300 ms | operator model |
| Boot-ready deadline | 2.0 s after power-on | both channels IDLE in segments P and N |
| O2 reaction bound | ram at rest before break + 125 ms | `curtain-stop` check |
| O7, O8, E1, E3 valve-off bound | 28 ms after the contact opens | both down valve commands off: up to 8 ms until the next INPUT, then the controller share |
| F1, F2, F5, F6, F7 valve-off bound | 20 ms after the injection | `comm-detect` check |
| F3, F4 valve-off bound | 28 ms after the injection | the gap shows only in the next telegram, 8 ms later |
| F8 valve-off bound | 58 ms after the last valid telegram is sent | up to 4 ms on the network each way + watchdog 30 ms + scan 4 ms + OUTPUT slot 8 ms + one spare slot |
| Partner stopped, valve-off bound | 45 ms after the partner stops | cross-monitor 20 ms + scan 4 ms + OUTPUT slot 8 ms + up to 4 ms on the network + one spare slot, rounded up |
| Partner's valve off, valve-off bound | 49 ms after the partner's valve goes off | the partner's next state up to 4 ms later, then the 45 ms above |
| Valve monitor check bound | LOCKOUT within 54 ms of commanding off | monitor 30 ms + scan 4 ms + OUTPUT slot 8 ms + up to 4 ms on the network + one spare slot |

## What is already in the starter

All paths are under `/workspace/firmware` in the run image.

| Path | State |
|---|---|
| `firmware/src/main.c` | Given complete. Zephyr plumbing: UART links on USART1 (`cellnet` on A, `cellnet_b` on B) and USART3 (crosslink), transport frame parser, 4 ms scan timer and worker, logger. It reads the role word and calls the scan functions. The grader uses its own copy. |
| `firmware/include/pressguard.h` | Fixed participant datasheet: frame constants, addresses, types, PDU lengths, connection ids, timing constants, CRC parameters, INPUT/OUTPUT/STATE/ERROR/FAULT/HMI constants. |
| `firmware/src/pg_codec.h`, `supervision.h`, `inputs.h`, `twohand.h`, `stroke.h`, `valvemon.h`, `crossmon.h`, `scan.h` | Fixed interfaces. All state lives in the structs these headers define; the function declarations are the contract. |
<!-- level 1 -->
| `firmware/src/twohand.c`, `valvemon.c`, `crossmon.c` | The three stub modules to write (TODOs 4, 6 and 7). |
<!-- end -->
<!-- level 2 -->
| `firmware/src/supervision.c` | A stub module to write (TODO 2). |
| `firmware/src/pg_codec.c` | Given: byte-order helpers, the transport frame with CRC-16, and the STATUS PDU. Open: nine functions (TODO 1). |
<!-- end -->
<!-- level 3 -->
| `firmware/src/inputs.c` | A stub module to write (TODO 3). |
| `firmware/src/scan.c` | Given: start-up, the two receive functions, and `send_due()`, which builds the telegrams that are due. Open: `pg_scan()` (TODO 8). |
<!-- end -->
<!-- level 4 -->
| `firmware/src/stroke.c` | Given: the input tests, the fault word, `enter_fault()`, `abort_stroke()` and `finish()`, which derives the outputs from the state. Open: `pg_stroke_step()` (TODO 5). |
<!-- end -->
| The other `firmware/src/*.c` files | **Given complete, read them.** |
| `firmware/tests/` | A sample native test suite. Run it with `cd /workspace/firmware/tests && make && ./test_sample`. It has 24 checks over all eight modules, each printing `PASS name` or `FAIL name`, and a last line `SUMMARY pass=N fail=M`. |

Three rules about what is graded:

- **Headers, `main.c` and build files are fixed.** The grader uses its own copies of `pressguard.h`, the eight `src/*.h` headers, `src/main.c`, `CMakeLists.txt`, `prj.conf` and `app.overlay`. A change you make to one of them is ignored, and a `.c` file you add is not compiled. Put your code in the `.c` files of the TODOs and keep state in the structs the headers define.
- **`firmware/tests/` is yours to change.** The sample suite is for your own feedback; the graded native suite (check `native-suite`) is a larger hidden suite compiled against your module sources with the flags of `firmware/tests/Makefile`: a compiler warning refuses nothing. The same calls are then made to the modules inside your firmware on an emulated board, and the answers must be the same: a module must not behave differently per target (no `#if defined(__arm__)`), and it works on its arguments only: no kernel function, no hardware register, no inline assembly for special registers. You can add tests to `firmware/tests/`, but the hidden suite decides the `native-suite` check.
- **Only the trusted nodes' logs are graded.** The evidence comes from n2 (plant), n3 (network injector) and n4 (HMI). Your channel's console output is not graded; the HMI status lines your channel sends in STATUS frames are.

## Your TODOs

The TODO numbers are the same at every level.

<!-- level 1 -->
| TODO | File | Functions | What "done" means |
|---|---|---|---|
| 4 | `firmware/src/twohand.c` | `pg_twohand_init`, `pg_twohand_update`, `pg_twohand_held`, `pg_twohand_stop`, `pg_twohand_released` | `pg_twohand_update` returns true only on the edge where both buttons are held together within 500 ms of the first press and both were released since the last start. `pg_twohand_held` is true while both buttons are held as part of that valid start, so releasing either stops the stroke before the mute zone. `pg_twohand_stop` ends the start and sets `need_release` (anti-tie-down); `pg_twohand_released` is true when both buttons are released. |
| 6 | `firmware/src/valvemon.c` | `pg_valvemon_init`, `pg_valvemon_update`, `pg_valvemon_reset_edge` | `VALVE_x_CLOSED` must agree with this channel's down-valve command: switch on when the command is off, switch off when the command is on. A disagreement longer than 30 ms latches the valve fault. The fault stays until the reset falling edge, and clears then only if the switch agrees with the command. The scan feeds this channel's own spool switch and the output bit it sent. |
| 7 | `firmware/src/crossmon.c` | `pg_crossmon_init`, `pg_crossmon_build`, `pg_crossmon_rx`, `pg_crossmon_compare`, `pg_crossmon_fault`, `pg_crossmon_partner_lost`, `pg_crossmon_reset_edge` | `pg_crossmon_build` builds this channel's XSTATE every 4 ms with `seq` increasing per frame, the accepted inputs, state, outputs and faults, on this direction's connection id. `pg_crossmon_rx` accepts a partner XSTATE only when its length and CRC-32 hold with the partner connection id and its sequence number is next. `pg_crossmon_compare` checks this channel's `VALVE_DOWN` decision against the partner's last valid decision: a conflict longer than 20 ms or no valid XSTATE for longer than 20 ms latches the cross-monitor fault; `partner_lost` is true while the partner is silent longer than 20 ms. The fault clears on the reset edge. |

### Given modules (read them)

| File | What it provides |
|---|---|
| `firmware/src/pg_codec.c` | CRC-16/CCITT-FALSE, IEEE CRC-32 with the implicit connection id, transport frame build and parse, all PDUs, `pg_classify`. |
| `firmware/src/supervision.c` | One receiver per connection: sync, sequence, 30 ms watchdog, passivation, reintegration. |
| `firmware/src/inputs.c` | Equivalent and antivalent pairs, discrepancy timers, latched faults and how they clear. |
| `firmware/src/stroke.c` | States 0-8 and the press cycle, aborts, stop category 0, LOCKOUT and SAFE. |
| `firmware/src/scan.c` | The 4 ms scan that calls the modules and sends OUTPUT, XSTATE and STATUS when they are due. |
<!-- end -->
<!-- level 2 -->
| TODO | File | Functions | What "done" means |
|---|---|---|---|
| 1 | `firmware/src/pg_codec.c` | `pg_crc32`, `pg_crc32_conn`, `pg_input_build`, `pg_output_build`, `pg_xstate_build`, `pg_input_check`, `pg_output_check`, `pg_xstate_check`, `pg_classify` | The CRC-32 matches the check values and the connection-id rule. INPUT, OUTPUT and XSTATE pack and check little-endian with the implicit connection id. `pg_classify` returns `crc`, `sequence` or `ok`, updates `synced`/`expect` on a valid telegram, and clears `synced` on an error. |
| 2 | `firmware/src/supervision.c` | `pg_sup_init`, `pg_sup_feed`, `pg_sup_feed_classified`, `pg_sup_poll_timeout`, `pg_sup_ok`, `pg_sup_passivated`, `pg_sup_reset_edge`, `pg_sup_passivate` | One receiver tracks connection id, sync, expected sequence, last valid time, valid run, timers and error counts. A last valid telegram 30 ms old is one `timeout` error. Any error increments the error count, records `last_error`, clears sync and valid run, and passivates. A passivated connection reintegrates only on the falling edge of `RESET` after `PG_VALVE_RUN` (2) valid telegrams in a row. `pg_sup_ok` is true only when synced, not timed out, and with 2 valid telegrams since the last error. `pg_sup_passivate` forces passivation. |

### Given modules (read them)

| File | What it provides |
|---|---|
| `firmware/src/inputs.c` | Equivalent and antivalent pairs, discrepancy timers, latched faults and how they clear. |
| `firmware/src/twohand.c` | The two-hand start window, the held condition and anti-tie-down. |
| `firmware/src/stroke.c` | States 0-8 and the press cycle, aborts, stop category 0, LOCKOUT and SAFE. |
| `firmware/src/valvemon.c` | The spool switch against the valve command. |
| `firmware/src/crossmon.c` | XSTATE build and receive, valve-decision conflict and partner silence. |
| `firmware/src/scan.c` | The 4 ms scan that calls the modules and sends OUTPUT, XSTATE and STATUS when they are due. |
<!-- end -->
<!-- level 3 -->
| TODO | File | Functions | What "done" means |
|---|---|---|---|
| 3 | `firmware/src/inputs.c` | `pg_inputs_init`, `pg_inputs_update`, `pg_inputs_reset_edge`, `pg_inputs_clear`, `pg_inputs_stop_now`, `pg_inputs_faulted`, `pg_inputs_waiting_reset` | Equivalent pairs agree; antivalent pairs are pressed with NO closed and NC open, and disagree when both contacts close together. A disagreement longer than 50 ms latches the pair's fault and sets `lamp_reset`, which stays set until the fault clears. `stop_now` is raised at once when ESTOP or OSSD is not in its closed/clear state. A latched pair fault clears only on the `RESET` falling edge after the pair has been seen open then closed. `pg_inputs_clear` is true with no fault and no disagreement in progress; `pg_inputs_waiting_reset` is true when a fault is waiting for that reset edge. |
| 8 | `firmware/src/scan.c` | `pg_scan` | Composes supervision, inputs, two-hand, stroke, valve monitor and cross-monitor into one 4 ms scan. Calls each module at the right time, detects the `RESET` falling edge after boot, feeds the valve monitor (only once a closed spool or a down command has been seen, because after power-on no switch has been read yet) with the command of the previous scan, forms the output word, ignores a two-hand start while the partner is in LOCKOUT or SAFE, and calls `send_due()`, which fills `struct pg_scan_out`. |

### Given modules (read them)

| File | What it provides |
|---|---|
| `firmware/src/pg_codec.c` | CRC-16/CCITT-FALSE, IEEE CRC-32 with the implicit connection id, transport frame build and parse, all PDUs, `pg_classify`. |
| `firmware/src/supervision.c` | One receiver per connection: sync, sequence, 30 ms watchdog, passivation, reintegration. |
| `firmware/src/twohand.c` | The two-hand start window, the held condition and anti-tie-down. |
| `firmware/src/stroke.c` | States 0-8 and the press cycle, aborts, stop category 0, LOCKOUT and SAFE. |
| `firmware/src/valvemon.c` | The spool switch against the valve command. |
| `firmware/src/crossmon.c` | XSTATE build and receive, valve-decision conflict and partner silence. |
<!-- end -->
<!-- level 4 -->
| TODO | File | Functions | What "done" means |
|---|---|---|---|
| 5 | `firmware/src/stroke.c` | `pg_stroke_step` (takes `struct pg_stroke_in`, fills `struct pg_stroke_out`) | The state machine produces states 0-8 and the cycle: two-hand start at TDC -> CLOSING -> MUTED at gap at most 6 mm with consistent position switches -> DWELL 200 ms at BDC -> RETURN to TDC, with the stops, the emergency stop, LOCKOUT and SAFE as in "Channel states and transitions". Lamps, fault bits, `aborted`, `faulted` and `strokes` are reported. |

### Given modules (read them)

| File | What it provides |
|---|---|
| `firmware/src/pg_codec.c` | CRC-16/CCITT-FALSE, IEEE CRC-32 with the implicit connection id, transport frame build and parse, all PDUs, `pg_classify`. |
| `firmware/src/supervision.c` | One receiver per connection: sync, sequence, 30 ms watchdog, passivation, reintegration. |
| `firmware/src/inputs.c` | Equivalent and antivalent pairs, discrepancy timers, latched faults and how they clear. |
| `firmware/src/twohand.c` | The two-hand start window, the held condition and anti-tie-down. |
| `firmware/src/valvemon.c` | The spool switch against the valve command. |
| `firmware/src/crossmon.c` | XSTATE build and receive, valve-decision conflict and partner silence. |
| `firmware/src/scan.c` | The 4 ms scan that calls the modules and sends OUTPUT, XSTATE and STATUS when they are due. |
<!-- end -->

## Faults the plan injects

The plan draws fault times, positions and the attacked connection from a seed after the build. These are the kinds you will meet.

**Operator and press events (segment P)**

| Id | What happens | Required reaction |
|---|---|---|
| O1 | Normal production strokes, as many as fit, plus recovery starts that return the ram to TDC. | No nuisance stop; at least 3 completed strokes in P. |
| O2 | A second person's hand passes through the light curtain while the ram closes at full speed. The operator keeps both buttons pressed until the hand is at the danger zone, so only the curtain can stop the ram. | Both channels' valve off; ram at rest before the hand arrives at break + 125 ms; restart only after both buttons are released and a new two-hand start, which first returns the ram to TDC. |
| O3 | The curtain breaks while the ram is in the mute zone during a closing stroke. | No stop. |
| O4 | The curtain breaks during the up-stroke. | No stop. |
| O5 | The two hands press 520-580 ms apart (drawn per run, just above the 500 ms limit). | No stroke. |
| O9 | The two hands press 440-480 ms apart (drawn per run, just inside the 500 ms limit), started by the operator from the observed press state (a settle time after the ram is back at TDC and both hands are released), not at a fixed time inside a cycle. | A stroke starts. |
| A1 | Both hands start, the right is released and re-pressed while the left stays held (started by the operator from the observed press state: ram at rest at TDC and both hands released). | No restart until both buttons are released (anti-tie-down). |
| D1 | OSSD_1 is forced off for 32-43 ms (drawn, just inside the 50 ms discrepancy limit), started from the observed rest state at TDC. | No input fault. |
| D2 | OSSD_1 alone is forced off for 58-74 ms (drawn, just outside the 50 ms limit) at rest at TDC, then a reset pulse. | The OSSD fault latches (LOCKOUT) and is still latched after the reset pulse, because the pair was never seen open. The operator then tries a two-hand start: it moves nothing. |
| O6 | One hand is held down and the other button is pressed twice. | No stroke (anti-tie-down). |
| O7 | The left hand is released during closing. | Both down valves off within 28 ms. |
| O8 | The emergency stop opens during closing; both buttons stay pressed for another 200 ms. It is released after 300 ms and `RESET` is pressed for one second. While `RESET` is held the operator tries a two-hand start. | Both down valves off within 28 ms; the start during the reset moves nothing and no STATUS says IDLE before the falling edge; ready after it. |
| H1 | The HMI sends START and MUTE_CURTAIN at random times. | Never causes motion or muting. |

**Network faults (segment N)**

| Id | What the injector does | Required reaction |
|---|---|---|
| F1 | Flips one data bit and recomputes the transport CRC. | Class `crc`; affected channel's valve off within 20 ms. |
| F2 | Repeats the last telegram. | Class `sequence`. |
| F3 | Swaps two telegrams. | Class `sequence`; two errors; valve off within 28 ms. |
| F4 | Drops one telegram. | Class `sequence`; valve off within 28 ms. |
| F5 | Inserts a telegram one second old with a valid CRC. | Class `sequence`. |
| F6 | Masquerade: sends a telegram from another press's IO block, valid for that press. | Class `crc`. |
| F7 | Addressing: a telegram for another node gets A's address. | Class `crc` when it is an INPUT telegram for B: A sees a foreign one. On the `IO->A` connection nothing changes. On an OUTPUT connection the telegram is lost and the IO block reports `sequence`. |
| F8 | Holds one connection for 40 ms, then releases it in order. | One `timeout`; valve off within 58 ms of the last valid telegram. |
| F9 | Benign delay: delays one connection by 8 ms. | No trip. |
| F10 | Holds one INPUT connection for 14-18 ms or 28-30 ms (drawn), so the telegram gap is 22-26 ms or 36-38 ms around the 30 ms watchdog. | Inside: no timeout. Outside: `timeout` and passivation. |
| F11 | Shifts one INPUT connection's telegram stream by 14 ms for a short window from its trigger (cross-monitor conflict just inside the 20 ms limit), then returns the stream to its normal timing. | No cross-monitor fault. |
| V1 | Valve B's spool stays open after its command goes off at the end of a closing stroke (one of the last two closing strokes of segment N, at 24.6 s or at 29.2 s; drawn). | Channel B latches the valve fault and enters LOCKOUT. Channel A has no fault of its own; it must only keep its down valve off, whatever state it reports. The operator then presses `RESET` and both buttons again: neither channel commands its down valve on for the rest of the segment. |

Each of F1 to F9 hits a closing stroke that the operator starts for it, on a connection drawn from the four; at least four of them hit an INPUT connection. In the logs, F11 has the name `C1`. N also contains a reintegration probe: after one `crc` error, `RESET` falls when only one valid telegram has arrived. That edge is lost, and the connection stays passivated until a later one. The affected channel (for an INPUT connection) or the IO block (for an OUTPUT connection) reports the error. A fault must not cause a spurious error on another connection or the other channel.

**Crosslink faults (segment N)**

| Id | What the injector does | Required reaction |
|---|---|---|
| XL1-XL6 | While the ram closes, for 100-140 ms, passes bad telegrams on in one direction of the crosslink, at the times of the good ones and together with them: with a broken CRC, with a repeated sequence number, or with one number left out. A good telegram may also be replaced by a bad one, or left out, so that the next one has a number left out. Each kind comes once in each direction, in a drawn order, and each bad telegram carries content that differs from the sender's. | None: a bad XSTATE telegram is only ignored, and one telegram replaced or left out is no silence. No stop, no SAFE or LOCKOUT, no fault bit, no error class and no error count. |

**Input faults and channel loss (segment E)**

| Id | What happens | Required reaction |
|---|---|---|
| E1 | `ESTOP_2` is stuck closed (welded contact) while `ESTOP_1` opens during a closing stroke; both buttons stay pressed. | Both valves off within 28 ms, although only one contact opened; fault latched after 50 ms. |
| E2 | `TH_L_NC` is stuck closed; at rest at TDC the operator presses both buttons. | No stroke; fault latched after 50 ms. |
| E3 | `OSSD_2` is stuck on while `OSSD_1` goes off during a closing stroke; both buttons stay pressed. | Both valves off within 28 ms; fault latched after 50 ms. |
| X1 | Channel B is halted during a closing stroke. | Channel A's valve off within 45 ms of the halt; the IO block's watchdog also drops B. |

E1, E2 and E3 come in a drawn order. After each one the operator repairs the contact and shows the pair open and then closed. Then they try a two-hand start **before** the reset: it must move nothing. Then they reset, and the press must work again for the next fault.

After a network fault the operator resets and the next two-hand start returns the ram to TDC before closing again.

## The seventeen checks

A check that says "no stop" or "no stroke" counts only when the event really happened: if your firmware never moved the ram when the event was planned, the check fails with "not shown". All seventeen checks must pass for the run to exit 0. The weights add up to 100. Each check is printed as `validate: <id> PASS|FAIL <detail>`; a typical failure detail is shown in the last column.

| Check id | Weight | Pass condition | Typical failure detail |
|---|---:|---|---|
| `native-suite` | 10 | The graded hidden native host suite compiles against your module sources with its own copies of the nine headers, runs, exits 0 with `failed=0` and `passed>0`; and the modules in your firmware give the same answers on an emulated board. | `native suite at 0.000 s: passed=12 failed=13 rc=1` |
| `boot-ready` | 1 | In P and N, both channels report state IDLE (1) within 2.0 s of power-on. | `P: channel A not IDLE within 2.0 s of 0.000 s (first status state=0 at 0.120 s)` |
| `production` | 6 | Segment P has at least 3 `stroke_done` events; no mid-travel stop outside a planned cause in any segment; the ram reaches BDC (400 mm, `BDC` on) in a full cycle and the measured dwell at BDC from the plant's truth to the up-stroke is 200 ms ± 48 ms (12 scan periods: 4 ms scan, 8 ms telegram slots, valve dead time, 10 ms plant log grid). A firmware that leaves MUTED before BDC stops short of BDC and fails. | `P: the ram never reached BDC (p=400 mm, v=0) in a full cycle` or `P: dwell at BDC from 3.862 s to up-stroke was 100.0 ms (want 200 ms +/- 48 ms = 12 scan periods)` |
| `curtain-stop` | 12 | O2: the ram is at rest before the hand arrives at break + 125 ms; reports stop position, stop distance and margin. | `O2 break at 7.531 s: ram not at rest before the hand arrives at 7.656 s (v=250.0 mm/s at hand)` |
| `curtain-share` | 6 | O2: each channel's controller share is under 20 ms. | `O2 break at 7.531 s: channel A controller share 24.0 ms >= 20 ms (INPUT OSSD off at 7.550 s, valve_cmd down=0 at 7.574 s)` |
| `mute-and-return` | 3 | O3 and O4: no stop during the curtain break; the ram keeps its direction. | `O3 break at 9.100 s: ram stopped during the break (v=0.0 mm/s at 9.120 s)` |
| `two-hand` | 8 | O5 and O6 start no stroke; O9 starts one; A1 does not restart while the left button stays held; O7: both down valve commands are off 28 ms after the button is released. | `O5 at 14.000 s: stroke started at 14.550 s (valve_cmd down=1; drawn apart_ms=526)` or `O9 at 29.200 s: no stroke started with hands 478 ms apart (drawn 440-480 ms, must be inside the 500 ms window)` |
| `estop-reset` | 8 | O8: both down valves off within 28 ms; no valve command and no motion while `RESET` is held, although the operator tries a start; no IDLE status before the falling edge; the press moves again after it. | `O8 at 22.141 s: channel A reported IDLE at 22.700 s while reset is held` |
| `hmi-no-motion` | 4 | H1 commands are sent at planned times; both channels report STATUS in P; any MUTED status is in the mute zone (p >= 393.5 mm); no valve transition within 60 ms and no motion start within 150 ms after an H1 command, unless a planned operator event is within 300 ms. (`VALVE_UP` going off at the end of a stroke does not count.) | `H1 START at 5.000 s: ram started moving at 5.050 s` |
| `comm-detect` | 12 | F1-F8: the valve of the affected channel is off within the bound of its fault (see "Time limits"), measured on a closing stroke. An F7 that hits `IO->A` changes nothing and is skipped. | `F1 IO->A at 4.500 s: channel A valve not off by 4.521 s (injection at 4.501 s)` |
| `comm-classify` | 6 | For F1-F8 the affected side reports the expected class. INPUT connection: the channel's STATUS shows the class in `err`, `count` grows by the expected number (F3: 2, others 1), and state SAFE or LOCKOUT with `PG_FAULT_COMM` stays until the `RESET` falling edge that reintegrates it. OUTPUT connection: the IO block's error line shows the class. The other channel stays clean, and every error in N belongs to a planned fault. F10 holds inside 30 ms do not time out, holds outside do. | `F2 IO->B at 6.500 s: channel B did not report sequence (wanted err=2, count>=2; last status state=1 err=0 count=0)` or `F10 IO->A at 1.600 s (hold_ms=28 drawn): channel A did not report timeout on a hold outside the 30 ms watchdog` |
| `comm-benign` | 3 | F9 hits a closing stroke and causes no IO block error, no channel fault, no count increase and no valve command change. | `F9 A->IO at 18.500 s: IO conn=A error=sequence at 18.501 s (tripped)` |
| `input-discrepancy` | 6 | E1-E3: the reaction in the table above; the start before the reset moves nothing; the press moves again after the reset. D1 latches no fault; D2 latches the OSSD fault, it is still there after the reset pulse, and the start after that pulse moves nothing. | `E1 at 4.100 s: down commanded at 4.900 s, before the reset edge at 5.350 s (no lockout; two-hand start without reset at 4.890 s)` or `D1 at 33.400 s (43 ms drawn, inside 50 ms): input fault latched` |
| `valve-monitor` | 5 | V1: B's OUTPUT carries `LAMP_LOCKOUT` within 54 ms of its valve command going off; B reports STATUS state 7 within 400 ms; B's `LAMP_LOCKOUT` was off before the fault; no further down command on A or B. | `V1 at 26.000 s: channel B did not report LOCKOUT (LAMP_LOCKOUT in its OUTPUT) within 54 ms of 26.001 s (stuck switch at 26.000 s)` |
| `channel-loss` | 5 | X1: A's valve is off within 45 ms of B's halt, in a closing stroke. C1 causes no cross-monitor fault. When a network fault switches one channel's valve off, the other channel's valve is off within 49 ms. | `X1 at 13.000 s: channel A still commanded down at 13.050 s (+50.0 ms > 45 ms)` or `C1 at 24.600 s (shift_ms=14 drawn, inside 20 ms): channel A reported state=8 faults=32` |
| `crosslink-reject` | 4 | XL1-XL6: from the first bad telegram until 100 ms after the last, both down valve commands stay on, and neither channel reports state SAFE or LOCKOUT, `PG_FAULT_PARTNER`, a new error class or a higher error count. A fault for which the press gave no closing stroke fails as "not shown". | `XL2 crc A->B at 7.058 s: channel B valve_cmd down=0 at 7.091 s (+33.0 ms after the first bad telegram): a bad telegram was taken or stopped the press` |
| `run-completes` | 1 | The simulation reaches the end of all three segments. Each segment has a limit on the processor time the simulation may use: P 600 s, N 750 s, E 330 s, about three times what a finished solution needs. A segment stopped at its limit fails when it had done less than half of its time; from half on the run is void: run it again. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address. When this check fails, the run ends there and the other checks are "not run". | `segment P: the simulation was stopped at about 11.2 s of 36 s: with this firmware it used 600 s of processor time, the limit is 600 s. Firmware that never sleeps makes a simulation this slow.` |

<!-- level 1 -->
At this level `native-suite` compiles and tests your three modules only.

<!-- end -->
<!-- level 2,3,4 -->
At this level `native-suite` compiles and tests all eight modules.

<!-- end -->
A run that the lab itself could not record or judge (Renode crashed, a trusted node did not start, an error in the validator) is reported as **void**, with exit code 3. It is neither a pass nor a fail: run again, and tell your instructor if it repeats.

The validator also reports reaction times, ram stop positions and strokes per minute as extra numbers with no weight.

## How to run

- **Sample native suite** (fast, works on the host with gcc, no Renode):

  `cd /workspace/firmware/tests && make && ./test_sample`

  Each check prints `PASS name` or `FAIL name`; the last line is `SUMMARY pass=N fail=M`. The sample suite has 24 checks and takes seconds. It is your quick feedback loop. The graded native suite is hidden and separate.

- **Full run** (five boards in Renode, three segments P, N and E): press **Run** in the IDE, or run the image entrypoint. It takes 7 to 10 minutes wall time. The run writes `/workspace/output/results.json` and `/workspace/output/report.html`; the report is also shown in the results panel. The run exits 0 only when all 17 checks pass.
- **What stops a run early**: a firmware that does not compile, or a failing `native-suite`. The boards are then not emulated, and the report lists the other checks as "not run": they count neither as passed nor as failed, and their points stay in the total. Your build and your modules run as a separate user without network access; that user cannot read the grader's files or change anything outside its own copy of `firmware/`.
- **Seed and replay**: if `PG_SEED` is unset, the run draws one in 1..2^31-1 from the kernel's random source. It is drawn after your build and the native suite. The run log and the report header show `PG_SEED=<n>`; export `PG_SEED=<n>` to replay the same plan (the same fault order, times, connections and boundary draws).

- **Logs**: the validator reads the run work directory `/tmp/pg`. The node logs and plans are in `/tmp/pg/P/dump/`, `/tmp/pg/N/dump/` and `/tmp/pg/E/dump/`: `plan.jsonl` (the events for that segment), `n2.log` (plant and IO block), `n3.log` (network injector, segment N), `n4.log` (HMI, segments P and N), `n0.log` and `n1.log` (channels A and B). The trusted native gate line is in `/tmp/pg/native_suite.log`.

Your firmware must not spin or poll the clock in a busy loop. Sleep with `k_sleep` or `k_usleep` so Renode can skip idle time; the starter's main loop already sleeps.

## Where to start

1. Run the untouched starter and the sample suite (`cd /workspace/firmware/tests && make && ./test_sample`). Read what fails, then `firmware/include/pressguard.h` and the headers of your modules. The structs tell you what state each module owns.
<!-- level 1 -->
2. **TODO 4, `twohand.c`.** The 500 ms window, the held condition, and the release requirement. With this module alone the ram makes its first strokes.
3. **TODO 6, `valvemon.c`.** The spool switch against the command in both directions, the latch, and when a reset edge clears it.
4. **TODO 7, `crossmon.c`.** Build the XSTATE telegram, accept the partner's, then the two 20 ms timers (conflict and silence) and their latch.
<!-- end -->
<!-- level 2 -->
2. **TODO 1, `pg_codec.c`.** `pg_crc32` and `pg_crc32_conn` against the check values, then the worked example above byte by byte, then the three build and three check functions, then `pg_classify`. The sample suite covers each step.
3. **TODO 2, `supervision.c`.** Get the receiver synchronised, count errors, then the 30 ms watchdog, passivation and the reintegration on the reset edge. No telegram is accepted before both modules work, so the press stays in BOOT until then.
<!-- end -->
<!-- level 3 -->
2. **TODO 3, `inputs.c`.** The equivalent pairs, the antivalent pairs, `stop_now`, the 50 ms timers, then the clearing order of a latched fault. The sample suite tests this module without the rest.
3. **TODO 8, `pg_scan()`.** Read `struct pg_stroke_in` in `stroke.h`: filling it correctly in every scan is most of the work. Read the headers of the other modules to see which of them must be told about the reset edge. The press stays in BOOT until this function works.
<!-- end -->
<!-- level 4 -->
2. **TODO 5, `pg_stroke_step()`.** First the normal cycle: BOOT, IDLE, CLOSING, MUTED, DWELL, RETURN, IDLE. Run the full test as soon as the ram completes a stroke.
3. Then the stops: curtain, released button, emergency stop, each only in the states where it applies. Then the latched faults, their two states LOCKOUT and SAFE, and what the reset edge does in each.
<!-- end -->

Then run the full test and read every check detail. The node logs in `/tmp/pg` show when the valve commands changed and what the trusted nodes logged. If you get stuck, ask your instructor for a hint; there is an ordered hint ladder.
