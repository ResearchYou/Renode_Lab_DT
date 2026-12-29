# Spike D: an RS-485 pair with a direction pin

**Asked.** Can run-time C# on an unmodified Renode 1.16.1 show the classic half-duplex mistakes (driver enable
released too early, held too long, wrong bit rate), and does unmodified Zephyr Modbus still work on it?

**Answer: yes, it worked.** On the stock UART hub every faulty firmware passes. On the timed pair each one fails.

Image `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1`
(`sha256:d20bbb79af01473394f1df9700eddb7744c0a7da65700225370cdf9f9af7f288`), board `stm32f4_disco`, USART3 with PD8 as DE,
9600 baud, quantum 100 us. No image was built.

| File | Content |
|---|---|
| `TimedRS485.cs` | `RS485Bus` (the pair) and `TimedSTM32UART` (USART with character time, TXE, TC, ORE, FE, parity bit; GPIO input 0 is DE) |
| `OwnClock.cs` | copy of [../own-clock/OwnClock.cs](../own-clock/OwnClock.cs), needed |
| `node/` | one Zephyr firmware: a raw poller and server with four DE habits, and Zephyr's Modbus client and server with `de-gpios` |
| `run.py OUT [experiment...]` | builds, flies each experiment on the stock hub and on the timed pair, then calls `judge.py` |
| `judge.py OUT` | checks the traces with its own arithmetic: character time, DE cover, sampling moment, Modbus check value, silence between frames |

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p --cpu 4 --mem 6Gi \
  --collect /workspace/output --id rx-rs6 --out ~/lab-runs/rx/rs6 --cmd 'cd /work/p && python3 run.py /workspace/output/o'
```

## How it works

The pair records when each DE moved and which character is on each TX. The line level at any moment follows from that, and
a receiver samples the middle of every bit after a falling edge, as a UART does. A cut character, a collision or a wrong rate
therefore needs no rule of its own. DE can move at any time, so nothing is certain before the last sample. The pair decides at a
synchronisation point after it and delivers a fixed 100 us after the sample. That is the price: the receiver sees every
character 100 us late, about one bit at 9600 baud.

## What came out (rx-rs6, same hashes in rx-rs5)

20 polls each. `n0` is the master, `n1` the server.

| Experiment | Stock hub | Timed pair |
|---|---|---|
| `right`: DE falls at TC | `END role=0 ok=20` | `END role=0 ok=20 broken=0 silent=0 errors=0` |
| `early`: master drops DE at TXE | `ok=20` | `END role=0 ok=0 broken=0 silent=20`; server `ok=0 broken=20` |
| `earlyserver`: server drops DE at TXE | `ok=20` | `BROKEN poll=0 n=7 last=a6 want-crc=c6a6`, `ok=0 broken=20` |
| `halfserver`: server drops DE 400 us after TXE | `ok=20` | `BROKEN poll=0 n=8 last=fe want-crc=c6a6`, `ok=0 broken=20` |
| `long`: master holds DE 6 ms after TC | `ok=20` | `BROKEN poll=0 n=6 last=c6 want-crc=e3e9`, `ok=0 broken=20 errors=20` |
| `modbus`: Zephyr's stack, unmodified, 8E1 | `END modbus ok=20 bad=0` | `END modbus ok=20 bad=0 err=0` |
| `modbus-baud`: server at 19200 | `ok=20 bad=0` | `END modbus ok=0 bad=20 err=-116` |

The last character is what gives the first mistake away: in `earlyserver` the reader gets 7 of 8 bytes, in `halfserver`
the last byte arrives as `FE` instead of `C6`, because DE fell 3.8 bits into it and the idle line reads as ones.

Judge lines from the same traces:

- `PASS modbus-timed: every character arrives once, at the other station, sampled 10.5 bits after its start`
- `PASS modbus-timed: shortest silence between frames 4077 us (3.5 characters are 4010 us)`
- `PASS long-timed: two drivers enabled 20 times, first for 1847 us; 20 characters sent then, 0 heard`

**Independence.** Traces and logs are byte-equal with serial and with parallel execution (`right` `afb7b9ee`,
`early` `19b26dba`, `modbus` `85126506`). At a 20 us quantum the node logs are equal and the trace is shifted in time
(see "Second defect" in [../own-clock/README.md](../own-clock/README.md)). No late event in any run.

## What failed on the way

- rx-rs1: a missing include. rx-rs2: the local client was cut off by its own `timeout`, no result here. rx-rs3: a C# error.
- rx-rs4: DE was held only 3 ms in `long`, and the server answered later than that: no collision. Now 6 ms.
- rx-rs5 ended `judge: 1 FAIL`. The judge asked for characters *received* during a fight, and with two stations nobody
  listens then, because RE is tied to DE. The judge now takes the overlap from the DE lines of the trace. The full
  repeat rx-rs6 ends `judge: PASS`.

## Not modelled, not checked

- Two drivers with different levels: electrically undefined. Here the driver enabled first wins. That is a choice.
- DMA, IDLE, 9-bit addressing, LIN, RTS/CTS and the smartcard mode of the USART. Bias and termination. Transceiver delay.
- `RS485Bus.Contentions` counts characters received during a fight; it needs a third, listening station and was never above 0.
- Only two stations and only one USART type were run. No comparison with real hardware.
