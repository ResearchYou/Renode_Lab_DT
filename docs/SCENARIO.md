# GhostTag Apocalypse: scenario design

## Story

The phones are dead, GPS is jammed, and the cloud is gone. Battery-powered
nRF52840 rescue tags must remain findable through sparse BLE rescue gateways
without exposing a permanent radio identity. Power is unstable, attackers replay
captured packets, and every flash write or page erase consumes scarce energy.

The participant implements the tag protocol in `firmware/ghost_protocol.c`
only. The application, public header, gateway firmware, Renode scenario,
protocol suites, and validator are fixed contracts. A complete reference
implementation lives in `reference/firmware/ghost_protocol.c` for grading and
is not part of the participant image.

The learning target is verifiable privacy and crash-safe state under an energy
budget: no stable device ID on air, a keyed identity that changes every epoch,
authenticated packets, rejection of unauthorized and replayed traffic, a
persistent key ratchet that never reuses an epoch after a forced reset, and a
two-page journal whose writes and erases stay within budget.

## Topology

A normal run starts 6 authorized tags, 3 observer gateways, 1 unregistered
clone, and 1 replay attacker. The generated Renode script uses a position-aware
BLE medium with 92 m range, a 10 us global quantum, and deterministic seed
`0x106000 + (sector % seed_variants)`.

```mermaid
flowchart LR
    subgraph Air["BLE medium (92 m range)"]
        T1["tag-1 (authorized, reset at t=3)"]
        T2["tag-2..tag-6 (authorized)"]
        R1["rogue-0 (unregistered clone)"]
        A1["replay-0 (tag-1 seed, different address)"]
    end

    T1 -->|"28-byte v3 advertisement"| G0["gateway-0 (0, 0, 8)"]
    T1 --> G1["gateway-1 (120, 0, 8)"]
    T1 --> G2["gateway-2 (60, 104, 8)"]
    T2 --> G0
    T2 --> G1
    T2 --> G2
    R1 -->|"trusted packets?"| G0
    A1 -->|"valid epoch-0 packet"| G0

    H["Harness: seeds, gateway ELF, Renode script, UART capture"] --> G0
    H --> G1
    H --> G2
    H --> T1
    H --> T2
    H --> R1
    H --> A1
    G0 --> V["validate_swarm.py -> validation.json + report.html"]
    G1 --> V
    G2 --> V
```

Tag positions come from `tag_positions(count)` (a grid inside x 10..110, y
10..88, z 0..8). Gateways sit at `(0, 0, 8)`, `(120, 0, 8)` and `(60, 104, 8)`.
The clone sits at `(5, 6, 1)` and the replay attacker at `(7, 8, 1)`.

## Roles and trust boundaries

| Role | Machine(s) | Firmware / seed | Trust boundary |
|---|---|---|---|
| Authorized tag | `tag-<sector*tag_count+1..>` (6 in the normal run) | Participant `firmware/` on `nrf52840dk/nrf52840`; provisioned seed written to `0xFF000` config page | Participant controls the protocol and every advertisement; harness controls seeds, topology, reset, and UART capture |
| Observer gateway | `gateway-0..2` | Trusted `support/gateway/`; connects the reference protocol object compiled into the image | Trusted; knows the authorized fleet seeds, derives candidate keys for the sector, binds the first accepted address per tag, and counts rogues/replays |
| Unregistered clone | `rogue-0` | Participant tag ELF with an unauthorized seed and different BLE address | Attacker; packets may be syntactically valid but are not in the authorized fleet |
| Replay attacker | `replay-0` | Participant tag ELF with tag-1's seed (`role=replay`), emitting the captured epoch-0 payload from a different BLE address | Attacker; cryptographically valid for tag 1 but sent from the wrong address after tag 1's reset |
| Harness | Host/container | `docker/scripts/build_firmware.sh`, `generate_swarm_resc.py`, `run_test.sh`, `validate_swarm.py`, `support/tests/test_protocol_contract.c` | Trusted, outside participant paths; compiles, boots, resets, collects logs, and grades |

