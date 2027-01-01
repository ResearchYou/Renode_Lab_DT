# GridSync, level 1: microsecond time for a power grid

A fault on the 400 kV line between Portile de Fier and Resita once split a power grid because the operators
saw too late how far the voltages at the two ends had drifted apart. (This is fiction.) The operator now
installs phasor measurement units (PMUs) in three substations. A PMU compares the phase of the voltage with
a clock. At 50 Hz, one microsecond of clock error is 0.018 degrees, so the three clocks must agree to a
microsecond, and their crystals are wrong by up to 50 ppm: 50 us in every second.

The GPS receiver is in one control room. Time reaches the substations over the network, with a small
profile of the Precision Time Protocol (PTP, IEEE 1588). **You write the time firmware of the PMU.** The same
firmware runs in all three substations, each with a crystal and a cable of its own.

## 1. The job

Your clock is the *hardware clock* of the node, a counter of nanoseconds since 1970. You can jump it, and you can
make it run faster or slower. The *clock error* is this clock minus true time.

| Term | Meaning |
|---|---|
| master | the station in the control room that knows the time |
| exchange | the four messages of section 2 |
| offset | your clock minus the master's clock, as you compute it from one exchange |
| rate | how much faster than its crystal the hardware clock runs, in ppb. 1 ppb is 1 ns per second, 1 ppm is 1000 ppb |
| quality | what you report with every phasor: `UNSYNC` (not set, or not known to be right), `LOCKED` (true clock error, your hardware clock minus the master's time, below 1 us; following a master), `HOLDOVER` (level 2) |

## 2. One exchange

Eight times a second the master starts an exchange:

```
master                                   node
  t1  -- Sync ------------------------->  t2      t2: arrival stamp of the Sync
      -- Follow_Up (carries t1) ------->
      <------------------- Delay_Req --   t3      t3: departure stamp of your request
  t4  -- Delay_Resp (carries t4) ------>          t4: when your request reached the master
```

t1 and t4 are read on the master's clock, t2 and t3 on yours. Messages pass switches that hold them for 5 to
300 us, a different time for each message. A switch writes the time it held a message into the field
`correctionField`, so subtract it. Write `ms` for the time from the master to the node and `sm` for the time from the node to the master; both are in nanoseconds (the short names are not milliseconds):

    ms = t2 - t1 - correction(Sync) - correction(Follow_Up)      master to node
    sm = t4 - t3 - correction(Delay_Resp)                        node to master

The correction in the Delay_Resp is the one of your Delay_Req on its way to the master. What is left in `ms` and
`sm` is the time on the cable, 6 to 20 us, and the offset. The cable of a node takes equally long in both
directions. Find the offset from `ms` and `sm`.

Each stamp is wrong by up to 60 ns. From 5 s on, one exchange in 20 loses its Follow_Up or its
Delay_Resp, never two exchanges in a row.

## 3. Messages

All numbers are big-endian: the most significant byte comes first. This section is binding, not the standard.

Header, 34 bytes, in every message:

| Bytes | Field | |
|---|---|---|
| 0 | type | in the low 4 bits; ignore the high 4 bits |
| 1 | version | low 4 bits: 2 |
| 2-3 | length | of the whole message in bytes |
| 4 | domain | 0 is ours |
| 5-7 | | ignore; send 0 |
| 8-15 | correctionField | signed, in units of 1/65536 ns: 65536 is 1 ns and 6,553,600,000 is 100 us; divide by 65536 and truncate toward zero |
| 16-19 | | ignore; send 0 |
| 20-29 | source | portIdentity of the sender: 8 bytes clock identity, 2 bytes port number |
| 30-31 | sequence id | wraps from 65535 to 0 |
| 32-33 | | ignore; send 0 |

A *time* is 10 bytes: 6 bytes of seconds since 1970, then 4 bytes of nanoseconds.

| Type | Message | Length | From byte 34 |
|---|---|---|---|
| 0x0 | Sync | 44 | a time in the body that a two-step exchange does not use: t1 comes in the Follow_Up |
| 0x1 | Delay_Req | 54 | 10 bytes 0, then the portIdentity of the master you ask |
| 0x8 | Follow_Up | 44 | t1 |
| 0x9 | Delay_Resp | 54 | t4, then at byte 44 the *requester*: the source of the Delay_Req it answers |
| 0xB | Announce | 64 | a time, 3 bytes to ignore, then the fields below |

Announce, for level 2 (`ptp_parse` already reads it): priority1 at byte 47, clock class 48, accuracy 49,
variance 50-51, priority2 52, grandmaster identity 53-60.

`ptp_parse` returns 0 and fills the struct, or returns a negative number for bytes that are none of
these messages: too short for the header or for the type, another version, a type that is not in the table, or a length field
that differs from the number of bytes received. `ptp_parse` fills `time_ns` from the 10 bytes at byte 34 for every message kind it accepts (for Delay_Req those bytes are 0); the exchange does not use the Sync body's `time_ns` for a two-step Sync, because t1 comes with the Follow_Up.

## 4. Which messages count

A message counts only when it belongs to the running exchange. Ignore every other one, whatever it says:

- its domain is 0 and its source is, in all 10 bytes, your master (bytes 20-29, the sender's 8-byte clock identity and 2-byte port number, equal to the 10 bytes of your master's portIdentity);
- a Follow_Up has the sequence id of the last Sync, and that Sync is not used up yet (a Sync is used up once its Follow_Up with that sequence id has been accepted, and a new Sync replaces it; a Follow_Up for a Sync already used up, or with no Sync open, is ignored);
- a Delay_Resp has the sequence id of your last Delay_Req, that request is not answered yet (a request is answered once a Delay_Resp with its sequence id and your 10-byte requester has been accepted, and a second Delay_Resp for it is ignored), and its requester is, in
  all 10 bytes, you (bytes 44-53, the 8-byte clock identity and 2-byte port number of the node whose request it answers, equal to your own 10-byte portIdentity).

Between 28 s and 39 s of the run there are five stretches of 2 s with such messages: old Follow_Ups, old
answers, answers to another port of your own clock, a master in domain 1, and a master with another
identity. They come in every exchange of the stretch, before the right message.

A master answers a Delay_Req only when the request carries that master's portIdentity. Your master's is in a
register (`gc_master_identity`); `pmu.c` hands it to you.

## 5. Your functions

`pmu.c` calls them; read it first, it is short. The declarations with comments are in `include/gridsync.h`.
What a function has to remember goes into the structs of `src/state.h`.

| File | Functions |
|---|---|
| `src/ptp_msg.c` | `ptp_parse`, `ptp_build_delay_req` |
| `src/exchange.c` | `exchange_start`, `exchange_rx`, `exchange_sent`, `exchange_sample`, `exchange_offset` |
| `src/servo.c` | `servo_update` |
| `src/quality.c` | `quality_update` |

**The servo.** The first offset can be a whole second: remove it with one step. After that, change
only the rate. The clock is an integrator: with an offset of zero and a rate that is wrong by 30 ppm, the offset
grows by 30 us every second. You do not know the crystal's error, and it moves: between 18 s and 28 s a fan warms the
cabinet and the crystal changes by 2 ppm. An offset arrives eight times a second. Choose the controller and
its gains; many work.

**The quality.** A protection relay acts on this flag. Say `LOCKED` only when you have a reason to
believe that the true clock error (your hardware clock minus the master's time, not your own offset estimate) is below 1 us, and take it back when you have not. Never claiming it is not honest
either.

You may add files to `src/`. `include/`, `src/pmu.c`, `src/main.c` and `src/gridclock.c` are given: the grader puts its own
copies in place, so changes there have no effect.

## 6. How you are graded

Your code is built and its functions are called on the host with values drawn for each run. If a build or a host
test fails, the run ends there. Then the three nodes run for 40 s of simulated time, with crystals, cables
and delays drawn for each run. The simulator writes down the true error of each clock every
10 ms. What your firmware prints is shown in the report and not graded.

| Check | Passes when, on all three nodes |
|---|---|
| `build` | the firmware compiles |
| `native-tests` | your functions return the right values on the host |
| `trusted-inputs` | your build left the grader's files alone |
| `run-completes` | the simulation reached its end; a node that is busy more than 60 % of the time is stopped and fails, and so does a jump to an address where the chip has neither RAM nor flash |
| `acquire` | the first `LOCKED` comes within 15 s |
| `accuracy` | the clock error is below 1 us from 15 s to 18 s |
| `thermal` | the same from 18 s to 28 s, while the crystal warms up |
| `foreign-messages` | the same in the stretches with messages that do not count (section 4); the report names the kind |
| `honest-quality` | whenever the quality is `LOCKED` the true clock error (your hardware clock minus the master's time, not your offset estimate) is below 1 us, and from 15 s on it is `LOCKED` for at least 95 % of the time |
| `no-step` | after the first `LOCKED` the clock never jumps, and its *rate error* (crystal error plus your rate) stays below 50 ppm |
| `request-rate` | 2 to 12 Delay_Req in every whole second after the first `LOCKED` |

A node that never says `LOCKED` fails every check from `acquire` on: a clock that claims nothing proves nothing.

A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at
every tenth of the run). Firmware that sleeps between events stays far below that: the reference is busy about 0.4 %
of the time. A run may use 130 s of processor time of the emulator (the reference has needed up to 41 s). A run
stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that
reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was
found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of
resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A run also ends at once,
and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

When your program resets the chip, it starts again from the beginning. The hardware clock and its rate, the quality you
last wrote and the network go on meanwhile, as they do on the real node.

If the report says **void**, the platform failed, not you. Run again.

## 7. Where to start

1. `ptp_parse`, then `ptp_build_delay_req`. `tests/run.sh` runs a few sample tests on your computer in a
   second; add your own to `tests/test_samples.c`. The grader has more of them.
2. `exchange.c` with one exchange and no wrong messages. The log on USART2 shows one line per second with the
   counters and the last offset. When `samples` counts up by 8 a second, the exchange works.
3. The step, then the servo. Watch the offset in the log.
4. The quality.
5. Section 4 again, line by line.

- `renode/README.md` describes the emulated hardware. Do not measure latencies or read other timers: the simulator
  shows neither as a real chip would.
- Zephyr has a PTP stack of its own (`subsys/net/lib/ptp`). It needs a network driver and does not run
  here, but you may read it.
- Hints, from gentle to specific, are available from your instructor.

## 8. Glossary

- **PTP**: the Precision Time Protocol (IEEE 1588), the message exchange of section 2 and the
  message formats of section 3.
- **correctionField**: the signed 8-byte header field (bytes 8-15) in which a switch writes the
  time it held a message, in units of **1/65536 ns**. Worked number: a value of 65536 is 1 ns,
  and 6,553,600,000 is 100 us (100,000 ns). Divide by 65536 and truncate toward zero to get
  whole nanoseconds; a correction of 100 us read as whole nanoseconds would be 6.5 s.
- **ppb and ppm**: parts per billion and parts per million of frequency. 1 ppb is 1 ns per
  second; 1 ppm is 1000 ppb, which is 1 us per second. A 50 ppm crystal is wrong by 50 us in
  every second, and 50 ppm is 50,000 ppb.
- **portIdentity**: the 10-byte address of a port: an 8-byte **clock identity** followed by a
  2-byte port number. `source` is the sender's portIdentity, `requester` is the portIdentity of
  the node whose Delay_Req a Delay_Resp answers, and the master is followed by its 10 bytes.
  The **clock identity** is the 8-byte unique name of the clock itself (all ports of one clock
  share it).
- **grandmaster**: the clock whose time a master announces. The Announce carries its 8-byte
  grandmaster identity, which is compared byte by byte, first byte first; the smaller value is
  better.
- **quality**: the value sent with every phasor. **UNSYNC** (0) is reported when the clock is not
  set, has not yet reached LOCKED, or lost its master before it ever locked. **LOCKED** (1) is
  reported when the true clock error (your clock minus true time, not your offset estimate) is believed below 1 us and a master is being followed; take it back
  when that stops being true. **HOLDOVER** (2, level 2) is reported when the clock was LOCKED and
  its master has gone silent: it runs at the rate it learned. It must be reported no later than
  2.5 s after the last Announce; losing one Announce (the next comes 1.0 s later) is not a loss
  of the master.
- **BMCA**: the best master clock algorithm, the ordered comparison of Announce fields that
  chooses which master to follow. At level 2 the order is priority1, clock class, accuracy,
  variance, priority2, then grandmaster identity (section 3); the first field that differs
  decides and the smaller value is better. Level 1 has one fixed master, so BMCA is not needed
  there.
- **cable asymmetry**: half the difference of the two cable directions, given by the cable
  record: asymmetry = (time master to node - time node to master) / 2. The time from the master
  is delay + asymmetry + offset, so `ms` (master to node, in nanoseconds) = delay + asymmetry + offset and
  `sm` (node to master, in nanoseconds) = delay - asymmetry - offset. The sign of the correction is **minus**:
  offset = (`ms` - `sm`) / 2 - asymmetry. Leaving it out leaves an error of +asymmetry in the
  offset; adding it instead of subtracting leaves twice the error with the opposite sign. At
  level 1 the cable is symmetric, so asymmetry is 0.
- **offset**: your clock minus the master's clock at the time of a sample, in ns. It is positive
  when your clock is **ahead** of the master and negative when it is **behind**.
- **rate and rate error**: your **rate** is the correction you command with `gc_adjust_ppb`, in
  ppb, on top of the crystal's own error. The **rate error** is the crystal's error plus your
  commanded rate, in ppb: what makes the offset grow or shrink. An offset of zero with a rate
  error of 30 ppm grows by 30 us every second. The `no-step` check keeps the rate error below
  50 ppm (50,000 ppb) after the first LOCKED.
- **`ms` and `sm`**: the two path times of section 2, in nanoseconds (they are not
  milliseconds). `ms = t2 - t1 - corrections` is the delay master to node plus the offset;
  `sm = t4 - t3 - correction` is the delay node to master minus the offset.
- **messages**: **Sync** (type 0x0) starts an exchange; **Follow_Up** (0x8) carries its t1;
  **Delay_Req** (0x1) asks the master for t4; **Delay_Resp** (0x9) carries t4 and the
  requester; **Announce** (0xB) carries a master's priority and clock quality. The **sequence
  id** matches a Follow_Up to its Sync and a Delay_Resp to its Delay_Req; the **domain** must be
  0; the **version** is 2; the **length** is the whole message size in bytes; the **type** is in
  the low 4 bits of byte 0. A **port** is one network interface of a clock, identified by the 2
  bytes after its clock identity. A **short** or **empty** message, an **unknown** type, or a
  **wrong** version or length field is refused by `ptp_parse`.
- **exchange and sample**: one exchange is Sync, Follow_Up, Delay_Req and Delay_Resp of
  section 2; a sample is a finished exchange's `(ms, sm)` pair. A **foreign message** (or one
  that is **wrong** or **not mine**) does not belong to the running exchange and is ignored
  (section 4). A **late message** (level 2) waited 20 to 200 us in a switch; at most two of any
  eight messages of one direction wait. A **filter** (level 2) turns samples into an offset
  that resists late messages; the reference uses a median. A **lost** message ends only that
  exchange: the next Sync starts again.
- **servo**: the controller that turns offsets into a **step** (a one-time jump of the clock,
  used for the first offset) and then a **rate** command. The **PI controller** has a
  proportional part (answer to the current offset; **rate** in the `servo` cases) and an
  integral part (the learned crystal error, kept in **holdover**). A **step** is also called a
  jump. **Acquire** is the time to the first LOCKED; **recovery** is the time from a master's
  return to LOCKED and below 1 us again. A servo **learns** the crystal error over repeated
  offsets and **remembers** it when the offset returns to zero.
- **host suite / native-tests**: tests of your C functions compiled with gcc on the host with
  values drawn for each run; each failing line says which case, what was **expected** and what
  **came back** (`got`). The cases **parse** messages and check an exchange, an **offset**
  (**ahead** and **behind**), the **servo**, the **quality** flag, the **compare** of masters,
  the **masters** table, the **filter** (**late** cases), **hold** and **lost**. A **good**
  case returns what a correct clock returns; a **bad** case must be refused or not LOCKED.
- **checks**: `build` compiles the firmware; `trusted-inputs` compares the grader's files; the
  **simulation** runs all three nodes for 40 s (85 s at level 2) to its **end**; each node
  **reports** its quality and true error, **clock error** is true error (your clock minus true
  time), and the **crystal** **warms up** between 18 s and 28 s. The simulation follows the
  run's **plan**, and `trusted-inputs` checks that the grader's files are **unchanged**. The **quiet**
  stretch is 15 to 18 s. The **best master** check
  checks the master followed; the **contractor's clocks** are the six wrong clocks of level 2;
  the **backup** and **primary** masters are the two control-room masters of level 2. In a
  report `expected` is the limit and `got` the measured value, and `passed` or `failed` is the
  verdict; the host suite and build run first, and a red one ends the run there.
