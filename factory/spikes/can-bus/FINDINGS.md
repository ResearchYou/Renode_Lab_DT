# CAN spike on the fixed model: latency, simultaneous sends, gateway, bus-off, load

Firmware and scripts are the [CAN probe](../can-probe/README.md)'s, extended. Every run uses
the fixed `model/LabSTMCAN.cs` and the board `.repl` copy `run_spike.sh` builds (cpus
`stm32f4-lab.repl` with `CAN.LabSTMCAN`). Not re-measured, reused: the MCR workaround
(0x40006400/0x40006800, task 10, cz-can-probe1..3), exact per-filter delivery on the model
(cz-can-model5..7), zero firmware time in `can_send`, no self-reception (cz-can-probe3).

Setup of every run: 500 kbit/s, CAN hubs with loopback, serial execution, virtual
microsecond clock, quantum per run, 4 CPU / 6 GiB pod.

| experiment | status |
|---|---|
| E1 latency 100/10 us | measured, can-10e2-e1-1j |
| E2 simultaneous | measured, cz-can-arb4 (`arb_probe.sh`): no arbitration |
| E3 gateway | measured, can-10f-e3-1 (can-10e2-e3-4 before the bookkeeping fix) |
| E4 bus-off alone | measured, can-10e2-e4-1 |
| E5 load | measured, can-10f-e5-full (frame counts fixed; can-10e2-e5-1 before) |

## E1 latency (2 nodes, std 0x100 every 10 ms, can-10e2-e1-1j)

Rerun after the log lines became one locked `printk` each (see below): both quanta 300 frames
sent, 300 `TXDONE ... ret=0`, 300 received, 0 lost, 0 duplicates, `bad_lines` 0 per node,
`backwards` 0. Quantum 100 us: median **0 us**, p95 **100 us**, max **100 us**. Quantum 10 us:
median **0 us**, p95 **0 us**, max **100 us**. These are the same as 10c's 151 frames (median
0, p95 100/0, max 100); frames come every 10 ms now instead of 20 ms, which did not show.

- Every frame is logged twice, once by each node (the sending node hears its own frame back,
  the hub loopback), and the receiver once. 300 receives per node is therefore right and
  `duplicates` counts per receiving node, never across nodes.
- The model has no bit timing, so a frame is delivered when the sender's mailbox request is
  written, not after a frame time. On silicon a 500 kbit/s 8-byte frame occupies ~250 us and
  queues behind other traffic; the model gives roughly the transmit *start*, quantised.
- Arrival jitter is bounded by the quantum, not by the bus. Use the quantum deliberately:
  100 us for volume tests, 10 us (or finer) when a scenario wants sub-100 us resolution.
- Each node's virtual clock starts at its own boot. Nodes here boot ~100 us apart, and the
  analysis takes every node's first log line off its times; without that, arrival minus send
  came out as a constant 100 us at any quantum and every frame looked 100 us late.
- Firmware LPTIM/USART printing adds nothing measurable at these rates.
- Interleaved lines (10e, 10e2 up to can-10e2-e1-1d): one printk per line is not enough.
  `CONFIG_PRINTK_SYNC` serialises one `printk` call, but a receive in ISR context cut a
  thread's lines or its own in two ("TXDONE ... ret=N0 t=...", the rest lost), 580 bad lines in
  the 100 us run. Each RX callback also shared one hex buffer with the sending thread.
  Now: one buffer per context (`hex` for threads, `isr_hex` for the callbacks) and a spinlock
  around each whole line (`LINE(...)` in `main.c`).

## E2 simultaneous sends: no arbitration (cz-can-arb4, `arb_probe.sh`)

n0 and n1 send in the same virtual 10 ms slots, 300 rounds; n2 listens. `arb_probe.sh` runs
E2 as is, then again with n0's and n1's role words swapped, so the id each machine sends
changes but the order the machines are created in does not.

| run | n0 (created first) sends | n1 sends | rounds with both frames | first at the listener |
|---|---|---|---|---|
| e2 | 0x200 | 0x100 | 300/300 | 0x200 in 299, 0x100 in 1 |
| e2s (swapped) | 0x100 | 0x200 | 300/300 | 0x100 in 300 |

