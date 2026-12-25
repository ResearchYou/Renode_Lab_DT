# VanGate: design

The participant writes the firmware of a van's central gateway (n2) between a powertrain bus and a body bus. The
statement (`ide/problem/`) has the story, the message catalogue and the rules; docs/INSTRUCTOR.md has levels, evidence and margins;
docs/MUTANTS.md has the mutants. This page says how the parts fit.

```mermaid
flowchart LR
  n0["n0 VCU"] --- pt(("pt"))
  n1["n1 BMS, brakes"] --- pt
  pt --- n2["n2 gateway"]
  n2 --- body(("body"))
  body --- n3["n3 doors"]
  body --- n4["n4 dongle, tester"]
```

| Path | What |
|---|---|
| `firmware`, `firmware-l2`, `firmware-l3`, `reference/firmware` | starters and references: each is the reference of the level before |
| `trusted/node` | one Zephyr application for n0, n1, n3, n4; `src/shift.c` draws the shift from the seed |
| `trusted/renode/LabSTMCAN.cs` | bxCAN model; `TransmitLog` writes every frame a controller sends |
| `trusted/harness/grade.py`, `lab_results.py` | a graded run; the table of checks |
| `trusted/tools/gen_resc.py`, `check_gw.py` | the Renode script; the verdicts from the logs |
| `trusted/native` | host suite: `driver.c` calls the participant's functions, `suite.py` has cases and expected values |
| `trusted/twin` | a shift on the host without Renode; the mutant table; packs for `lab batch` |
| `trusted/mutations`, `redteam` | mutants with EXPECTED; three attacks |

## Faults of the shift

Starts are drawn within the ranges; `check_gw.py` reads the windows from the nodes' `FAULT` lines.

| Id | Start (s) | What |
|---|---|---|
| F9 | 3.0–3.5 | 40 ms without `0x101`, then good and bad CRC in turn, 1 km/h off |
| F10 | 3.8–4.1 | pairs of `0x101` 10 ms apart, then a gap of 37 ms |
| F1 | 6.0–6.3 | 200 ms without `0x101` |
| F2 | 9.0–9.24 | 6 bad CRC, then 8 repeated counters, +40 km/h |
| F12 | 9.6–9.8 | `0x110`: 2 bad CRC, 3 with DLC 7 |
| F11a, F11b | 10.5–10.7, 11.0–11.2 | counter steps of 2 (good) and of 3 with +40 km/h (bad) |
| F3 | 12.0–12.4 to 14.0 | the dongle sends `0x101` and `0x130` on the body bus every 1 ms |
| tester | 14.5 | the requests of the level; the last at about 28 s |
| F6 | 20.0–20.2 | `BrakeFault` for 1.5 s; the frame before it jumps by 3 |
| F13 | 100 ms after F6 | `0x130` with DLC 7 and a CRC that fits a zero in the missing byte |
| F7 | 22.0–22.4 | `0x1A0` with a bad CRC and 3 % charge |
| F8 | 23.0–23.3 | `0x130` with a repeated counter and `BrakeFault` |
| F14 | 27.1–27.3 | 600 ms with 450 to 650 km/h, charge 127.5 %, and 180 to 320 kW, first positive, then negative |
| – | 24, 25, 26 | power of -(k + 0.5) kW; charge 10.0 %; charge 9.5 % and -180 A |

From level 2 the tester also reads `D002` (115 pattern bytes, 16 consecutive frames) with flow status WAIT first and then
an STmin of 700 to 900 µs, and answers one first frame with OVERFLOW and listens for 60 ms. Both come in every shift.

## Choices

- **Exact comparison.** Virtual time is exact and the rules define every bit, so `0x300` has tolerance 0; near a change both
  neighbouring states are accepted (1.2 ms band).
- **The truth is replayed, not known.** `check_gw.py` applies R1 to R3 to the frames that n0 and n1 received.
- **The key constant is per image** and reaches the participant's build as `gw_seedkey_const.h`; the tester uses the same header.
