# Spike B: a CAN bus with time, arbitration and errors

**Asked.** Can run-time C# on an unmodified Renode 1.16.1 give a CAN bus where frames take time, the lower
identifier wins, errors are counted and a node can go bus-off, with a result that does not depend on the quantum,
the order of machine creation or the host's threads?

**Answer: yes, it worked.** Zephyr's `can_stm32_bxcan.c` runs on it unmodified, and Zephyr's own CAN suite passes on it.

Image `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1`
(`sha256:d20bbb79af01473394f1df9700eddb7744c0a7da65700225370cdf9f9af7f288`), board `stm32f4_disco`, 125 kbit/s,
quantum 100 us unless named. No image was built.

| File | Content |
|---|---|
| `TimedCAN.cs` | `TimedCANHub` (the medium), `CANBits` (stuffed bits and CRC of a frame), `TimedSTMCAN` (bxCAN written from RM0090 and the driver) |
| `OwnClock.cs` | copy of [../own-clock/OwnClock.cs](../own-clock/OwnClock.cs), needed |
| `node/` | one Zephyr firmware for all nodes; the script writes each node's message table into flash |
| `run.py OUT [experiment...]` | (`EXACT=1`, `KINDS=timed` in the environment are optional) builds, flies each experiment on the stock and on the timed bus, then calls `judge.py` |
| `judge.py OUT` | checks the traces with its own CAN encoder, bus rules and the response-time bound; shares no code with the model |

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p --cpu 4 --mem 6Gi \
  --collect /workspace/output --id rx-can12 --out ~/lab-runs/rx/can12 --cmd 'cd /work/p && python3 run.py /workspace/output/o'
```

## How it works

The hub decides at the master's synchronisation point (`MasterTimeSource.SyncHook`), when all machines stand still and
every request up to now is known. A frame that starts now has its first effect after 32 bit times or more
(256 us at 125 kbit/s, 32 us at 1 Mbit/s). If the quantum is shorter than that, every effect is still in the future
and goes into each machine's own clock at its exact time. So 500 kbit/s needs a quantum of 64 us and 1 Mbit/s one of 32 us; the default is 100 us. This is conservative parallel simulation; the frame length is the lookahead.

## What came out (rx-can12, repeated in rx-can13)

| Experiment | Stock Renode | Timed bus |
|---|---|---|
| `arb`: three nodes send at once | order of creation, 2 us apart: `RX 20100 id=300`, `RX 20103 id=200`, `RX 20105 id=100` | priority order, one frame time apart: `RX 20891 id=100`, `RX 21803 id=200`, `RX 22715 id=300` |
| `starve`: 60 frames 0x080 back to back against 0x400 | `TX id=400 ok=12 ... max_us=0` | `TX id=400 ok=12 ... max_us=54720` |
| `rate`: a 250k node on a 125k bus | nobody notices: `TX id=100 ok=20 bad=0`, both receivers `rx=20` | sender goes bus-off four times: `STATE 29970 state=3 tec=255`; `ok=13 bad=7 err=-114` |
| `alone`: nobody to acknowledge | `ok=20 bad=0` | `ok=0`, `STATE 36113 state=2 tec=128`, then stays error-passive and never bus-off, as ISO 11898-1 has it |
| `inject`: three frames destroyed | not possible | three retries, all 20 frames arrive, `tec=4` (3 x 8 - 20) |
| `attack`: a second node sends the victim's identifier with dominant data | no effect: `TX id=100 ok=40 bad=0`, `tec=0` | 16 collisions take both to TEC 128 in 6 ms, then the victim climbs: `STATE 202002 state=3 tec=255` on n0; the attacker stays on the bus |

The attack is the one of Cho and Shin (CCS 2016). Their paper gives +8 per collision while the victim is error-active
and a net +7 per period while it is error-passive; from 128 that is 18 or 19 periods of 10 ms. The run needed 18.

Judge, last line in both runs: `judge: PASS`. Among its lines:

- `PASS set-timed: 105 frame lengths equal the independent encoder`
- `PASS set-timed: 0x600 longest response 4966 us, analytical bound 6268 us` (bound of Davis et al. 2007, six messages, all below)
- `PASS set: same frame sequence for set-timed, set-timed-par0, ...` (quantum 20, 100 and 300 us, machines created in reverse, four parallel runs)

The checks for `alone` and `rate` and the comparison of what senders were told were added after the seeded faults of
[../driver-oracle/README.md](../driver-oracle/README.md) had shown that the judge missed them. The saved traces of rx-can12,
rx-can13 and rx-can14 pass the longer judge as well.

**A suspicion about Zephyr's driver.** `NOTE rate-timed: n0 was told ok 13 times for 0x100, the bus carried 16`. At bus-off
`can_stm32_bxcan.c:245-277` tells the application `-ENETUNREACH` and writes RQCP, but not the abort bit ABRQ. The mailbox stays
pending, and after automatic recovery the controller sends a frame that the application believes lost. This follows from
the driver's text and from this model; it was not tried on a chip.

**Independence.** Bus trace `2918815ef324` is byte-equal for the plain run, the reversed one and four runs *without*
serial execution (rx-can13). The stock hub gave four different sets of node logs in its four parallel runs.
With another quantum the order and the lengths are equal, and all times move by up to 0.1 ms. The cause is a timer started
at boot, see "Second defect" in [../own-clock/README.md](../own-clock/README.md). With the hook described there (`EXACT=1`,
rx-can14) the 105 frames of 20, 100 and 300 us quanta start within 0.34 us of each other.

## Zephyr's own suite as judge (rx-oracle-can1, rx-oracle-can2)

`tests/drivers/can/api` and `can/timing`, unmodified, `stm32f4_disco`:

| Model | can/api | can/timing |
|---|---|---|
| stock `STMCAN` | 3 pass, 51 fail (`E: Failed to enter init mode`) | 2 fail |
| stock with MCR written from outside | 7 pass, then hangs in `test_filters_added_while_stopped` | 1 pass, 1 skip |
| the factory's `LabSTMCAN`, same workaround | 7 pass, hangs in the same test | 1 pass, 1 skip |
| **`TimedSTMCAN`**, no workaround | **51 pass, 0 fail, 3 skip** | **1 pass, 1 skip** |

## What failed on the way

- rx-can1 to rx-can9 used `mach create`. Deliveries came up to one quantum late (`LATE n0 due 20464000 at 20500000`) and
  the four `set` traces differed. The cause was the clock all machines share; it became spike A. With own clocks: no late line at 20 and 100 us.
- In rx-can11 the attacker and the victim were not aligned, and the victim did not reach bus-off. The trigger frame is now longer.

## Not modelled, not checked

- Classical CAN only, no CAN FD. Sampling point, synchronisation jump and oscillator drift are not modelled: rates match (2 %) or they do not.
- A node with a wrong rate destroys a frame 12 bits after its start. That number is a choice, not a measurement.
- Overload frames, time-triggered mode, wake-up from sleep by bus activity.
- Bus-off recovery counts 128 x 11 bits on an idle bus.
- At 300 us the quantum is above the 256 us limit in the error case; that run had 8 deliveries late by up to 9 ns, from the CPU's 10 ns instruction step.
- No comparison with a real bus or a logic analyser.