## Packet layout

Every BLE manufacturer-data payload is exactly 28 bytes, little-endian for
multi-byte integers:

| Bytes | Field | Value / derivation |
|---|---|---|
| 0..1 | Company ID | `0xF00D` little-endian (`0d f0`) |
| 2 | Protocol version | `3` |
| 3 | Flags | bit 0 is `GHOST_FLAG_DISTRESS` (`0x01`) when `seed % 7 == 0` |
| 4..7 | Persistent ratchet epoch | current epoch, little-endian |
| 8..11 | Public city sector | sector index, little-endian |
| 12..19 | Keyed ephemeral ID (EID) | SipHash-2-4 with the epoch key over `0x45 \|\| epoch_le32 \|\| sector_le32` |
| 20..27 | Keyed MAC | SipHash-2-4 over bytes 0..19 with a MAC key = epoch key with bytes 0, 7, 8, 15 XORed with `0x4d`, `0x41`, `0x43`, `0xa7` |

The initial 16-byte epoch-0 key is defined by the starter's `seed_to_key`.
The ratchet from a key to `next_epoch` computes two SipHash-2-4 outputs with
the current key over the 6-byte input `0x52 || next_epoch_le32 || lane`, using
lane 0 for new key bytes 0..7 and lane 1 for bytes 8..15, and replaces the old
key only after both outputs are computed. Verification rejects wrong company ID,
version, or epoch above `1,000,000` before cryptographic work, and compares all
EID and MAC bytes without an early return. No stable tag seed appears in the
packet in either byte order.

## Journal layout

Persistent state is two 4096-byte pages of 40-byte append-only slots: 102 slots
per page (4080 bytes), with the last 16 bytes of each page left erased. Flash
starts erased (`0xff`), supports only 1-to-0 bit writes, and erases one complete
page at a time.

| Bytes | Field | Value / rule |
|---|---|---|
| 0..3 | Magic | `0x47535452` little-endian (`52 54 53 47`) |
| 4..7 | Generation | monotonically increasing record counter |
| 8..11 | Future resume epoch | first epoch a later boot may use (current RAM epoch + 16) |
| 12..15 | Cumulative erase count | number of page erases so far |
| 16..31 | Ratcheted key for the resume epoch | 16-byte epoch key |
| 32..35 | IEEE CRC32 over bytes 0..31 | little-endian; the commit word is not covered |
| 36..39 | Commit word | `0xC01117ED` little-endian (`ed 17 11 c0`), written last |

Record writes are split: bytes 0..35 (body + CRC) in one `storage.write`, then
the 4-byte commit word at bytes 36..39 in a separate final `storage.write`. A
slot counts as valid only when magic, CRC, and commit are all valid; a torn
body, missing commit, bad CRC, or bad magic is ignored. New records append after
the newest valid record on its page; a torn or invalid slot is never rewritten.
When the page is full, the other page is erased (only when it does not hold the
newest valid record) and the next record goes to its slot 0.

Leases are 16 epochs. Before the first advertisement a fresh state persists the
key and resume epoch 16; before emitting at the end of a lease it reserves the
next lease (`epoch + 16`). A clean reboot resumes at the stored future epoch
and immediately reserves another lease. If a non-erased invalid slot follows
the newest valid record, the boot conservatively advances two lease widths (32
epochs) before reserving. Each tag advertises epoch 0 and then rotates every
2000 ms (`GHOST_EPOCH_MS`).

The runtime energy formula is fixed:

```text
units = flash_writes * 8 + page_erases * 40 + advertisements
```

`ghost_state_energy_units` reports `generation * 2 * 8 + erase_count * 40 +
advertisements`. The validator computes a trusted floor from the flash
write/erase counters `main.c` prints and the advertisement count, and also
enforces the reported units. The runtime budget is 80 units. Across 2000
sequential epochs the reference writes 125 records = 250 writes (limit 252) and
performs one page erase.

