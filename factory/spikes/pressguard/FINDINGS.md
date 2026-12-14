# FINDINGS: PressGuard spike, n3 forwarding and the cost table

Renode 1.16.1, Zephyr 4.4.1, `stm32f4_disco`, one ELF on up to five machines (n0 channel A, n1
channel B, n2 plant, n3 network, n4 HMI), serial execution on the cluster through `./.lab`
(base image `renode-lab/base:zephyr4.4.1-renode1.16.1`). Status: hub wiring fixed in review; channel and plant RX still open.

## 1. The earlier bugs and fixes (kept, from ps-sp4)

1. **Every role word overwritten.** `gen_resc.py:94` tested `if role_words is not None:`, true for
   `False`, so with `--role-words` off every machine got 0xFFFFFFFF and every node printed
   `FATAL net uart`. Fixed: `if role_words:`.
2. **Connection ids used as array indices.** `frame_conn()` returned wire ids (0x51A00001 …), the
   injection table used 1..4 and `inject_poll()` looped `for (conn = CONN_B_IO; …)`, about 1.37
   billion `held[conn]` reads inside the 1 ms network timer (the `non existing peripheral at
   0x5AA07C38` warnings). Fixed: the four slots are indices 0..3 (`main.c:32-35`), `frame_conn()`
   returns them (`main.c:172-184`), `inject_poll()` loops `for (conn = CONNS; conn > 0u; conn--)`
   (`main.c:237`), and the ids only reach logs and CRC through `conn_ids[]` (`main.c:155`).
3. **50 us timer on every machine** (20,000 interrupts/s). Fixed to 1 ms (`main.c:55`), the frame
   goes out whole from the work thread with `uart_poll_out` (`frames.c:227-240`).

## 2. n3 forwarding (step 1)

> **Review correction (2026-12-14, run `cz-ps-wire1`).** The hub is not broken. `gen_resc.py`
> put the channels on `cellnet` through **usart1**, but their firmware talks on **usart3**
> (`frames.c` `frames_init`: plant and HMI use usart1, channels and network usart3); the
> channels' usart3 sat alone with each other on `crosslink`. The hub probe below injected with
> `WriteChar`, which feeds a byte into that USART's own receiver and never goes out on the hub,
> so it could not show delivery. With `cellnet` = n0/n1/n3 usart3 + n4 usart1 (crosslink
> dropped: a USART joins one hub), 1 virtual s: n3 `FWD` **605** (was 7), n4 `STATUS` **598**
> (was 0), 18.4 s wall, 0.84 GiB. Still open: n0/n1 log no `RX` and n2 no `RXOUT`, and n3
> forwards only 131 of the plant's 596 channel frames. Interrupt-driven RX across machines
> works on this platform (HALO run `cz-hc-b1`: `uart_irq_callback_user_data_set` +
> `uart_irq_rx_enable` on USART3, 989 frames received over a hub), so "the ISR never runs"
> below is a firmware problem, not Renode. The cost table in section 3 predates the fix.


n3 read only its first line. Polling was added for the second line (`other_uart`, usart1), as
asked: the run-time ISR switching (`line_isr_on`, the second `line_open`, the callback
re-registration) is gone and `frames_drain_other()` now does `uart_poll_in` into the same frame
ring from the work thread (`frames.c:241-252`); the network line keeps its interrupt.

Run `ps-sp5-trial-1214111712` (1 virtual s, five machines): n3 forwarded **7 frames** (was 0) and
logged `LOAD` once per second, every machine booted with its right role and no `FATAL`, 17.1 s
wall, 0.80 GiB peak, no `non existing peripheral` warning. Run `ps-sp5-trial3-1214121020` with the
same tree repeated it: roles 0a/0b/02/03/04, `LOAD` at 1.1 and 2.0 s, **1 virtual s in 18.1 s
wall, 0.80 GiB peak**.

So n3 forwards. **But the frames still do not reach the channels** (`RX` 0 on n0/n1, `RXOUT` 0 on
n2, `STATUS` 0 on n4) although the nodes send 299/299/596 frames. That was checked with the hub
wiring in the generated `.resc` first (`spike.resc:49-65`): n0/n1 usart3 and n3 usart3 are all
`connector Connect`ed to `cellnet`, n3 usart1 and n2 usart1 to `plantnet` — the wiring is right.

Confirming run after the final comment edits `ps-sp5-final-1214124833`: all five BOOT/START, n3
`LOAD`×2 and 7 `FWD`, no FATAL, no `non existing peripheral`, 1 virtual s in 14.2 s wall, 0.80 GiB
peak, one compiler warning (`main.c:767`, an unused `began` that came with the tree).

What the byte-level probe found (runs `ps-sp5-hub4` … `hub63`, script `hubprobe.sh` deleted in review; a listener on `CharReceived` of
n0/n1/n4 usart3/usart1, one injected `0x55` on n4.usart3):

- A byte written on a port **is received by a listener on the same port** (loopback works), but
  the injected byte never reaches a hub *peer*.
- With **no listeners**, n0.usart3.log receives the bytes n1 writes on cellnet and the plant's
  frames: the hub delivers to a `CreateFileBackend` port.
- With listeners on the other machines' ports, Renode's hub delivers almost nothing to them (n0
  and n1 each got 900 bytes in 0.2 s, all of it their own boot banner and writes).