- **No arbitration.** The frame of the machine created first arrives first, whatever its id;
  the lower id does not win. 10c's reading ("0x100 first in 299 of 300") read its own run
  backwards (LEDGER, cz-can-arb3 on 10d's tree; cz-can-arb4 repeats it on this tree).
- Both frames always arrive (300/300), 0-100 us apart (one quantum): nothing is lost at two
  frames per 10 ms slot.
- A scenario must not grade or rely on id priority between machines. Inside one quantum the
  arrival order follows `mach create` order in the `.resc`.

## E3 gateway (3 nodes, n0 -> n1 can1 as 0x300, n1 can2 -> n2 as 0x4FF, can-10f-e3-1)

- 300 sent, 299 arrived on bus A and logged as `RX` by n1 (the first left before n1 had a
  filter), 299 forwarded by n1, 299 received by n2: `SUMMARY e3 sent=300 forwarded=299
  received=299 lost=1`. hop median **0 us**, p95 **100 us**, max **100 us** over 299 frames;
  end to end median **100 us**, p95 **200 us**, max **200 us**. 0 backwards, `bad_lines` 0,
  0 `error executing`. The earlier can-10e2-e3-4 numbers (298 forwarded, `lost` 2,
  `gateway_lines` 0, node 2's 299 lines for 298 forwards) were analyser bookkeeping: no
  frame was lost on bus B; 298 was the wrong number, 299 is right.
- The first frame (seq 0, sent at 300 us, filter at 500 us) is out by construction. Excluded
  from the end-to-end time as well: it never passed the gateway.
- Nodes boot ~100 us apart here and each clock starts at its own boot, so the hop takes each
  side's boot off its time; without it every hop read 100 us.
- Fix: `gateway_lines` now counts the gateway's `RX` lines for the source id (it logs no
  `TX`), and the gateway-on cutoff is the timestamp of n1's `FILTER id=300` line instead of
  a fixed 20 ms, which had silently dropped seq 1 (sent at 10.3 ms) as well as seq 0.
- The crossing costs about one quantum per hop (median 0, p95 100) and two quanta end to end:
  the forwarding thread runs a quantum after the receive and node 2 hears the frame a quantum
  after its send. Twice the E1 latency, no extra bus time spent.

## E4 alone on a hub (1 node, 10 frames, can-10e2-e4-1)

All 10 `can_send` calls return **0** and the state stays `error_active` after every one,
tec **0** and rec **0** before and after all 10 (`can_get_state` returns 0 too). 0 bad lines,
0 `error executing`.

- The model does not model acknowledgements or bus errors: nobody knows the hub has no other
  node, so there is no error counter climbing and nothing goes bus-off. A frame sent into
  the void looks exactly like an acknowledged one.
- A scenario cannot test bus-off recovery on this model. The contract `can_get_state` reports
  is exercised (state and counters are readable and sane) but stays constant; firmware that
  waits for `CAN_STATE_BUS_OFF` will wait forever.
- The 100 us between a send and the read is the quantum, no error signalling interval.

## E5 load and cost (5 nodes, 20 virtual s, twice in one pod, can-10f-e5-full)

Run after the frame-count fixes: 20 virtual s per run, 5000 frames per sender, twice in one
pod. `SUMMARY e5 sent=20000 received=20000 lost=0 identical=true` (received is the counter's
total divided by the 3 copies per frame). The two runs' UART logs are byte-identical
(`e5_logs_identical` true), 0 bad lines, 0 `error executing`. Cost: **99 s** and **102 s**
wall for the two runs (`can-10f-e5-full2`), **4.95** and **5.1 wall s per virtual s**, peak
RSS **1981 MiB** and **2028 MiB** for five nodes (`can-10f-e5-full`: 101 s, 5.05, 1996 MiB
for run a). Both runs logged all 20 `COUNT` lines, 750 per id per second, 3000/s total.

- Wiring: n0..n3 send 0x400..0x403 at 250 frames/s each on hub A (no hub loopback: the
  sender's own echo would make a fourth frame in its 3-deep RX FIFO and overrun it). Each
  sender relays the other senders' frames on can2 in the second half of the period, one send
  per 125 us slot; the three senders other than a frame's own each relay it, so n4 on hub B
  sees every frame **three times**: 750 per id per second, 3000/s. gen_resc's "each relay
  sends every frame twice" was wrong: each frame is relayed by three senders, and 3 copies
  is what the counter sees.
- `e5_relay_rx` does not log a relay receive by design, so the old "no relay logged a
  receive" was never a fault.
- Filters: the model's 16-bit id/mask bank leaves an unused half all zeros, and an all-zero
  id+mask half matches *every* frame (with the FMI of that half); a fourth filter spills into
  bank 8's empty half. E5 uses one group filter (id 0x400, mask 0x7FC) per node.
- `e5_send` uses the role-word byte at bits 24-31 as the run length in seconds (0 = 20);
  `E5_SECONDS=N bash run_spike.sh` passes it, so development runs can be 2 s.
- Overrun: the model's RX FIFO holds 3 messages and keeps the newest three; relays are
  therefore sent one per slot, and the counter snapshots at second*1e6 + 1 ms so each window
  holds whole periods (the last period's relays finish before the next snapshot).
- Peak memory is ~2 GiB for five nodes (~400 MiB per node, down from ~1 GiB per node before
  the relay timing fix); the lab default of 6 GiB fits five nodes.

## What the vehicle network scenario can rely on / must avoid

- Rely on: exact per-filter delivery of the configured ids (10d), delivery of every frame of
  a simultaneous burst (E2), the arrival and gateway latencies above with their quantum,
  three copies of every relayed frame reaching the far hub when relays are spaced at least a
  quantum apart (E5).
- Must avoid: id priority between machines (E2: no arbitration, creation order decides),
  bus-off after lone sends (E4: none), exact gaps inside a burst (no bit timing, E1/E2),
  more than three frames into one node's RX FIFO before its ISR runs (overrun keeps the
  newest three), an unpaired half in a 16-bit filter bank (an all-zero half matches every
  frame), more than one filter per node on a receive-only listener unless the bank halves
  are full, and a relay scheme that depends on every node's ids being registered.
- Cost: ~2 GiB for five nodes and ~5 wall s per virtual s (E5, can-10f-e5-full); put senders
  and listeners on one hub only where the count is checked against a plain `RX` log, not a
  scheduled counter.
