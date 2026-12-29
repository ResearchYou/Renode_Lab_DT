# ps20a: PressGuard, a wire A and B cannot collide on (reading study)

29 Dec 2026. Tree `~/lab-audit/pressguard` at ba1c7231, read only. Nothing built or run. Paths are relative to that tree. All line counts in Q4/Q5 and all predictions in Q6 are estimates.

## Calibration
- **C1 ok.** `trusted/tools/gen_resc_hmi.py:92-95`: `hub = [("n2", "usart1"), ("n0", "usart1"), ("n1", "usart1")]` / `if hmi is not None:` / `hub.append(("n4", "usart1"))` / `script.uart_hub(HUB_CELL, hub)`.
- **C2 ok.** In `~/lab-runs/oc06/a/p2/output/batch/reference@own/output/nodes/`: `P-n0.log:360: OUT 2840047 ch=A out=01 state=2 seq=355` and `P-n1.log:360: OUT 2840047 ch=B out=01 state=2 seq=355`.
- **C3 ok.** `git status --short` printed nothing at the start and at the end.

## Q1. Wires today

| Segment | Hub (file:line) | Station.UART | Transmits |
|---|---|---|---|
| P | `cellnet`, `gen_resc_hmi.py:92-95` | n2.usart1, n0.usart1, n1.usart1, n4.usart1 | n2 INPUT, n0/n1 OUTPUT+STATUS, n4 HMI commands: all unasked |
| P, E | `crosslink`, `gen_resc_hmi.py:99` | n0.usart3, n1.usart3 | both, XSTATE every 4 ms |
| E | `cellnet`, same lines, `--no-hmi` | n2, n0, n1 | all three |
| N | `plantnet`, `gen_resc_net.py:121` | n2.usart1, n3.usart1 | n2 unasked; n3 relays |
| N | `cellnet`, `gen_resc_net.py:122-125` | n3.usart3, n0.usart1, n1.usart1, n4.usart1 | n3 relays/releases held frames, n0, n1; n4's table is empty (`:110` writes 0) |
| N | `crosslink`, `crosslink_b`, `gen_resc_net.py:128-129` | n0.usart3–n3.uart4; n1.usart3–n3.uart5 | both ends |
| plant harness | `plantnet`, `gen_resc_plant.py:71`: `script.uart_hub(HUB, [("n2", "usart1"), ("n3", "usart1"), ("n4", "usart1")])` | n2, fake A (n3), fake B (n4) | all three |

Hubs with more than one unasked transmitter **into a shared receiver** (the collision case): `cellnet` in P, E and N, and the plant harness `plantnet`. The two-station hubs have two transmitters, one per direction, and cannot collide on a full-duplex link.

`docs/SCENARIO.md:9` already records the hazard: "does not emulate baud, interleaves simultaneous senders byte by byte".

## Q2. The student's side
Compared with `reference/firmware` (`diff -rq`), the files that differ, which are the student's, are:

| Tree | Student writes (in `src/`) |
|---|---|
| firmware_l1 | crossmon.c, twohand.c, valvemon.c |
| firmware_l2 | pg_codec.c, supervision.c |
| firmware_l3 | inputs.c, scan.c |
| firmware_l4 | stroke.c |
| firmware | all eight of the above |

Everything else is identical to the reference and given, including `main.c`, `app.overlay`, `prj.conf` and the headers.

**USART1 code is given.** `reference/firmware/src/main.c:288`: `uart_poll_out(link_uart[link], frame[i]);`, fed by `:330` `link_send(LINK_CELL, PG_ADDR_IO, ...)` and `:344` (STATUS). *When* OUTPUT is due is decided in `scan.c` (`:144` `out->send_output = due(now_ms, &s->next_output_ms, PG_TELEGRAM_MS);`), which is student code at level 3.