- `machine Pause` (and a `machine Reset` equivalent) is what the script uses everywhere; the
  STM32 USART model exposes no hub property (`usart3` has `CharReceived`, `WriteChar`; no
  `Connect`/`Hub`), and `CreateUARTHub` takes only `name` and `loopback`; the `loopback` flag
  changes nothing here.

Consequence for the firmware: **a Zephyr node that reads its port by interrupt does not work in
this setup; reading by polling (as the work thread does for the network's second line) does** —
n0..n4 all log cleanly and five nodes boot in 18 s, but the polled source is the own port's
registers, and those stay empty for hub traffic. So either the Renode hub (1.16.1) does not push
into a USART of another machine in serial execution, or the firmware's usart setup misses
something the hub needs (e.g. receiver enable timing). n0's channels also got 16 fewer `SCAN`s
per second in a 1000 us run than in a 100 us run (701 vs 1700 in 5 s, below the 2000 slots), and
n2. The plant stays late-free.

## 3. Cost table (step 2)

5 virtual s per cell, `run_spike.sh`, run `ps-sp5-cost2-1214124110` (the first attempt,
`ps-sp5-cost-1214121115`, was discarded because `/usr/bin/time -v`'s clock reads 0.00 s here; the
shell clock is used now). Wall seconds, peak RSS, and wall seconds per virtual second:

| machines | quantum 100 us wall s / peak GiB / s per virtual s | quantum 1000 us wall s / peak GiB / s per virtual s |
|---|---|---|
| n0, n1 | 41.50 / 1.03 / 8.30 | 25.78 / 0.81 / 5.16 |
| n0..n3 | 50.82 / 1.20 / 10.16 | 20.87 / 0.86 / 4.17 |
| all five | 59.42 / 1.33 / 11.88 | 27.09 / 0.94 / 5.42 |

No `STEP_LATE` and no `non existing peripheral` warning in any cell. The channels are paced by
their own log traffic: at 1000 us they emit 981 lines instead of 3510 per 5 s, because the 1 ms
slice, the full UART and a ~7 ms wall time per scan starve the 2 ms slots.

## 4. Q1 identity

Run `ps-sp5-q1c-1214123944`: n1 boots with the **same** word as n0 (`role_word` 0x0A), then at
0.5 s the word `0x080FC000` is read (0x0000000A), the machine is reset in three variants
(`machine Reset` → n1.reset macro warning, `sysbus Reset`, and writing 0x0A again) and read back:
**0x0000000A every time**, n1 stays BOOTed as 0a. The firmware word survives a reset because the
reset does not touch that RAM address; nothing depends on the `.repl` initial value.

## 5. Q4 plant load

Run `ps-sp5-q4-1214123330`: the plant's `LOAD` is emitted per step (about 1 ms), not per second;
over 2.5 s after the boot second: busy 5702 us once (boot), then **p50 0 us, max 200 us per
second**, 8.9–14.6 ms of work per second; **0 `STEP_LATE`** in a 5 s run.

## 6. Q5 network hop

Same run: 33 `FWD` lines in 5 s, i.e. **6.6 frames per second** through n3. Every
`rx_last_byte_us` equals the `FWD` stamp, so the hop measures **0 us at 1 ms granularity**: the
forwarded frames arrive long before the receiver looks. The kernel has no scheduler ticks, but
the loop thread sits at the same PC (`0x800811a`) in all five samples of the breakpoint sample
(taken from the Q4 run, `LOOPPC 1..5`), so the wake is Zephyr's timer wake-up, not a tick.

## 7. Recommendation

**No, a participant run cannot take under 3 minutes wall.** Five MCUs at 100 us cost 11.9 wall s
per virtual s (59 s for 5 s), so 100 virtual s needs about 20 minutes and a 30 s run about 6
minutes; even at 1000 us it is 5.4 s per virtual s (9 minutes for 100 s, 2.7 minutes for 30 s),
which is still over budget and changes the timing the challenges measure.

Cheapest of the three, by the numbers:

1. **(a) Plant and network as C# peripherals** — the two-channel row is 8.3 s per virtual s at 100
   us; plant and network add 0.85–1.5 s per virtual s per machine (12–18 % each), the HMI
   another ~0.4. Removing the three model machines would leave roughly 8–9 s per virtual s, still
   over 3 minutes for 30 s. It also costs the challenge its "write the plant / the protocol".
2. **(b) quantum 1000 us** — halves the wall time (11.9 → 5.4 s per virtual s) but starves the
   channels (981 instead of 3510 lines per machine per 5 s) and puts 1 ms quantisation on every
   interleaving.
3. **(c) shorter runs** — linear and predictable: 2.2 s per run at 100 us for 5 s of virtual
   time, and the events of a run live in the first 2 s (valve script 0.5–2.0 s).

Suggested combination for the spec: keep 100 us, cut every run to ≤ ~15 virtual s (about 3
minutes), and if the plant/network are the C# side, run the firmware-only channels for longer.
Before any of that the hub problem of section 2 must be solved, otherwise only n3 inter-machine
function is proven.

Open questions: Q2 (halt/pause of a channel), Q3 (jitter and latency) and Q6 (determinism) of the
old plan stay unmeasured; `analyze.py` answers them once frames arrive.