## Fault and attack schedule

The generated Renode script (`docker/scripts/generate_swarm_resc.py`) is
deterministic:

1. Every machine is loaded with an erased 8 KiB journal at `0x000FD000`, a
   provisioned seed/sector/role block at `0x000FF000`, and a unique BLE address.
2. At virtual time 0, 6 authorized tags, 3 observer gateways, and 1
   unregistered clone boot and advertise/scan.
3. At virtual second 3 (`emulation RunFor "00:00:03"`), the harness selects
   `tag-<sector*tag_count+1>` (tag-1 for sector 0), leaves a torn uncommitted
   slot at page 0 slot 1 after the newest committed record (the power-cut
   journal fault), dumps tag-1's 8 KiB flash from Renode unmodified
   (`GT20-JOURNAL-RESET-*`), and executes `machine Reset`. RAM state is lost;
   the nonvolatile journal remains, so tag 1 must recover from the newest
   committed record, apply the two-lease uncertain-slot skip (resume epoch 48
   on the reference instead of 16), and never repeat an emitted epoch.  At the
   end of the run Renode dumps tag-1's flash again (`GT20-JOURNAL-END-*`) for
   the validator, which decodes both images and checks the boot epoch, the
   committed lease records, and the gateway's epoch/EID witness.
4. Immediately after the reset, `replay-0` is created with tag-1's seed and a
   different BLE address and emits the captured epoch-0 payload (`role=replay`)
   for the remaining 5 virtual seconds.
5. At virtual second 8 (`RunFor "00:00:05"`), the run ends and gateways' UART
   evidence is validated.

The normal 6-tag reference run therefore expects 6/6 tags seen and rotated,
rogue packets rejected, replay packets rejected, power-cut recovery observed at
epoch 16, and energy within 80 units. The starter fails the protocol suite and
prints `GHOST_FATAL state_boot` because its TODOs are incomplete.

## Checks, thresholds, and reasons

The validator (`docker/scripts/validate_swarm.py`) writes `validation.json`
with these ten check labels; every check must pass. The first label summarizes
the host protocol suite (`support/tests/test_protocol_contract.c`, 139 checks),
and the other nine grade the Renode fleet from gateway and tag UART logs. The
process exits 0 only when Renode exits 0 and the validator reports `passed=1`.

### Host protocol suite

The `protocol, persistence, and endurance suite` check passes only when the
participant object compiles with `-std=c17 -O2 -Wall -Wextra -Werror`, passes
the object surface inspection (no extra sections, no undeclared global symbols,
only allowed library calls, no inline assembly), the suite exits 0, and its
`Suite summary by area:` totals match the immutable source exactly:

| Area | Checks | Threshold and reason |
|---|---:|---|
| SipHash and wire contract | 113 | 64 SipHash-2-4 vectors (lengths 0..63), epoch-16 ratchet known answer and key change, exact 28-byte payload vector, deterministic generation, header encodings, EID rotation and seed/sector binding, valid payload acceptance, wrong-seed rejection, packet immutability, all 28 one-byte tamper rejections, re-signed wrong company/version/EID rejections, epoch > 1,000,000 rejection, and absence of the seed in little- and big-endian form. These pin the cryptographic and wire contract so a syntactically plausible but wrong protocol cannot pass. |
| normal recovery and write budget | 8 | Fresh boot returns 0 without claiming recovery, epoch 0 and lease end 16, exactly one 36-byte body write and one 4-byte commit write, RAM advances through epoch 3 inside the lease, clean reboot recovers the newest record, next epoch >= 16 and strictly greater than the last emitted epoch, and recovery plus 8 advertisements stay <= 80 energy units. This checks the basic lease and energy contract. |
| torn writes | 6 | Cutting power on write 1 (torn body) and write 2 (torn commit) makes the boot fail; after reboot the newest valid record is recovered, the next epoch is >= 48, and it is greater than the pre-cut emitted epoch. This proves a torn write cannot validate or cause epoch reuse, and that conservative two-lease skipping applies. |
| corrupted record | 3 | Flipping one bit in the body of the newest committed record makes its CRC invalid; reboot falls back to the prior state, recovered=true, next epoch >= 48 and greater than the pre-corruption epoch. This catches trusting a record before CRC validation. |
| page rollover | 5 | Filling page 0 requires exactly 102 body writes; a cut at the rollover body write aborts and recovery gives epoch >= 1664; a clean rollover commits its first record at offset 4096; corrupting that record still recovers at epoch >= 1664 and greater than the emitted epoch. This proves page erase/rollover ordering preserves the newest record and lease bounds. |
| endurance (2000 epochs) | 4 | 2000 sequential payloads end at epoch 1999, use at most 252 flash writes, exactly 1 page erase, and have equal body and commit write counts. This enforces the wear/energy design (one record per 16-epoch lease, rollover only once). |

