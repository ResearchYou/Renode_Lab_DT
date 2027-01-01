# ColdGate: the trusted side

Build step 1 of the design (hub, `factory/plans/modbus-gateway/SPEC.md`). There is no reference,
validator or statement yet. [`cg_plan.py`](../trusted/model/cg_plan.py) draws one run from a seed;
[`node/client`](../trusted/node/client/src/main.c) and [`node/device`](../trusted/node/device/src/main.c)
play it; [`smoke/gw`](../trusted/smoke/gw/src/main.c) drives them and is **not** a solution.

## Run one seed

In the base image (`zephyr4.4.1-renode1.16.1-kit1.10.0`), tree at `/work`:

    bash trusted/tools/run_cluster.sh "1" 2          # seeds, level, [gateway app]

It builds the three images once, writes pages and script ([`gen_resc.py`](../trusted/tools/gen_resc.py)),
runs Renode and counts the logs ([`check_smoke.py`](../trusted/tools/check_smoke.py)). From the laptop:
`lab run ... --firmware trusted --firmware-path /work/trusted --collect /workspace/output`.
A seed given twice is run twice and compared. Keep symbols in prebuilt ELFs (`--strip-debug`).
Host tests: `PYTHONPATH=<hub>/factory/kit python -m pytest -q tests`.

## Plan page

Loaded into flash at `0x080C0000` before the first instruction. Little endian; header
`magic "CGP1", version 1, role (1 scada, 2 panel, 3 fridge, 4 rack), payload length, CRC-32`. A node
that does not like it prints `PLANERR <why>` and stops. Fields: structs in
[`cg_page.h`](../trusted/node/include/cg_page.h), written by [`plan_page.py`](../trusted/tools/plan_page.py).
A client's page holds its MAC, IP and operations (connect, send with cuts and pause, abort, expect
close) with the raw bytes; a device's holds its unit, table bases and one rule per request (action,
delay, cut offsets), matched by unit and PDU (length and CRC-32).

## Log lines

Every line starts with the node's time in us. The last line of each trusted node is `<t> END <node>`.

| Log | Lines |
|---|---|
| `scada.log`, `panel.log` | `BOOT`, `NET mac= set_rc=`, `CONNECTED`/`CONNFAIL conn= attempt= took=`, `TX n= adus= ev= conn= part= sent= errno= hex=`, `RX n= ev= conn= again= len= hex=`, `NORESP n= ev=`, `QUIET n= ev= rx_bytes=` (broadcast), `CLOSE`, `EOF`, `CLOSED_BY_SERVER`, `NOCLOSE`, `STAT`, `END` |
| `fridge.log`, `rack.log` | `BOOT unit=`, `RX end= gap= silence= n= hex=` (every frame heard), `REQ txn= rule= unit= fc= off= silence= act= delay=`, `COIL addr= val= was=`, `TX end= gap= txn= rule= act= parts= cut= n= hex=`, `NOREPLY`, `DROPPED reason=`, `STAT`, `END` |
| `frames.txt` | `<master us> len=<bytes> <frame in hex>`, every frame that entered the switch |

A frame's time is that of its first byte, `end` its last, `gap` the largest pause inside, `silence`
the time since the previous frame heard or sent. A frame ends after 1750 us of silence. `n` and
`rule` are the plan's request numbers; `gw.log` is the gateway's console and is not evidence.

## The numbers of SPEC section 4, as fixed

Level 1 ends at 32 s and is the start of level 2 (60 s). Requests per client and times:

| t (s) | What is fixed here | Differs from the spec |
|---|---|---|
| 0.1 to 0.2 | `scada` connects (100 ms + offset 0 to 100), `panel` 0.2 to 0.6 s later | |
| to 8 | each client 13 mixed and 3 split requests (2 or 3 segments, pauses 5 to 50 ms, at least one split inside the header per client); one client also the door pulse (write on, read, write off) of a coil that starts off | counts chosen |
| 8 to 10 | 4 twin pairs at 8.0, 8.5, 9.0, 9.5, function 03 or 04 | count chosen; registers only |
| 10 to 14 | each client one exception 01, one 02, 6 normal requests | |
| 14 to 22 | a fault every 950 ms from 14.2, clients in turn: 3 silent, 2 absent, 3 slow (130 to 150 ms); both poll in between | |
| 22 to 28 | each client one each of bad CRC, truncated, wrong address, wrong function, each followed by a read: **8 broken replies** | spec text can be read as 4 |
| 28 to 32 | 40 per client, no think time, **reply delay 5 to 15 ms** | 5 to 150 ms: 80 exchanges would take about 6 s |
| 32 to 36 | late replies at 32.2 and 34.1 (600 ms, dropped if the bus was not quiet), same request again 1.2 s later, function 03 or 04 | registers only: a stale coil read looks like a fresh one | |
| 36 to 42 | 3 stalls, one after the other, 1 to 3 s each, **sum at most 5.2 s**; the other client polls every 250 ms | the sum: three of 3 s do not fit |
| 42 to 47 | pipelines of 4 at 42.2 and 43.7, of 8 at 45.2, reply delay 20 to 40 ms, half of each pipeline long writes (0F, 10); the other client's request 10 to 60 ms in | delays narrowed |
| 47 to 50 | broadcasts (0F, 8 to 15 coils) at 47.1 and 47.9, the other client reads the written coils back 2 ms later; reserved ids at 48.8 and 49.3 | |
| 50 to 58 | every 900 ms from 50.2, `panel`: 4 closes with half a request, 2 with one on the bus (delay 100 to 150 ms), 2 clean; then one read on the new connection; `scada` polls | |
| 58 to 60 | protocol id 1 with a good request in the same segment at 58.0 and 58.15; length 300 at 58.4, length 1 at 59.1, each followed by a reconnect and a read | |

Elsewhere: think time 50 to 250 ms (20 ms while polling a fault window); reply delay 5 to 150 ms
unless said above; client response timeout 1000 ms (pipelines 2000, broadcast listen 300, close 500);
connect timeout 500 ms. A third of the normal and slow replies is sent in 2 or 3 parts, one kernel
tick (500 us) apart.

Other choices the spec does not make, or makes differently:

- **Both devices answer all of 01 to 06, 0F and 10** (section 2 gives each unit its own tables, but the
  twin window needs one function on both and broadcasts move coils on both). Tables of 256 entries at
  drawn bases; the coil base is the same on both.
- Coils keep what was written. Every other value read is `data_word(seed, unit, address, transaction)`.
- A request is found also when other bytes ran into it without 1750 us of silence (`off=` in `REQ`).

## Measured with the smoke gateway (node `k8s-worker1`, 1 CPU)

- `cg01-l1-c` (level 1, seeds 1, 2, 3, 1) and `cg01-l2-c` (level 2, seeds 1, 2, 1): every planned
  event is in the logs; the two runs of seed 1 are equal under `cmp` (four logs, `gw.log`,
  `frames.txt`). Without an answer, as the smoke gateway has no time-out reply: silent, absent,
  reserved and the first late request. It forgets a request after 400 ms.
- Pauses inside cut replies: 400 to 500 us at the gateway (nominal 500, bytes move in 100 us quanta).
- Twin pairs: both clients send on the same tick (largest difference 0 us).
- Level 2 Renode: 136 to 147 s wall and processor in `cg01-l2-c` (130 to 135 in `cg01-l2-a`, `-b`),
  peak 0.68 GiB; the pod with three builds 0.89 GiB (up to 1.0 GiB in `cg01-l2-a`).
- Both levels: each client ELF got its MAC from the page before the interface came up (`set_rc=0`).
