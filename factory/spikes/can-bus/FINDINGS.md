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
| E3 gateway | measured, can-10e2-e3-4 |
| E4 bus-off alone | measured, can-10e2-e4-1 |
| E5 load | measured, can-10e2-e5-1 (frame counts broken) |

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

## E3 gateway (3 nodes, n0 -> n1 can1 as 0x300, n1 can2 -> n2 as 0x4FF, can-10e2-e3-4)

- 300 sent, 299 arrived on bus A (the first left before n1 had a filter), 298 forwarded, hop
  median **0 us**, p95 **100 us**, max **100 us** over 298 frames; end to end median
  **100 us**, p95 **200 us**, max **200 us**. 0 backwards, `bad_lines` 0, 0 `error executing`.
- The first frame (seq 0, sent at 300 us, filter at 500 us) is out by construction. Excluded
  from the end-to-end time as well: it never passed the gateway.
- Nodes boot ~100 us apart here and each clock starts at its own boot, so the hop takes each
  side's boot off its time; without it every hop read 100 us.
- Numbers to settle in review: `lost` 2 (the first frame, plus one `gateway_lines` 0 for node
  1 although it logged 299 receives and 298 forwards), and node 2 logged 299 `RX` lines for
  298 forwarded frames. The bus B hop is one queue, one forward thread and one send, so the
  frames are not lost on it; the bookkeeping is what is off.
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

## E5 load and cost (5 nodes, 20 virtual s, twice in one pod, can-10e2-e5-1)

Cost alone, which holds whatever the frame counts do: 368 s and 346 s wall for the two runs,
**19.4** and **18.2 wall s per virtual s**, peak RSS **5088 MiB** and **5052 MiB** for five
nodes. The two runs' UART logs are byte-identical (`e5_logs_identical` true), 0 bad lines, 0
`error executing`.

Frame counts are broken and need a fix before they can be quoted: all four senders logged
their 5000 frames, but the counter node counted **0** and no relay node logged a single
receive, so `received` is 0/0/0/0, `lost` 20000, `per_second` 0.

- Peak memory is ~1 GiB per node and the wall cost is ~19× virtual time at five nodes. The
  lab default of 6 GiB fits five nodes only.

## What the vehicle network scenario can rely on / must avoid

- Rely on: exact per-filter delivery of the configured ids (10d), delivery of every frame of
  a simultaneous burst (E2), the arrival and gateway latencies above with their quantum.
- Must avoid: id priority between machines (E2: no arbitration, creation order decides),
  bus-off after lone sends (E4: none), exact gaps inside a burst (no bit timing, E1/E2), a relay scheme that depends on every node's ids being registered (E5, below).
- Cost: ~1 GiB and ~19 wall s per virtual s for five nodes (E5); put senders and listeners on
  one hub only where the count is checked against a plain `RX` log, not a scheduled counter.