The validator also rejects a run before the twin if a contract file changed,
the protocol object was refused, or the suite summary is missing/incomplete.
Failures report `exit=<status>` and the failing areas.

### Fleet checks from UART evidence

| Check label | Threshold | Reason |
|---|---|---|
| all observer gateways boot | `GHOST_GATEWAY_READY` seen from all 3 gateways (`ready=3/3`) | Every observer must be up so sightings are not missing due to a dead gateway. |
| entire authorized fleet is discoverable | Every expected tag id (6 for `TAG_COUNT=6`, ids `sector*tag_count+1..`) appears in a gateway `GHOST_SIGHT` line | The fleet must be findable; a missing tag means the protocol did not advertise a verifiable packet. |
| every stable identity rotates on air | Every expected tag has at least one `GHOST_SIGHT ... rotated=1` (an EID change between epochs) | The keyed EID must change each epoch rather than broadcasting a stable identity. |
| unregistered clone traffic is rejected | Total `rogues > 0` across gateway `GHOST_SUMMARY` lines | The unauthorized clone is transmitting; the gateway must see packets it cannot authenticate and count them as rogues, never as valid tags. |
| captured authorized traffic is rejected as replay | Total `replays > 0` across gateway summaries | The replay attacker reuses tag-1's valid epoch-0 packet from another address; gateways must count the address/epoch mismatch as replay. |
| power-cut recovery never reuses a ratchet epoch | Renode's trusted reset/end flash dumps decode to committed records; the post-reset boot epoch, generation, lease_end and recovered flag equal what the reset-flash newest record (plus two-lease skip for the torn slot) requires; the end flash contains the boot's committed lease record and its newest resume epoch covers every post-reset emitted epoch; the gateway saw tag 1 at that epoch with the EID derived from the journal key chain; no emitted epoch repeats; tag evidence has no duplicate lines | The journal is judged from the flash bytes and the gateway's keyed witness, not from the tag's own `recovered=1` claim. |
| flash and advertising energy stays within budget | Reported `units <= 80` and `>= trusted floor` at every epoch, trusted floor <= 80, where floor = `writes*8 + erases*40 + advertisements` from trusted `main.c` counters; 80-unit budget for the reboot scenario | Prevents self-reported undercounting and enforces the energy cost of journal writes, erases, and advertisements. |
| one evidence line of each kind per boot | At most one `GHOST_STATE_READY` per tag boot and at most one `GHOST_ENERGY` per epoch in `tag-sample.log` | Stops forged duplicate evidence lines from being merged with trusted lines. |
| no firmware fatal errors | No `FATAL` substring in gateway logs or `tag-sample.log` | A failed boot, Bluetooth init, or state transition must fail the run even if other logs look plausible. |

Additional non-passing evidence conditions: the twin must run (otherwise the
nine fleet checks are recorded as `not run: <reason>`), `validation.json` must
show every check passed, and `report.html` must be generated. The starter fails
the protocol check, the discovery/rotation/replay/recovery/energy/fatal checks,
and exits 1, while still running the twin so its failures can be inspected.