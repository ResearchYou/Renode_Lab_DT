# SkyPatch: design

Three weather stations update themselves over one shared radio while the power goes away and somebody else sends
frames. The participant writes the update agent of the stations. The statement (`ide/problem/problem.md`) has the rules;
docs/INSTRUCTOR.md has evidence, limits and cost; docs/MUTANTS.md has mutants, attacks and other designs.

```mermaid
flowchart LR
  n0["n0 station 1"] --- r(("radio"))
  n1["n1 station 2"] --- r
  n2["n2 station 3"] --- r
  r --- n3["n3 gateway"]
  r --- n4["n4 attacker"]
  w["witness, inside Renode"] -. "reads flash, cuts power" .-> n0 & n1 & n2
```

| Path | What |
|---|---|
| `firmware`, `reference/firmware` | starter and reference of level 1: one file, `src/ota_agent.c` |
| `trusted/station` | the given bootloader and application |
| `trusted/gateway`, `trusted/raider` | n3 and n4; `trusted/common` has frames, header, journal and the table of draws |
| `trusted/tools/build_images.sh` | image build: signing keys of this image, bootloader, gateway, attacker, station template |
| `trusted/tools/gen_resc.py`, `sp_witness.py` | what is drawn and the Renode script; the witness |
| `trusted/harness/grade.py`, `check_skypatch.py` | a graded run; the verdicts from trusted logs |
| `trusted/mutations`, `redteam`, `accepted` | patches against the reference; `trusted/mutations/EXPECTED` has a row for each |
| `trusted/later` | mutants of the bootloader and of the health check, for levels 2 and 3 |

## The winter

| When | What |
|---|---|
| from 1 s, every 4 s | v2 for slot B offered to every station that does not run it |
| GET number 5 to 20 of each station | gets no answer |
| 12 s | station C is offered v2 for slot A, from which it runs |
| 35 to 85 % of A's download | power cut A |
| first GET of B | the attacker answers with the forged image, before the gateway |
| 2 to 30 ms after C's RESULT code 0 | power cut C (a reset is due 50 ms after the frame) |
| 0 to 500 ms after B's first HELLO as v2 | power cut B |
| after RESULT code 0 | no STATUS? for A for 9 s, for C for 25 s: C's first trial times out at 20 s |
| 60 s, once B has confirmed v2 | B is offered a second v2 that resets itself after 3 s |
| all three have confirmed v2 | v0 to all; then the cut image to C; then v1 to all. v0 and v1 are offered again every 2 s to each station that has not answered code 2: one on trial of the crashing v2 may answer code 3 or nothing (rule 1) |

Stations, ids and moments come from the seed (`gen_resc.draw`), which is drawn after the build.

## Choices

- **The witness, not the station, says what a station did.** `sp_witness.py` runs inside Renode: hooks on the reset
  handlers of the slots' images, on the given `ota_verify_mem` and on the flash controller's command register, and reads
  of the journal at every GET, RESULT and CONFIRMED. The station's console is read by no check. Those reads happen on the
  gateway's thread while the stations run, so another machine's memory is read word by word: `ReadBytes` pauses the machine
  it reads, and with it two equal runs left different evidence.
- **A busy gateway is late.** It processes a GET up to tens of milliseconds after the attacker has answered it, and the
  witness stamps its lines then. So a verification is due after the first DATA frame that carried the last byte (of the
  gateway or the attacker), and a slot counts as erased if it was erased since the station's previous transfer ended.
- **A power cut takes all RAM.** The platform file of Renode gives this chip 256 KB of SRAM and an external bank and two ROM banks
  the board lacks. A cut fills the 256 KB and the CCM; the three banks are unregistered.
- **The cut image is whole except for its last 4 bytes, which are 0xFF.** In erased flash its hash and signature are
  right, so only the comparison of the two sizes shows it.
- **Prebuilt nodes, not a cache.** Gateway and attacker come from `labkit.prebuilt`, which compares their sources with the ones
  they were built from. The station is a build directory in a tar file; a run compiles one file and links three times.

## Levels 2 and 3 (designed, not built)

The one participant tree of the older version had the bootloader, the journal, the health check and the agent, about
1,500 lines. Each level opens one of them; the others are given.

| Level | File | Lines (estimate) | What the winter still needs |
|---|---|---:|---|
| 2 | `boot_select.c`: which slot, trial attempts, rollback, verification before the jump | 175 | a slot whose bytes change between RESULT code 0 and the reset, so that the bootloader's own verification matters |
| 3 | `boot_state.c`: append, newest valid record, two pages | 165 | a cut in the middle of a record |

`trusted/later` has nine mutants for them. `no_verify` cannot be seen at level 1, where the application verifies the
same bytes a moment earlier. `rollback_silent` left out a line on the console; the console is no evidence any more, so
that mutant is equivalent and was dropped from the count.
