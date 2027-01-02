# StreamGate: the trusted side (build step 2)

Two `stm32f746g_disco` boards on one Renode switch, fixed link, quantum 100 us, tick 2000 Hz. Board S (10.0.0.2) runs
the participant's firmware, board P (10.0.0.1) is ours. Only the capture and P's log are judged.

## Pieces

| File | What it does |
|---|---|
| [`gen_plan.py`](../trusted/tools/gen_plan.py) | writes P's plan text from `gate.draw`; `--stall-us` replaces the drawn stall |
| [`bench/src/main.c`](../trusted/bench/src/main.c) | P: sends what the plan says, reads, logs through a queue; `END` carries dropped lines and receive-pool peaks |
| [`capture.py`](../trusted/renode/capture.py) | every frame on the switch with Renode's time, the sending machine (`s` or `p`), `STAMP` lines, `END`; the sender is the switch's `args[1]` interface compared with the machines' `sysbus.ethernet` (MAC fallback) |
| [`gen_resc.py`](../trusted/tools/gen_resc.py) | the run's script: reset macro, ten 100 us-quantum slices with pace marks counting `s` alone and busy limit 0.6, capture end and labkit end marker; paths relative to the staged `trusted/` harness |
| [`judge.py`](../trusted/tools/judge.py) | new capture format only; sender decides directions, never the IP/MAC address in the frame; both logs to `gate.evaluate`'s entries; host model's verdict beside it; section 9's numbers; S offline (no IPv4 frame or ARP reply) substitutes the plan's sensor events when P logged the plan's SENSOR lines, so a dead network is FAIL of the run checks, not void |
| [`grade.py`](../trusted/tools/grade.py) | one graded run, exit 0 pass, 1 fail, 3 void: G1 three files into `given/`, G2 Sandbox build and host suite, manifest check, seed draw, plan, `run_renode`, `completion.judge`, own FAIL rules, `checks`; G6 environment and G7 `results.json`/outputs (`frames.txt.gz` when over 5 MB) |
| [`stage.sh`](../trusted/tools/stage.sh), [`run_cluster.sh`](../trusted/tools/run_cluster.sh) | a pod's tree with `reference/` and `levels/`, plans by `level:seed` or `--level N --seeds A-B`; `given/` copy without the participant's three files and `tests/`; build and fly inside the pod (`smoke`, `stub`, `ref1`, `ref2`, `start1`, `start2`) |
| [`model/gate.py`](../trusted/model/gate.py) | byte copy of the hub's host model |
| [`smoke/`](../trusted/smoke/smoke) | a server for smoke runs, the accepted designs and wrong rows by `-D` switch (list at the top of `server.c`). Not the course reference. Its send time-out needs `CONFIG_NET_CONTEXT_SNDTIMEO=y`, which `firmware/prj.conf` sets. `SG_NET_LATE_MS`, `SG_PACED_FLOOD` and `SG_RAW_BAD` try to void their own run |
| [`native/driver.c`](../trusted/native/driver.c), [`native/suite.py`](../trusted/native/suite.py) | the host suite's producer and its cases: the driver includes `design.c` (the participant's `sg_pure.c`, or a file of `tests/data/pure/` with its structs on top) and returns only raw values with guard bytes around every state struct; expected values come from `gate.py` and stay in `suite.py`; about 905 cases a draw, 11 rows at most |
| [`tools/checks.py`](../trusted/tools/checks.py) | the check table in SPEC section 5's reading order and the thin `rows`/`record` wrapper around `judge.judge` |
| [`../tests/typed_lines.py`](../tests/typed_lines.py), [`../tests/flown_margins.py`](../tests/flown_margins.py) | typed lines of a reference; margins of flown runs. Not staged: no run reads them ([REFERENCE.md](REFERENCE.md)) |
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
# or: stage.sh DIR --level 1 --seeds 1-8; an upload holds about 700 KB, so make 40 seeds' plans in the pod
# course references and starters instead of the smoke: 'r1:l1s1:ref1:200' 'r2:l2s1:ref2:200' 's1:l1s1:start1:200'
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.17.0 --firmware ~/lab-scratch/STAGE \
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

## The grader (step 2, second half)

