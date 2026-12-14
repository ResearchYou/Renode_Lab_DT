# Chain spike (bms-sp2): latency, broadcast, link break, cost

Status: measured (review rewrite; runs `cz-chain-all1`, acceptance `cz-chain-all2`, tests
`cz-chain-tests1`). Renode
1.16.1, Zephyr 4.4.1 (tickless, 10 kHz tick: the defaults, `cz-chain-kconfig1`), `stm32f4_discovery-kit` machines,
one ELF for all roles, topology of SPEC section 2, serial execution, quantum 100 us unless
noted.

## Files

- [node/src/main.c](node/src/main.c): one firmware; the role word at `0x080FC000` (bits 0-7
  node, 8-11 experiment) picks the lines and who sends. Interrupts only queue: frames leave
  from a TX thread, log lines from a log thread. Log format in the file's header comment.
- [gen_resc.py](gen_resc.py): one experiment's Renode script through labkit's `Resc`.
- [run_spike.sh](run_spike.sh): builds once, runs the phases one after another in one job
  (`meta` = virtual s, quantum, wall s, peak KiB, rc), then [analyze.py](analyze.py) writes
  `summary.json`. Tests: [tests/test_analyze.py](tests/test_analyze.py).

```bash
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/chain \
  --firmware-path /work/chain --cpu 4 --mem 6Gi --timeout 3000 --id <id> \
  --cmd 'cp -r /work/chain /tmp/c && cd /tmp/c && bash run_spike.sh /tmp/c/results'
```

## Already answered before this spike

| Q | Answer | Run |
|---|---|---|
| Q1 | USART1, USART3 and UART4 deliver RX interrupts at the same time; 80 of 80 bytes arrive per line. | `cz-uart3-probe` |
| Q4 (mechanism) | `mach set "nX"` + `connector Disconnect sysbus.<uart> <hub>` between two `emulation RunFor` segments cuts the line both ways; bytes sent meanwhile are dropped; `connector Connect` restores it. | `cz-uart-break2` |
| | Bytes of one `uart_poll_out` burst arrive together: the baud rate is not emulated. | `cz-uart3-probe` |

## Q2: chain latency (E1: n0..n4, 10 virtual s, 199 frames every 50 ms)

Every number is a difference of two stamps of **one** machine's clock: the round trip on
n0's, each hold (frame in, frame out) on the CMU's own. A frame passes 7 holds (n1, n2, n3
down; n4 turns it; n3, n2, n1 up) and 8 links.

| Quantum | Round trips | Round trip us (median / p95 / min / max) | Hold us, n1-n3 (median, min-max) | Hold us, n4 | Link us (median) | Run |
|---|---|---|---|---|---|---|
| 100 us | 197 of 197 due | 2100 / 2200 / 2100 / 2201 | 200, 200-201 | 162, 118-217 | 96 | `cz-chain-all1` e1q100-1 |
| 10 us | 197 of 197 | 1400 / 1410 / 1300 / 1411 | 180, 120-211 | 169, 118-218 | 18 | `cz-chain-all1` e1q10 |

- **A UART link costs one quantum.** A frame sent inside a quantum reaches the other machine
  at the next synchronisation: about 100 us at a 100 us quantum, 18 us at 10 us.
- **A 200 us one-shot `k_timer` is two kernel ticks** (the tickless default is 10 kHz, so
  100 us ticks): it expires on a tick boundary 100-200 us after it was armed, plus the TX
  thread's few us. At a 100 us quantum every frame arrives on a quantum boundary, which is a
  tick boundary, so the hold is exactly 200 us on n1-n3; at 10 us frames land inside a tick
  and the hold spreads to 120-211 us. n4's spread at 100 us (118-217) comes from its clock,
  which drifts against the tick grid (see Q3).
- Two runs at 100 us give byte-identical logs on all five machines.

## Q3: physics broadcast (E2: n5 sends 8 bytes on UART4 every 10 ms, n1..n4 receive; 10 virtual s)