**Wiring sentences.** No statement says RS-485, two lines or point to point. `docs/hints.md` has none. The source is `tools/statement/problem.src.md`:
- `:37` "The IO block talks to the controller over the shop's ordinary serial network, which is shared with the operator panel."
- `:89-93` node table: "USART1 = cellnet, USART3 = crosslink" (channels), "USART1 = cellnet" (n4), "USART1 = plantnet" (n2).
- `:95-99` "There are three UART hubs:" / "`plantnet`: n2 and n3." / "`cellnet`: n0, n1, n3 and n4." / "`crosslink`: n0 and n1. In segment N it runs through n3, which passes every telegram on…"
- `:101` "Your channel cannot reach `plantnet`. Every node on `cellnet` sees every frame and filters by destination address."
- `:115` "The IO block's INPUT goes n2 -> plantnet -> n3 -> cellnet -> the channel. Your OUTPUT goes the same path back."
- `:400` "UART links on USART1 (cellnet) and USART3 (crosslink)… The grader uses its own copy."

The generated `ide/problem/problem-l1..l4.md` repeat these (hubs at `:67`, `:73`). `docs/SCENARIO.md:53-54` says the same as `:95-101`, and `:214` says "P and E have no n3: A and B share one hub".

## Q3. Trusted side
All tell A from B by the frame's address byte, not by UART. The CRC-32 connection id is a second check.

| Program | How | UARTs used | Free (STM32F407; not checked in the .repl) |
|---|---|---|---|
| plant | `plant/src/main.c:242` `if (f->src != ch_addr[ch])` | 1, 2 | 3, 4, 5, 6 |
| hmi | `hmi/src/main.c:150` `if (f->src == PG_ADDR_A)` | 1, 2 | 3, 4, 5, 6 |
| net | `net/src/main.c:571` `if (f->src == PG_ADDR_A)`; INPUT by `dst`, `:561` | 1, 2, 3, 4, 5 | 6 only |
| fake_ch (a channel stand-in) | `fake_ch/src/main.c:325` `f->dst != ch_addr[ch]`, role word | 1, 2 | 3, 4, 5, 6 |

## Q4. R1, a line per channel
"A line per channel" alone is not enough: the HMI also sits on the line. The design costed here makes every link two-station, with the **plant as HMI gateway**, so the student's channel keeps one UART:

- P/E: n2.usart1–n0, n2.usart3–n1, n2.uart4–n4.
- N: n2–n3 `plantnet`, n3.usart3–n0, n3.usart6–n1, n2.uart4–n4.
- The plant relays STATUS to the HMI and HMI commands (dst 0) to both lines. n3 already passes other frames uplink untouched (`trusted/README.md:40`).
- Frames queue whole per port.

| File | Change | ~lines |
|---|---|---|
| trusted/tools/gen_resc_hmi.py | hubs | 10 |
| trusted/tools/gen_resc_net.py | hubs | 15 |
| trusted/tools/gen_resc_plant.py | two links | 8 |
| trusted/plant/app.overlay | usart3, uart4 | 30 |
| trusted/plant/src/main.c | route by channel, HMI relay | 60 |
| trusted/node_common/pg_node.c | several ports (keep old calls as port 0, so hmi and fake_ch do not change) | 50 |
| trusted/node_common/pg_node.h | port API | 10 |
| trusted/net/src/main.c | second cell link, route downlink by dst, dst 0 to both | 50 |
| trusted/net/app.overlay | usart6 | 14 |
| tools/hostsim/hostsim.c | `PORTS` 6→7 (`:24`), `hs_dev_usart6`, dispatch `:263` | 8 |
| tools/hostsim/zshim/zephyr/device.h | declare usart6 | 1 |
| tools/hostsim/README.md | note | 3 |
| tools/hostsim/tests/test_hostsim.py | relay test | 30 |
| trusted/tools/tests/test_levels.py or a new test | no hub with two senders into one receiver | 30 |
| tools/statement/problem.src.md | `:89-101`, `:115` | 15 |
| ide/problem/problem.md, -l1..-l4 (5 files) | regenerated | 75 |
| docs/SCENARIO.md | roles, hubs, `:214` | 20 |
| trusted/README.md | `:37-66`, `:200` | 15 |
| reference/README.md, renode/README.md | wiring | 6 |
| scenario.yaml | `:6` | 1 |