`grade.py` runs from the staged tree or an image's `/workspace/harness`. It takes `SG_FIRMWARE`, `SG_OUT`,
`SG_WORK`, `SG_LEVEL` (or `level/LEVEL`, default 1), `SG_SEED`, `SG_RUN_ANYWAY=1`, `SG_WALL_LIMIT_S`,
`SG_CPU_BUDGET_S` and `SG_BENCH_ELF` (P's ELF, built once in the pod, `chmod 600`, readable by root alone). For now
the wall limit is 600 s and there is no processor budget unless `SG_CPU_BUDGET_S` is set; step 4 measures both.
The participant's three files (`src/sg_pure.c`, `src/sg_pure.h`, `src/server.c`) must be regular files of at most
256 KiB (no link, directory or missing file: `build` fails naming it). The build is `given/` plus those three; files
beside them are reported as `; not used: ...`, no `-D` argument is given, and the Sandbox gets a writable XDG cache.
Build and host suite run in labkit's `Sandbox` as a fresh unprivileged uid with its own network (`sandbox: participant
code runs as uid N, own network: True`; in sg07 the uids were 33635, 33636, 33966, 34287, 34619 and 34677, one per
pod). A red host suite ends with exit 1 unless `SG_RUN_ANYWAY=1` (matrix only; `results.json` records that).
Outputs: `results.json`, `report.html`, `frames.txt` (or `frames.txt.gz` when the capture is over 5 MB), `p.log`,
`s.log`, `plan.txt`, `run.resc`, `renode.log`, `build.log`, `host_tests.log`; `results.json` names
`evidence_files: ["frames.txt", "p.log"]` and copies seed, END, processor and wall seconds and the per-slice processor
and busy numbers into `run`.

Completion order: `labkit.completion.judge` is asked first (planned length = plan end + `TAIL_US`, ten slices, pace
marks count `s` alone, busy limit 0.6). Then our FAIL rules run before any void rule over the logs: a 1-byte UDP
datagram to port 9 (`PacketConstraintException`/`WakeOnLanPacket`) and the flood rule. A flood is more than 1000
frames from `s` in any 100 ms; the sentence is `your board sent N frames in 100 ms, the limit is 1000` (with the
window). The largest accepted-design burst in the flown sg04/sg05/sg06 logs is 83 frames/100 ms (`queue64-l2s2`;
`queue64-l2s1` 77; L1 accepted maximum 13; level 2 references 34). 1000 is ten times 83, proposed for the statement.

Two causes of void logs are laid to the firmware as well (the first flown in `sg08-p6`, the second with unit tests
only, not flown yet): S's network
first answers after P's start at 0.5 s (P's first datagrams and connects are then late or lost), and more than 200 frames
from `s` in 100 ms beside a void log. Both fail `run-completes` with the numbers; `run.logs_void` keeps the judge's reason.

## What S can do to the evidence (sg07, `P11`)

| G5 | before (old judge) | after |
|---|---|---|
| a. 1-byte UDP to port 9 | Renode `PacketConstraintException`, old judge void (`capture was cut before the plan's end`) | FAIL `run-completes`, sentence names `1-byte UDP datagram to port 9` and `WakeOnLanPacket` (`P11a`, 3/20) |
| b. flood | P drops/`drops=3` or actions late -> void; cut capture -> void | FAIL `run-completes` with the flood sentence before the void rules (`P11b_l1`/`l2`: 4205 frames, 3/20 and 3/32; burst 4169, 3/20) |
| c. S repeats sensor frames with P's address | void `sensor frames on the switch: 0 of the plan's missing, 12 extra` | ignored from `s`; `P11c_queue` passes 20/20 with 12 real spoof frames from `s` |
| d. S never answers ARP | void `sensor frames on the switch: 477 of the plan's missing, 0 extra` | FAIL run checks (`framing,selection,complete,bad-records,latency,reconnect`, 4/20); sensor lines stand when P logged the plan's SENSOR lines (a prefix is enough) |
| e. S resets/closes each connection | FAIL same run checks | FAIL same run checks (`P11e`, 4/20) |
| f. frame under 60 or over 1514 bytes | switch checks no length | the switch forwards the frame unchanged: no padding, no drop, no length check (it sends short frames short and forwards long ones whole; destination all other ports if the destination MAC is unknown) |

## Known

A 1-byte UDP datagram to port 9 ends Renode (`PacketConstraintException ... WakeOnLanPacket`, `sg04-p1`). The
grader now reports that as the firmware's doing: FAIL `run-completes`, not void.