| Run | Sent | Lost | Duplicates | Out of order | Bad xor/value | Receive period us (median, min-max) | Receive minus send us (first tenth -> last tenth) |
|---|---|---|---|---|---|---|---|
| `cz-chain-all1` e2-1 | 999 | 0 | 0 | 0 | 0 | 10000, 10000-10100 | 89 -> 300 (all four receivers alike) |
| `cz-chain-all1` e4-1 (40 s, all traffic) | 3999 | 0 | 0 | 0 | 0 | 10000, 9952-10101 | 94 -> 947..993 |

- e2-1 and e2-2 are byte-identical on all five machines.
- **The machines' clocks drift apart by about 21 us per virtual second** (receive minus send
  grows 211 us in 10 s, 850-900 us in 40 s). The one-way latency itself is one quantum (89-100
  us at the start). This is Zephyr's tickless SysTick on a busy machine losing time, the same
  effect as AquaLine's (`cz-aql-smoke1` vs `cz-aql-smoke2-notickless`), which AquaLine fixed
  with `CONFIG_TICKLESS_KERNEL=n` and a 2 kHz tick. VoltChain cannot simply copy that: a
  fixed tick quantises every `k_timer`, and the 200 us hop delay would become a full tick
  (500 us at 2 kHz, 100 us at 10 kHz). See the recommendations.

## Q4: link break (E3: E1 traffic, 8 virtual s, n3's USART3 off `chain23` from 5.0 to 5.8 s)

`cz-chain-all1` e3: 16 round trips lost, seq 99-114, exactly the frames sent from 5.000 to
5.750 s. Last good before: seq 98 (sent 4.950 s). First good after: seq 115, sent at 5.800 s,
the first frame after the reconnect. No partial frame anywhere (no `SHORT` line): the break
and the reconnect fall between `RunFor` segments, on quantum boundaries, and a frame is one
burst. The BMU sees the break as missing round trips from the first cycle, so SPEC F4's
"detect within 300 ms" leaves room for 5 missed cycles.

## Q5: cost (all six machines, E1 + E2 + 100 ms PDU request/response, 40 virtual s)

| Run | Machines | Virtual s | Wall s | Wall s per virtual s | Peak GiB | Identical |
|---|---|---|---|---|---|---|
| e1q100-1 / -2 | 5 | 10 | 15.2 / 15.0 | 1.52 / 1.50 | 0.80 | yes |
| e1q10 | 5 | 10 | 53.0 | 5.30 | 1.33 | - |
| e2-1 / -2 | 5 | 10 | 17.3 / 16.1 | 1.73 / 1.61 | 0.82-0.86 | yes |
| e3 | 5 | 8 | 12.6 | 1.57 | 0.78 | - |
| e4-1 / -2 / -3 | 6 | 40 | 66.7 / 65.2 / 66.5 | 1.67 / 1.63 / 1.66 | 1.48-1.54 | yes (all three) |

From the acceptance run `cz-chain-all2`, one Renode at a time in a 4-CPU job; `cz-chain-all1`
gave the same within 15% (e4 66.5-75.7 s, e1q10 61.9 s). Wall seconds include Renode's
start-up (about 3.5 s). PDU link in e4: 399 of 399 requests answered, round trip 200 us on
n0's clock (one quantum each way), in all three runs.

## Recommendations for VoltChain (SPEC sections 2 and 6)

1. A 6-machine VoltChain run at the 100 us quantum costs about 1.7 wall s per virtual s: a
   120 virtual s scenario fits in about 3.5 minutes. The 10 us quantum costs 3.5x more; use it only
   if a check needs sub-100 us link timing.
2. State link latencies as "one quantum per UART hop"; checks on round trips should allow
   8 x quantum + 7 x hold (2.2 ms at 100 us).
3. Clock drift: either measure everything on one machine's clock (as here) or decide the
   kernel timing for the trusted firmware: tickless keeps 200 us timers at 100-200 us but
   drifts ~21 us/s between machines; a fixed tick stops the drift but quantises timers.
   Checks that compare two machines' stamps need a tolerance of 25 us per virtual s, or a
   shared reference event.
4. F4 (link break): Renode's disconnect drops exactly the frames in the window and the link
   comes back on the first frame after reconnect; no partial frames to model. A scenario
   that needs a cut inside a frame must stall the sender's firmware instead.