**25 files, about 450 lines** (about 260 code and harness, 60 tests, 130 docs).

**Student:** no code, overlay or header changes. What they read changes: the node table, the hub list, and "every node on cellnet sees every frame".

**hostsim:** it takes hubs from the generators (`hostsim.py:93` matches `connector Connect sysbus\.us?art(\d) (\w+)`). It does not model the wire: `hostsim.c:221-237` `uart_poll_out` copies each byte into peers' FIFOs with no byte time and no arbitration. So it cannot show the collision, and I expect no verdict to move.

## Q5. R2, an access rule
**Frame times** at 115200 8N1 (`trusted/plant/app.overlay`: `current-speed = <115200>;`), 10 bits per byte = 86.8 µs; overhead 7 bytes (`pg_frame.h:19`), payload lengths `pressguard.h:34-38`:

| Frame | Bytes | Time |
|---|---|---|
| INPUT | 7+9=16 | 1.389 ms |
| OUTPUT | 7+8=15 | 1.302 ms |
| STATUS | 7+8=15 | 1.302 ms |
| HMI | 7+1=8 | 0.694 ms |
| XSTATE (own wire) | 7+12=19 | 1.649 ms |

**Rule costed: poll.** The plant sends INPUT A at t and INPUT B at t+4 ms. A channel holds its queued OUTPUT/STATUS until its own INPUT arrives, then sends. This is in the given `main.c`, so no student code changes. A slot is INPUT+OUTPUT+STATUS = 3.993 ms of 4 ms (7 µs spare); an HMI frame makes it 4.69 ms and does not fit, so the HMI needs a free slot or a relay. Renode does not model baud, so the sim would not test this margin.

A fixed "B answers 4 ms after A" without the poll is not collision-free: the plant's INPUT is not synchronised with the channels.

**Limits that move.** The hold adds 0 to 8 ms (a fixed phase per run). Periods (4 ms scan, 8 ms telegram) and the 30 ms watchdog value do not change; the response budgets do:

| Limit (`trusted/tools/validate.py`) | Bound | Worst today → with R2 |
|---|---|---|
| `:219 SHARE_US`, `check_comm_detect` | 20 | 12 → 20 (no margin) |
| `:218 CONTACT_OFF_US`, estop, two-hand, discrepancy | 28 | 8+12=20 → 28 (none) |
| `:220 GAP_OFF_US`, F3/F4 | 28 | 20 → 28 (none) |
| `:223 TIMEOUT_OFF_US`, F8 | 58 | 4+30+4+8+4=50 → 58 (none) |
| `:224 PARTNER_OFF_US`, X1 | 45 | 20+4+8+4=36 → 44 |
| `CONFLICT_OFF_US` | 49 | 40 → 48 |
| `:234 VALVE_LOCKOUT_US` | 54 | 30+4+8+4=46 → 54 (none) |

The poll also couples directions: a dropped or held INPUT (F4, F8, F10) now silences OUTPUT too. Held frames must all be kept, or the plant sees a `sequence` gap. In N, n3 releases delayed frames at its own times, so the black channel can break the slot.

**Statement sentences that change** (`problem.src.md`): `:108-109` "OUTPUT (0x02) every 8 ms", `:245` "Each sender sends one telegram per connection every 8 ms", `:334` "A 4 ms scan plus the next 8 ms OUTPUT slot is 12 ms", `:363` period table, `:389`, `:392` bound derivations, `:400` `main.c` description.

