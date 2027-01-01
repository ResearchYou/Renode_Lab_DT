# StreamGate: the trusted side (build steps 1 and 2)

Two `stm32f746g_disco` boards on one Renode switch, fixed link, quantum 100 us, tick 2000 Hz. Board S (10.0.0.2) runs
the participant's firmware, board P (10.0.0.1) is ours. Only the capture and P's log are judged.

## Pieces

| File | What it does |
|---|---|
| [`gen_plan.py`](../trusted/tools/gen_plan.py) | writes P's plan text from `gate.draw`; `--stall-us` replaces the drawn stall |
| [`bench/src/main.c`](../trusted/bench/src/main.c) | P: sends what the plan says, reads, logs through a queue; `END` carries dropped lines and receive-pool peaks |
| [`capture.py`](../trusted/renode/capture.py) | every frame on the switch with Renode's time, `STAMP` lines, `END` |
| [`gen_resc.py`](../trusted/tools/gen_resc.py) | the run's script; reset macro with the image's start address read from the ELF (0x08000000 here) |
| [`judge.py`](../trusted/tools/judge.py) | both logs to `gate.evaluate`'s entries; the host model's verdict beside it; section 9's numbers |
| [`stage.sh`](../trusted/tools/stage.sh), [`run_cluster.sh`](../trusted/tools/run_cluster.sh) | a pod's tree; build and fly inside the pod |
| [`model/gate.py`](../trusted/model/gate.py) | byte copy of the hub's host model |
| [`smoke/`](../trusted/smoke/smoke) | a server for smoke runs, the accepted designs and wrong rows by `-D` switch (list at the top of `server.c`). Not the course reference. Its send time-out needs `CONFIG_NET_CONTEXT_SNDTIMEO=y`, which `firmware/prj.conf` sets |
| [`native/driver.c`](../trusted/native/driver.c), [`native/suite.py`](../trusted/native/suite.py) | the host suite's producer and its cases: the driver includes `design.c` (the participant's `sg_pure.c`, or a file of `tests/data/pure/` with its structs on top) and returns only raw values with guard bytes around every state struct; expected values come from `gate.py` and stay in `suite.py`; about 905 cases a draw, 11 rows at most |
| [`tools/checks.py`](../trusted/tools/checks.py) | the check table in SPEC section 5's reading order and the thin `rows`/`record` wrapper around `judge.judge` |
| [`firmware/tests/`](../firmware/tests) | the participant's sample host suite: `run.sh [FILE.c]`, 24 known answers, the starter fails 12 of 24 |

The participant's files are `firmware/src/{sg_pure.c,sg_pure.h,server.c}` (stubs); `include/sg.h` and `src/main.c` are
given. No seed or plan address is in `firmware/`. Step 2 settled the interface: `sg_pure.c` and `sg_pure.h` are plain
C11 (no Zephyr header; `sg.h` gives the `sg_get/put_be*` inline helpers), all three states are zero bytes empty, the
parser returns HELLO/PING frames (`struct sg_frame { uint8_t type, mask; }`), the filter answers true when the record
was seen before, the queue depth is 16 to 64 and `sg_serve` replaced `sg_loop_or_threads`. The host suite expects the
participant's `firmware/src/sg_pure.c` as the translation unit `design.c`; the smoke is `trusted/smoke/smoke/*.c`.

## Rules the judge applies

- The plan file must be `gate.draw`'s for its level and seed. Every planned sensor frame is on the switch byte for byte,
  once; P's actions are within 5 ms of the plan; the capture and P's log reach the plan's end; the log queue dropped
  nothing. Otherwise the run is void.
- TCP payload is put together per connection by sequence number; each byte keeps the time it first crossed the switch.
- `gate.evaluate` gets the sensor and connect times of the switch ([`SPEC-DELTA-sg04.md`](SPEC-DELTA-sg04.md) 4).
- A client sends its first HELLO 60 to 150 ms after it connects; a HELLO at a glued time is sent once, in the
  PING+HELLO segment.

## Run

```sh
trusted/tools/stage.sh ~/lab-scratch/STAGE 1:1 2:1 2:1:12000000          # level:seed[:stall_us]
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.13.0 --firmware ~/lab-scratch/STAGE \
  --firmware-path /work --cpu 1 --mem 2Gi --collect /workspace/output --id ID --out OUT \
  --cmd "cd /work && bash trusted/tools/run_cluster.sh \
         'ref:l1s1:smoke:400' 'threads:l1s1:smoke+SG_THREADS+SG_SEND_TIMEO_MS=20:400' \
         'ref2:l2s1:smoke:400' 'threads2:l2s1:smoke+SG_THREADS+SG_SEND_TIMEO_MS=20:400'"
trusted/tools/judge.py OUT/output/output/ref OUT/output/output/threads=thread_block \
  OUT/output/output/ref2 OUT/output/output/threads2=thread_block
python3 -B -m pytest -q -p no:cacheprovider tests
```

## Measured (seeds 1 to 3 of both levels and seed 1 with a 12 s stall, `sg04-p6`)

- Reference: worst sensor frame to last DATA byte on the switch 100 us (level 1), 181 to 226 us (level 2).
- One run: 14 s processor and wall (level 1), 21 to 23 s (level 2); Renode peak 593 to 639 MiB.
- P's receive pool peak 91 of 256 packets, 88 of 512 buffers (level 2); the 12 s stall needs no more.
- One frame to P is dropped by the Ethernet model's descriptor ring in most level 2 runs (`p/ethernet: DROPPING`) when
  S refills the slow client; TCP sends it again within a millisecond (`sg04-p3`, stall run: 0.4 ms). The capture has
  the first crossing.
- Two flights of one build give the same capture and P log, byte for byte (`cmp`, both levels).

## Known

A 1-byte UDP datagram to port 9 ends Renode (`PacketConstraintException ... WakeOnLanPacket`, `sg04-p1`). A
participant's firmware can do that; the harness must report it as the firmware's doing, not crash into void.