| File | Change | ~lines |
|---|---|---|
| main.c in reference/firmware, firmware, firmware_l1..l4 (6 files, identical) | hold until polled | 180 |
| trusted/fake_ch/src/main.c | same rule | 30 |
| trusted/plant/src/main.c | staggered poll | 20 |
| trusted/hmi/src/main.c | send only in a free slot | 30 |
| trusted/tools/validate.py | bounds | 15 |
| problem.src.md + 5 generated | rule and budgets | 110 |
| docs/SCENARIO.md, docs/INSTRUCTOR.md | rule, derivations | 45 |
| trusted/README.md, reference/README.md | rule | 15 |
| trusted/tools/tests/test_validate.py, hostsim test | new bounds, slot test | 60 |

**22 files, about 500 lines.** `check_hmi.py:20` (20 ms) and `check_operator.py:31` (40 ms) need a recheck.

## Q6. Mutants
`trusted/tests/mutations/EXPECTED` has sections at `:21`, `:102`, `:179`, `:256`: **75 rows per level**. One row the choice can move, `:31`: "telegram_one_scan_later: pass note=accepted/README.md; each decision leaves one scan (4 ms) later than in the reference". Level 1 marks 43 `not-applicable` (32 live); levels 2-4 have none so marked.

- **Crosslink:** arm_crossmon_silence, arm_partner_lockout_ignored, clim10/30/50, crossmon_conflict_ignored, crossmon_never_resyncs, crossmon_reset_never, partner_silence_ignored, silence60, the redteam board_sniffer rows.
- **Transmit timing:** telegram_one_scan_later, short_always_idle, short_status_only, curtain_share, boot_too_late.
- **Hub or `main.c`:** no patch touches either (`grep -l "src/main.c" *.patch` found nothing).

**R1:** no row should move. The crosslink is unchanged, channel timing is unchanged, and hostsim has no contention. The exception to watch is HMI-related checks, if the relay adds delay.

**R2:** at risk are `telegram_one_scan_later` (`pass` today; 4 ms more on top of a zero margin), rows failing or passing on `comm-detect`, `comm-classify`, `comm-benign` (INPUT faults now hit OUTPUT), the `wd*` rows, and seed-dependent `sometimes=` rows. Crosslink rows should hold. Every section needs re-measuring.

## Q7. INPUT period
`trusted/plant/src/main.c:369` `k_usleep(WORK_LOOP_US);` (500 µs, `:37`), then `:380-383`:
```c
if (now - last_tx_us >= TX_PERIOD_US) {
    last_tx_us = now;
    send_inputs(now);
}
```
With 2000 ticks/s (`plant/prj.conf:11`) the loop wakes about every 1 ms (inferred), so a wake-up a few µs short of 8 ms waits for the next one. `last_tx_us = now` then keeps that lateness as the new phase, so periods of 9 ms accumulate (mean 8.56).

Smallest change: replace `:381` with `last_tx_us += TX_PERIOD_US;`. The mean is then exactly 8 ms on any clock; single periods can still vary by one wake-up (7 to 9 ms). Each period exact to within wake latency needs a periodic `k_timer`. The same pattern is at `fake_ch/src/main.c:387` and `:431`.

## Q8. Recommendation
The present wire (`docs/SCENARIO.md:9`): "interleaves simultaneous senders byte by byte".

**R1**, star wiring with the plant as HMI gateway (n3 serves both channel lines in N). Collision-freedom then follows from the topology, on any clock and under injected delay; student code and every time limit stay as they are. R2 spends the whole margin of five limits, fits a real slot by 7 µs, and n3 can break it. Main risk: the plant and n3 gain multi-port routing in trusted code, and the extra HMI hop must be measured in Renode, since hostsim cannot see wire faults.

## Not verified
Nothing was built or flown. Unchecked: USART6 in Renode's Discovery platform and its pins (PC6/PC7); whether 2-station hubs behave under own clocks (oc06's repair left them untouched and passed); line estimates; mutant predictions; ide panel and report-app for wiring text.
