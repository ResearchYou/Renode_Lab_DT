# GhostTag Apocalypse: build AirTag after the Internet

The phones are dead, GPS is jammed, and the cloud is gone. Battery-powered
tags must remain findable through sparse BLE rescue gateways without exposing a
permanent radio identity. Power is unstable, attackers replay captured packets,
and every flash operation consumes scarce energy.

This is an 8-hour firmware hackathon. Edit only
`firmware/ghost_protocol.c`; the application, header, gateway, Renode scenario,
and validator are fixed contracts.

## Levels

An image is built for one level; `echo $GHOSTTAG_LEVEL` prints it.

<!-- level 1 -->
This text describes level 1. Your TODOs at level 1 are 1 to 4:
`ghost_siphash24`, `ratchet_step`, `build_with_epoch_key` and
`ghost_verify_payload`. The state functions `ghost_state_boot`,
`ghost_state_next_payload` and `ghost_state_energy_units`, the payload getters
and the helper functions `read_u32_le`, `read_u64_le`, `write_u32_le`,
`write_u64_le`, `rotate_left` and `seed_to_key` are given and already work.
The given state functions keep the state in RAM only. The run judges eight
checks.
<!-- end level -->
<!-- level 2 -->
This text describes level 2. Your TODOs at level 2 are 5 and 6:
`ghost_state_boot` and `ghost_state_next_payload`. TODOs 1 to 4 and the
record helpers `crc32`, `encode_record`, `decode_record`, `all_erased` and
`mac_key` are given and already work: SipHash, the ratchet, the packet build
and verification are written in your starter. Level 2 has a flash journal and
a power cut; the run judges all eleven checks.
<!-- end level -->
<!-- level 3 -->
This text describes level 3. Your TODOs at level 3 are 3 to 6:
`build_with_epoch_key`, `ghost_verify_payload`, `ghost_state_boot` and
`ghost_state_next_payload`. The SipHash-2-4 code `ghost_siphash24` and the
two-lane ratchet `ratchet_step` / `ghost_ratchet_key` (the first two TODOs),
the MAC key `mac_key`, and the record helpers `crc32`, `encode_record`,
`decode_record` and `all_erased` are given and already work. Level 3 has a
flash journal and a power cut; the run judges all eleven checks.
<!-- end level -->

## Words used here

| Word | Meaning | Example |
|---|---|---|
<!-- level 1,2,3 -->
| BLE | Bluetooth Low Energy, the 2.4 GHz radio protocol the tags and gateways use | `advertisement` is a BLE packet |
<!-- end level -->
<!-- level 1,2,3 -->
| EID | ephemeral ID: the keyed 8-byte identity in packet bytes `12..19`, different every epoch and for every seed and sector | epoch 41, sector 7, seed `0x0123456789abcdef` gives `d2 b4 d1 35 ac c4 fa fa` |
<!-- end level -->
<!-- level 1,2,3 -->
| MAC | Message Authentication Code: the keyed 8-byte tag in packet bytes `20..27` over bytes `0..19`; it proves the packet came from a holder of the epoch key | packet bytes `20..27`: `90 b8 08 d5 21 f7 6c a7` |
<!-- end level -->
<!-- level 2,3 -->
| CRC | Cyclic Redundancy Check: the error-detecting checksum in record bytes `32..35`; here IEEE CRC-32 (the polynomial `0xedb88320`, reflected, initial and final `0xffffffff`) over bytes `0..31` | the worked record's CRC is `3d da 2e 28` (0x282EDA3D) |
<!-- end level -->
<!-- level 1,2,3 -->
| SipHash-2-4 | SipHash, a keyed 64-bit pseudorandom function with 2 compression rounds per block and 4 final rounds; the 16-byte key is two little-endian 64-bit words | key `00..0f`, empty message -> `726fdb47dd0e0e31` |
<!-- end level -->
<!-- level 1,2,3 -->
| ratchet | the one-way key advance from epoch `e` to `e+1` (two SipHash lanes, input `0x52 \|\| next_epoch_le32 \|\| lane`) | key at epoch 16 for seed `0x0123456789abcdef` starts `2f 2d 37 62` |
<!-- end level -->
<!-- level 1,2,3 -->
| epoch | 2 seconds; one advertisement payload and one key | epoch 16 follows epoch 15 |
<!-- end level -->
<!-- level 1,2,3 -->
| epoch key | the 16-byte key for one epoch, derived by ratcheting from the seed; packet EID and MAC use it (MAC through `mac_key`) | `2f 2d 37 62 77 c7 12 83 d3 8c 7c 5b f0 ed 5f 11` is the epoch-16 key of the fixture seed |
<!-- end level -->
<!-- level 1 -->
| RAM epoch | the epoch the state emits next (the `epoch` field of `struct ghost_state`), held in RAM | the boot sets it to 0 and each payload advances it by one |
<!-- end level -->
<!-- level 2,3 -->
| RAM epoch | the epoch the state emits next (the `epoch` field of `struct ghost_state`), held in RAM | in the worked boot below, the next boot starts at RAM epoch 48 |
<!-- end level -->
<!-- level 2,3 -->
| resume epoch | the field of a journal record (bytes `8..11`): the first epoch a later boot may use; it is `lease_end` at the time the record is written | worked boot: the newest record says resume epoch 48; the tag emitted up to epoch 37 before the cut; the next boot starts at RAM epoch 48 |
<!-- end level -->
<!-- level 2,3 -->
| lease | 16 epochs that one journal record covers; a tag may only emit epochs of a lease whose record is in flash | a record with resume epoch 48 starts the lease of epochs 48..63 |
<!-- end level -->
<!-- level 2,3 -->
| lease_end | the first epoch after the current lease, equal to the resume epoch of its record | with the record resume epoch 48 loaded, `lease_end` is 64 |
<!-- end level -->
<!-- level 2,3 -->
| renewal | the next lease, reserved when the RAM epoch reaches `lease_end` | at RAM epoch 64 (`lease_end`), `next_payload` writes a record with resume epoch 80 |
<!-- end level -->
<!-- level 2,3 -->
| power cut | loss of power in the middle of a flash write; the state in RAM is lost and the slot being written is left torn | at second 3 tag 1 loses power; its next boot recovers from the journal |
<!-- end level -->
<!-- level 2,3 -->
| clean reboot | a reboot after which the newest committed record is intact (no uncertain slot) | newest record says 48 -> RAM epoch 48 |
<!-- end level -->
<!-- level 2,3 -->
| recovered | the `state.recovered` flag: false on a fresh blank journal, true when boot found a committed record (including a clean reboot) or skipped an uncertain slot | a clean reboot sets `recovered = true`; a blank journal starts `recovered = false` |
<!-- end level -->
<!-- level 2,3 -->
| journal | the two 4096-byte flash pages holding the tag's 40-byte records | page 0 and page 1 of the journal |
<!-- end level -->
<!-- level 2,3 -->
| page | one 4096-byte flash erase unit of the journal; it holds 102 slots and a 16-byte erased tail | `page 0 slot 0 (offset 0): magic=ok gen=1 resume=16 erases=0 crc=ok commit=ok` |
<!-- end level -->
<!-- level 2,3 -->
| slot | a 40-byte journal slot, at offset `page * 4096 + slot * 40`; slot numbers run 0..101 on each page | `page 0 slot 1 (offset 40)` is the second slot of page 0 |
<!-- end level -->
<!-- level 2,3 -->
| record | one 40-byte journal entry. It holds the magic and generation, then the resume epoch and erase count. It ends with the key, the CRC and the commit word | the worked 40-byte record begins `52 54 53 47 01 00 00 00 10 00` |
<!-- end level -->
<!-- level 2,3 -->
| magic | the 4-byte record field at bytes `0..3`, `0x47535452` (`52 54 53 47`) | a slot with `magic=bad` is not a record |
<!-- end level -->
<!-- level 2,3 -->
| generation | the record counter at bytes `4..7`, incremented for every record ever written; it survives reboots | the first record has generation 1; the next boot writes generation 2 |
<!-- end level -->
<!-- level 2,3 -->
| erase count | the cumulative page-erase counter at bytes `12..15`; the record written in the same reserve that erases the other page stores the count after that erase | 0 on a blank journal; 1 in the first record written after the first page rollover |
<!-- end level -->
<!-- level 2,3 -->
| committed record | a slot with the right magic, CRC and commit word | `magic=ok gen=1 resume=16 erases=0 crc=ok commit=ok` |
<!-- end level -->
<!-- level 2,3 -->
| commit word | the 4-byte field at bytes `36..39`, `0xC01117ED` (little-endian `ed 17 11 c0`), written last in its own 4-byte `storage.write` | a missing commit prints `commit=missing` in the journal dump |
<!-- end level -->
<!-- level 2,3 -->
| torn slot | a slot that is not erased and not a committed record, after a power cut | `page 0 slot 1 (offset 40): magic=ok gen=1 resume=48 erases=0 crc=bad commit=missing` |
<!-- end level -->
<!-- level 2,3 -->
| torn body | a record write cut before its commit write (or in the middle of bytes `0..35`) | bytes `0..35` of the record are partly written; the slot is a torn slot |
<!-- end level -->
<!-- level 2,3 -->
| uncertain slot | a torn or damaged slot where the newest record could have been: a non-erased invalid slot after the newest committed record up to the first erased slot of its page; when the newest record is in slot 101, only slot 0 of the other page counts | a torn slot after the newest record, e.g. `page 0 slot 2 (offset 80): magic=ok gen=1 resume=48 erases=0 crc=ok commit=missing`, is uncertain; the boot skips two leases |
<!-- end level -->
<!-- level 2,3 -->
| journal checkpoint | one of the sample journal checks (`journal checkpoint 1`, `2`, `3`) that test CRC rejection, decoding a worked record, and all records corrupt | journal checkpoint 1 rejects a record whose body does not match its CRC-32 |
<!-- end level -->
<!-- level 2,3 -->
| rollover | moving from the full page 0 (102 slots) to erased page 1, or vice versa | the 103rd record goes to slot 0 of page 1 after erasing page 1 |
<!-- end level -->
<!-- level 2,3 -->
| endurance | the 2000-epoch journal test: at most 252 flash writes and exactly one page erase | `2000 epochs need at most 252 flash writes` |
<!-- end level -->
<!-- level 1,2,3 -->
| domain-separated | kept apart for different uses by a domain byte or mask so one hash cannot serve as another | the hash used for the EID is kept apart from the MAC key and its input, so neither output can stand in for the other |
<!-- end level -->
<!-- level 1,2,3 -->
| constant-time comparison | comparing all bytes (here the 8 EID and 8 MAC bytes) with an accumulated XOR and no early return, so timing does not leak a matching prefix | all 8 EID bytes and all 8 MAC bytes are compared before the single final test, so a mismatch in the first byte still checks the other fifteen |
<!-- end level -->
<!-- level 1,2,3 -->
| packet | one 28-byte BLE advertisement. It holds the payload with the company ID, then the protocol version and flags. The rest carries the epoch, then the sector, with the EID and the MAC | `complete 28-byte v3 payload contract vector` |
<!-- end level -->
<!-- level 1,2,3 -->
| tag | an nRF52840 rescue tag that runs your firmware and broadcasts packets | tag 1 loses power at second 3 |
<!-- end level -->
<!-- level 1,2,3 -->
| replay | an attacker resending a previously captured, still-authenticated packet from another address | the gateways refuse the replay |
<!-- end level -->
<!-- level 1,2,3 -->
| clone | a radio that runs your firmware with a seed no gateway knows | the gateways refuse the clone's packets |
<!-- end level -->
<!-- level 1,2,3 -->
| twin | the simulated swarm: tags, gateways and attackers in Renode | a twin run writes `output/tag-sample.log` |
<!-- end level -->
<!-- level 1,2,3 -->
| gateway | a trusted observer radio that knows the fleet seeds and hears the tags | 3 observer gateways |
<!-- end level -->
<!-- level 1,2,3 -->
| advertisement | one 28-byte BLE packet a tag broadcasts each epoch | tag 1 emits epochs 0..3 |
<!-- end level -->
<!-- level 1,2,3 -->
| payload | one 28-byte packet, `GHOST_PAYLOAD_SIZE` bytes | a payload at epoch 41, sector 7 |
<!-- end level -->
<!-- level 1,2,3 -->
| flags | packet byte `3`, either `GHOST_FLAG_DISTRESS` (`0x01`) or 0 | `tampered flags are rejected` |
<!-- end level -->
<!-- level 1,2,3 -->
| sector | the 32-bit public city sector in packet bytes `8..11`, also mixed into the EID | sector 7 in the worked packet |
<!-- end level -->
<!-- level 1,2,3 -->
| device seed | the 64-bit secret seed of a tag, used by `seed_to_key` to make its initial key; it never appears in a packet | seed `0x0123456789abcdef` in the worked examples |
<!-- end level -->
<!-- level 1,2,3 -->
| company ID | packet bytes `0..1`, `0xF00D` little-endian (`0d f0`) | `0d f0` |
<!-- end level -->
<!-- level 1,2,3 -->
| protocol version | packet byte `2`, value `3` (the packet is called v3) | `03` |
<!-- end level -->
<!-- level 1,2,3 -->
| little-endian | multi-byte integers stored least-significant byte first | epoch 41 is `29 00 00 00` |
<!-- end level -->
<!-- level 1,2,3 -->
| wire contract | the fixed 28-byte packet layout and its exact expected bytes | `SipHash and wire contract` is the first sample suite area |
<!-- end level -->
<!-- level 1,2,3 -->
| known answer | a fixed input and its exact expected output used by a check | the epoch-16 key is a known answer |
<!-- end level -->
<!-- level 1,2,3 -->
| flash | the non-volatile journal memory: erased bytes are `0xff`, writes only clear 1 bits to 0, and erases work one page at a time | flash begins erased (`0xff`) |
<!-- end level -->

<!-- level 2,3 -->
Words in the table that describe a state have a concrete example there: the flash-dump lines
are exactly the lines a failing journal check prints under `journal on the fake flash:`; the
worked boot for `resume epoch` against `RAM epoch` is a record whose resume epoch is 48, a tag
that emitted up to epoch 37 before the cut, and a next boot whose RAM epoch starts at 48.
<!-- end level -->
## Test locally

In the terminal (or in the IDE at `/home/coder/challenge/firmware`), run:

```bash
check
```

If `check` is not on your `PATH`, run `/workspace/scripts/check.sh` instead. You can also pass another directory: `check path/to/firmware`. It compiles
`ghost_protocol.c` alone with the graded flags and runs the same object
inspection as the graded build, printing `[ERROR] protocol suite refused: <reason>`
if the object breaks one of the rules listed under "How your file is built"
below (no extra sections such as `.init_array`, no undeclared global symbols,
no library calls outside the allowed list, no inline assembly). If the object
is accepted it builds and runs the small sample suite `tests/test_protocol.c`
and prints its output. A refusal costs no twin run; a passing `check` is still
not the full graded suite (for example, it checks fewer corruption and
recovery fixtures than the graded suite).

## Where to start

1. Open `firmware/ghost_protocol.c` first, with `firmware/include/ghost_protocol.h` beside it for the public API and constants. `firmware/ghost_protocol.c` is the only file you edit.
<!-- level 1 -->
2. Run `check` in the terminal and read the first failure. At level 1 the wire checks start red; work through TODOs 1 to 4 in order. The first line to reach is `[PASS] SipHash-2-4 all 64 vectors match` (each failing vector prints `[FAIL] SipHash-2-4 vector length=N` with its expected and got values).
<!-- end level -->
<!-- level 2 -->
2. Run `check` in the terminal and read the first failure. The SipHash, ratchet and packet checks pass from the start at level 2; keep them so. Work through TODOs 5 and 6 in order; the journal checkpoints and recovery areas fail until you do.
<!-- end level -->
<!-- level 3 -->
2. Run `check` in the terminal and read the first failure. The SipHash and ratchet checks pass from the start at level 3; keep them so. Work through TODOs 3 to 6 in order. The first line to reach is `[PASS] complete 28-byte v3 payload contract vector`.
<!-- end level -->
3. Re-run `check` after each change (use `check path/to/firmware` if you are not in the firmware directory). It compiles with the graded flags, runs the object inspection, and runs the sample suite without spending a twin run. Use the full simulation only after the sample suite passes; then inspect `output/tag-sample.log` and `output/report.html`.

## Expected schedule

<!-- level 1 -->
| Time | Target |
|---|---|
| 0:00-1:00 | read the contract, the header and the given state code; study the SipHash checkpoints |
| 1:00-3:00 | implement `ghost_siphash24` and pass all 64 vectors |
| 3:00-4:00 | implement `ratchet_step` and pass the epoch-16 known answer |
| 4:00-6:00 | implement `build_with_epoch_key` (EID and MAC) |
| 6:00-7:00 | implement `ghost_verify_payload` and pass the tamper checks |
| 7:00-8:00 | diagnose the full Zephyr and Renode swarm |
<!-- end level -->
<!-- level 2 -->
| Time | Target |
|---|---|
| 0:00-1:00 | read the journal contract, the record format and the given record code |
| 1:00-2:30 | implement `ghost_state_boot`: scan, validate, recover, uncertain slot |
| 2:30-4:00 | implement `ghost_state_next_payload` and lease reservation |
| 4:00-5:30 | handle torn writes, corruption, and reboot recovery |
| 5:30-6:30 | meet flash-wear and energy limits |
| 6:30-8:00 | diagnose the full Zephyr and Renode swarm |
<!-- end level -->
<!-- level 3 -->
| Time | Target |
|---|---|
| 0:00-1:00 | read the contract and the given SipHash, ratchet and record code |
| 1:00-2:00 | implement the EID, MAC, and verification |
| 2:00-5:00 | implement the two-page persistent journal |
| 5:00-6:00 | handle torn writes, corruption, and reboot recovery |
| 6:00-7:00 | meet flash-wear and energy limits |
| 7:00-8:00 | diagnose the full Zephyr and Renode swarm |
<!-- end level -->

## Simulation

<!-- level 1 -->
The normal Run lasts 8 virtual seconds and boots 6 authorized nRF52840 tags, 3
observer gateways and one clone. All tags start on blank flash, nothing is
written to flash, and no flash dump is printed. Also from second 3, the replay attacker sends a captured, correctly
authenticated epoch-0 packet of tag 1 from a different BLE address.

The gateways know the seeds of the fleet. They must hear every tag in every full
epoch, refuse the clone and refuse the replay. Every tag must be heard in four
different epochs in the 8 seconds. A packet with the wrong flags byte is refused
as well: the byte is `GHOST_FLAG_DISTRESS` or 0, as passed to your function.

The simulation has to reach second 8. It may use three times the processor time
of the reference solution; code that polls in a loop and never returns can use
that up. Then the check `run-completes` fails and the checks of the swarm are
not run.
<!-- end level -->
<!-- level 2,3 -->
The normal Run lasts 8 virtual seconds and boots 6 authorized nRF52840 tags, 3
observer gateways and one clone. The tags do not all start on blank flash:

- tag 1 has been in use and lost power before. One page is almost full: its slot 100
  is a record with a bad CRC, slot 101 is erased, and earlier slots may be torn. Which
  page it is, and where the older torn slots are, depends on the city sector;
- tag 2 has been in use, went through two page rollovers and was switched off
  cleanly;
- tags 3 to 6 and the clone start on blank flash.

At second 3 tag 1 loses power (its log calls the time before it boot 1). It comes
back, starts to reserve its lease, and loses power again after bytes 0..35 of the
record and before the commit word. Then it boots once more: boot 2. Renode does this
to the flash directly; your code runs in boot 1 and boot 2.

Also from second 3, the replay attacker sends a captured, correctly authenticated
epoch-0 packet of tag 1 from a different BLE address.

The gateways know the seeds of the fleet. They must hear every tag in every full
epoch, refuse the clone and refuse the replay. For tags 2 to 6 that is four epochs in
the 8 seconds. Tag 1 needs four different epochs too: the two that start before the cut
at second 3 and the two that are on air for their full 2 seconds after it. A packet with
the wrong flags byte is refused as well: the byte is `GHOST_FLAG_DISTRESS` or 0, as
passed to your function.

At the power cut and at the end Renode prints the flash of tag 1, and at the end the
flash of tag 2 and of the clone. The graded run compares these dumps byte for byte
with the journal the rules below produce. What your tag prints cannot make those
checks pass.

The simulation has to reach second 8. It may use three times the processor time of the
reference solution; code that polls in a loop and never returns can use that up. Then the
check `run-completes` fails and the checks of the swarm are not run.
<!-- end level -->

## Fixed 28-byte packet

<!-- level 2 -->
given at this level: `ghost_build_payload`, `build_with_epoch_key` and
`ghost_verify_payload` are already written in your starter and pass the sample
wire checks. They produce this fixed layout:
<!-- end level -->

| Bytes | Meaning |
|---|---|
| 0..1 | company ID `0xF00D`, little-endian |
| 2 | protocol version `3` |
| 3 | flags |
| 4..7 | persistent ratchet epoch, little-endian |
| 8..11 | public city sector, little-endian |
| 12..19 | keyed ephemeral ID |
| 20..27 | keyed MAC over bytes `0..19` |

No stable tag ID may appear in the packet.

A worked 28-byte packet for the same fixture device seed `0x0123456789abcdef`, sector
7, epoch 41, flags `GHOST_FLAG_DISTRESS` (`0x01`):

```text
offset  0: 0d f0 03 01 29 00 00 00 07 00 00 00
offset 12: d2 b4 d1 35 ac c4 fa fa 90 b8 08 d5
offset 24: 21 f7 6c a7
```

## Cryptographic contract

<!-- level 1,3 -->
The initial 16-byte key is already defined by `seed_to_key`. To advance from
the current key to `next_epoch`, derive two SipHash outputs with this 6-byte
input (1 + 4 + 1 bytes):

```text
0x52 || next_epoch_le32 || lane
```

Use lane `0` for key bytes `0..7` and lane `1` for bytes `8..15`; each SipHash
output is 8 bytes, stored little-endian in its half of the next key. Replace the
old key only after both outputs are computed.
<!-- end level -->
<!-- level 2 -->
given at this level: `ghost_siphash24` (SipHash-2-4), `ratchet_step`, `ghost_ratchet_key`,
`mac_key`, `build_with_epoch_key`, `ghost_build_payload` and
`ghost_verify_payload` are already written in your starter and pass the sample
wire checks. To advance a key in the journal code, call
`ratchet_step(key, next_epoch)` once per step, or
`ghost_ratchet_key(device_seed, epoch, key)` for the epoch key at an epoch
(`device_seed` is the tag's device seed). The
ratchet input is the 6 bytes `0x52 || next_epoch_le32 || lane`: lane 0 gives key
bytes 0..7 and lane 1 gives key bytes 8..15. The MAC key is domain-separated by
the XOR mask in `mac_key`, and `ghost_verify_payload` compares the EID and MAC in
constant-time comparison.
<!-- end level -->

#### SipHash checkpoints

<!-- level 3 -->
given at this level: `ghost_siphash24` (SipHash-2-4) is already written in your
starter; the checkpoints below are for reference if you debug it.
<!-- end level -->
For level 1. If a vector fails, compare your four state words after each step with these (key
00..0f; the message is bytes 00, 01, 02, ...):

```text
length 0 -> 726fdb47dd0e0e31
after key setup           v0=7469686173716475 v1=6b617f6d656e6665 v2=6b7f62616d677361 v3=7b6b696e727e6c7b
last block, round 1       v0=6864848c93698c85 v1=41d43f143c94a7dc v2=f3f94792d7121732 v3=5e52f75805987c12
last block done (b=0)     v0=75126fd44af190b6 v1=084235164f06142b v2=37b04f9f8026831d v3=1b4678cde8253231
after 4 final rounds      v0=e738d0dfdc9b2453 v1=214ac5771e0c4cd2 v2=e2ea71f68a57ef6d v3=56f7bf1995ce89dd

length 8 -> 93f5f5799a932462
block 0, round 1          v0=64668a929363847f v1=4ed232083d9aa8dc v2=f2f74892d8141a2e v3=9290f9810552f4a8
block 0 done              v0=4a017198de0a59e0 v1=0d52f6f62a4f59a4 v2=634cb3577b01fd3d v3=a5224d6f55c7d9c8
last block, round 1       v0=655a08856055e2b6 v1=42746857d06b1a26 v2=b437093319f9ae8d v3=c57b28aa24be42bc
last block done (b=08<<56) v0=89d9124023d9a50f v1=b1d61ba5fb187052 v2=923c25dba476bcad v3=2db69326a593860d
after 4 final rounds      v0=ad8e90f6fc5c5268 v1=45c7e1ccc8aa8902 v2=51fecd245ae89226 v3=2a424967f48d6d2e
```

- "round 1" is the state after the first SipRound of a block (after `v3 ^= m` and
  one SipRound);
- "block done" is after the second SipRound and `v0 ^= m`;
- the last block is `b = (length << 56) | the remaining bytes`;
- "after 4 final rounds" is after `v2 ^= 0xff` and four SipRounds; the result is
  `v0 ^ v1 ^ v2 ^ v3`.


<!-- level 1,3 -->
For a packet at epoch `e`, in `build_with_epoch_key`:

- derive the epoch key by ratcheting from epoch 0 through `e` (the 16-byte
  epoch key);
- derive the EID (bytes `12..19`): key = the 16-byte epoch key; input = the
  9-byte message `0x45 || epoch_le32 || sector_le32` (domain byte `0x45`, then
  4-byte little-endian epoch, then 4-byte little-endian sector: 1 + 4 + 4
  bytes, in that order); output = the 8-byte little-endian `ghost_siphash24`
  result, all 8 output bytes kept and stored at `out + 12` (`write_u64_le`);
- derive a separate 16-byte MAC key with `mac_key`: copy the epoch key and XOR
  key byte `0` with `0x4d`, byte `7` with `0x41`, byte `8` with `0x43`, byte
  `15` with `0xa7` (those mask bytes are the MAC domain separation; no extra
  domain byte is prepended to the MAC input);
- compute the MAC (bytes `20..27`): key = that 16-byte MAC key; input = packet
  bytes `0..19` (20 bytes: header, epoch, sector and EID); output = the 8-byte
  little-endian `ghost_siphash24` result, all 8 output bytes kept and stored at
  `out + 20` (`write_u64_le`);
- compare expected EID and MAC without early exit;
- reject malformed headers and epochs above `1,000,000`.
<!-- end level -->
<!-- level 3 -->
#### Given MAC key

given at this level: `mac_key(epoch_key, auth_key)` copies the epoch key and
XORs bytes 0, 7, 8 and 15 with `0x4d`, `0x41`, `0x43` and `0xa7`; the formula
above is what it implements.
<!-- end level -->

<!-- level 2,3 -->
## Persistent journal contract

The state uses two 4096-byte pages. Flash begins erased (`0xff`), permits only
1-to-0 writes, and is erased one complete page at a time. Records are appended
in 40-byte slots:

| Bytes | Meaning |
|---|---|
| 0..3 | magic `0x47535452` |
| 4..7 | generation |
| 8..11 | future resume epoch |
| 12..15 | cumulative erase count |
| 16..31 | ratcheted key for the resume epoch |
| 32..35 | IEEE CRC32 over bytes `0..31` |
| 36..39 | commit `0xC01117ED` |

Each page holds 102 slots (4096 / 40); its last 16 bytes stay erased. The CRC
covers bytes 0..31 only; the commit word is not covered.

Write bytes `0..35` first, then the 4-byte commit word `0xC01117ED` (little-endian,
so the bytes `ed 17 11 c0`) in a separate final 4-byte `storage.write` to bytes
`36..39` of the same slot. A missing commit, bad CRC, bad magic, or half-written body
is invalid.

The reasons for the requirements below:

- a record is written before the epochs it covers are emitted, so a power cut can
  waste epochs but never repeat one;
- an uncertain slot may have been the newest record, with a lease already in use and
  its numbers unreadable; skipping two leases (32 epochs) is enough in every case;
- the page with the newest committed record is never erased before its successor is
  in flash;
- a torn slot is never written again, because flash cannot turn a 0 bit back into 1.

### Journal requirements

J1. The journal is two 4096-byte pages at offsets 0 and 4096; each page holds 102
slots of 40 bytes, slot 0..101, at offset `page * 4096 + slot * 40`. Bytes
4080..4095 of each page stay erased (`0xff`). Erases are complete 4096-byte pages
only and writes only clear bits.

J2. A record is 40 bytes, little-endian: bytes 0..3 magic `0x47535452`, bytes 4..7
generation, bytes 8..11 future resume epoch, bytes 12..15 cumulative erase count,
bytes 16..31 ratchet key at the resume epoch, bytes 32..35 IEEE CRC32 over bytes
0..31, bytes 36..39 commit `0xC01117ED`.

J3. A slot is erased when all 40 bytes are `0xff`. It is a valid committed record
when its magic, CRC and commit word are all correct; any other non-erased slot is
invalid (a torn slot or a damaged body). The CRC does not cover the commit word.

J4. A record has bytes 0..35 written first, and its 4-byte commit word written
last to bytes 36..39 of the same slot in a separate final `storage.write`; no byte
of the slot is written after the commit word.

J5. A page ends at its first erased slot: slots after that erased slot are
ignored. The newest committed record is the committed record with the highest
generation in either page, not necessarily the last one in address order.
Generation is a 32-bit counter that survives reboots.

J6. The next committed record goes into the first erased slot after the newest
committed record's slot on its page. When that page has no erased slot after it,
the other page is erased and the record goes at its slot 0. When no committed
record exists, the record goes at the first erased slot of page 0, and if page 0
has none, page 0 is erased and the record goes at slot 0. An invalid slot is
never written again.

J7. Erasing a page increments the cumulative erase count by one, and the record
whose reservation performs the erase stores the count after the erase. The state's
erase count matches the newest committed record's erase count. The page holding
the newest committed record is not erased before its successor is committed.

J8. An uncertain slot is a non-erased invalid slot after the newest committed
record's slot up to the first erased slot of that same page. When the newest
committed record is in slot 101, only slot 0 of the other page is examined, and it
is uncertain if it is non-erased and invalid.
When no committed record exists, both pages are examined from slot 0 to the first
erased slot. A torn slot before the newest committed record is not uncertain.

J9. When any slot is uncertain, the boot advances its starting epoch by 32 (two
leases) beyond the newest committed record's resume epoch, or beyond epoch 0 when
no committed record exists, ratchets the key the same 32 steps and sets `recovered`
true.

J10. On boot, let E be the starting epoch after the skip of J9 (the newest
committed record's resume epoch, or 0 when none, plus 32 when a slot is uncertain),
and let G and C be that record's generation and erase count (0 when none). The boot
sets `epoch` = E, `lease_end` = E + 16, `epoch_key` to the key at epoch E,
`generation` = G + 1, `erase_count` = C plus 1 if this reservation erases a page,
and `recovered` true if a committed record was found or any slot is uncertain and
false on a blank journal. Before advertising any payload it writes one committed
record: generation G + 1, resume epoch E + 16, erase count as just given, key at
epoch E + 16, at the slot J6 gives.

J11. A clean reboot (a committed record found and no uncertain slot) starts a new
lease as J10 describes; a fresh blank journal starts at E = 0 with `recovered` false
and writes record 1 with resume epoch 16 at page 0 slot 0.

J12. No epoch is emitted before the committed record that covers it is durable:
the first payload after boot is for the boot's starting epoch E, and every later
payload is emitted only inside a lease whose record is already committed.

J13. `ghost_state_next_payload` returns non-zero without emitting or writing when
state or out is NULL or when the RAM epoch is above `lease_end`. With RAM epoch E
below `lease_end` it emits the payload for epoch E from `epoch_key`, sets `epoch` =
E + 1, ratchets `epoch_key` one step to the key at E + 1 and leaves `lease_end` and
flash unchanged.

J14. When the RAM epoch E equals `lease_end`, `ghost_state_next_payload` first
renews the lease: it writes a committed record with generation + 1, resume epoch
E + 16, the erase count J7 gives and the key at epoch E + 16, at the slot J6 gives;
`generation` becomes the new record's generation and `lease_end` becomes E + 16.
It then emits epoch E from `epoch_key`, sets `epoch` = E + 1 and ratchets
`epoch_key` one step. This renewal is the only write of a payload call; it happens
once per 16 epochs.

J15. If a storage callback fails, the call returns non-zero and the flash may hold
a torn body or a missing commit word. The next boot treats that slot as J3 and J8
require and starts above every epoch emitted before the power cut: no power cut,
torn body, torn commit or corrupted record can repeat an epoch.

J16. Each committed record costs two flash writes (16 energy units), each page
erase 40 units and each advertisement 1 unit under the formula below; tag 1 stays
at or below 80 units in the run. Across 2000 sequential epochs (the endurance
check) the journal uses at most 252 writes and exactly one erase, and every record
written has exactly one body write and one final commit write.

The two pages in flash:

```text
page 0 (base 0)                                              page 1 (base 4096)
slot 0   slot 1   ...   slot 100   slot 101   erased tail    slot 0    slot 1   ...
0..39    40..79         4000..4039 4040..4079 4080..4095     4096..4135 4136..4175
[40 B]   [40 B]         [40 B]     [40 B]     [16 B, 0xff]  [40 B]    [40 B]
```

A worked 40-byte record: the first record a fresh boot writes with the fixture
seed `0x0123456789abcdef`, sector 7, on a blank journal (page 0, slot 0):

```text
offset  0: 52 54 53 47 01 00 00 00 10 00
offset 10: 00 00 00 00 00 00 2f 2d 37 62
offset 20: 77 c7 12 83 d3 8c 7c 5b f0 ed
offset 30: 5f 11 3d da 2e 28 ed 17 11 c0
```

| bytes | field | value |
|---|---|---|
| 0..3 | magic | `52 54 53 47` = 0x47535452 |
| 4..7 | generation | 1 |
| 8..11 | resume epoch | 16 |
| 12..15 | erase count | 0 |
| 16..31 | key at the resume epoch | `2f2d3762 77c71283 d38c7c5b f0ed5f11`, the epoch-16 known answer |
| 32..35 | CRC32 over bytes 0..31 | `3d da 2e 28` = 0x282EDA3D |
| 36..39 | commit word, written last | `ed 17 11 c0` = 0xC01117ED |

#### Given record helpers

given at this level: `crc32()`, `encode_record()`, `decode_record()` and
`all_erased()` are already in the starter, and the sample exercises them in
journal checkpoint 1, 2 and 3. A failing journal check prints the
first fixture error of that test and dumps the fake flash: every used slot decoded
as its magic and generation, then its resume epoch and erase count, then its CRC
and commit word, so a missing commit, a bad CRC or a 0-to-1 bit change is visible
at once. Each test counts its
own `storage.write` calls from 1 on a fresh flash: write #3 is the third write of
that test. Each area prints a banner when it starts and the suite ends with a
per-area pass/fail summary.
<!-- end level -->
<!-- level 1 -->
## Given state functions (RAM only)

given at this level: `ghost_state_boot`, `ghost_state_next_payload` and
`ghost_state_energy_units` are already written in your starter and keep the state
in RAM only: the boot sets the RAM epoch to 0 and the epoch key to the key at
epoch 0, and each `ghost_state_next_payload` call builds the payload for the
current RAM epoch, advances the RAM epoch by one and ratchets the key one step. A
tag that loses power starts again at epoch 0. `ghost_payload_epoch`,
`ghost_payload_sector` and `ghost_payload_eid` read the fields back from a
payload. Level 1 keeps nothing in flash: no journal, no power cut.
<!-- end level -->

## Your TODOs

<!-- level 1 -->
Your TODOs at level 1 are:

1. TODO 1: `ghost_siphash24`: canonical SipHash-2-4, including partial final blocks.
2. TODO 2: `ratchet_step`: the two-lane persistent key ratchet.
3. TODO 3: `build_with_epoch_key`: v3 header and EID. Build the MAC with
   a domain-separated key.
4. TODO 4: `ghost_verify_payload`: strict, constant-time comparison of the
   EID and MAC (no early exit).
<!-- end level -->
<!-- level 2 -->
Your TODOs at level 2 are:

1. TODO 5: `ghost_state_boot`: scan, validate, recover, and reserve the journal.
2. TODO 6: `ghost_state_next_payload`: reserve before exhaustion, emit once, advance
   RAM once.
<!-- end level -->
<!-- level 3 -->
Your TODOs at level 3 are:

1. TODO 3: `build_with_epoch_key`: v3 header and EID. Build the MAC with
   a domain-separated key.
2. TODO 4: `ghost_verify_payload`: strict, constant-time comparison of the
   EID and MAC (no early exit).
3. TODO 5: `ghost_state_boot`: scan, validate, recover, and reserve the journal.
4. TODO 6: `ghost_state_next_payload`: reserve before exhaustion, emit once, advance
   RAM once.
<!-- end level -->

## How your file is built

`ghost_protocol.c` is compiled twice: by the native suite with
`gcc -std=c17 -O2 -Wall -Wextra -Werror` (no Zephyr headers available: no
`zephyr/kernel.h`, no `printk`), and into the Zephyr tag firmware. Warnings are
errors, including an unused `static` function and a function used before its
declaration.

For debug output, `printf` from `<stdio.h>` works in both builds. In the run log the
native suite's own lines start with `[suite]` and yours with `[yours]`; the first
tag's lines appear in `output/tag-sample.log`. Use integer formats: the tag firmware prints `%f` as
`*float*`. The tag's main thread stack is `CONFIG_MAIN_STACK_SIZE` bytes
(`3072` in `firmware/prj.conf`), so a 4096-byte buffer cannot be copied into
a local array; read or decode one 40-byte piece at a time.

The functions your file exports differ by where they run:

| Called on the tag (directly by `firmware/main.c`) | Exercised only by the host suite |
|---|---|
| `ghost_build_payload`, `ghost_state_boot`, `ghost_state_next_payload`, `ghost_payload_epoch`, `ghost_payload_eid`, `ghost_state_energy_units` | `ghost_siphash24`, `ghost_ratchet_key`, `ghost_verify_payload`, `ghost_payload_sector` |

The tag reaches helpers such as `ghost_siphash24` and `ghost_ratchet_key`
through its own build and state functions, but it never calls
`ghost_verify_payload`. The observer gateways are trusted firmware built with
the reference protocol object, not your file, and have their own verifier, so a
`printf` in a verify function never appears in a twin log (such as
`output/tag-sample.log` or a gateway log).

The four contract files `CMakeLists.txt`, `prj.conf`, `main.c` and
`include/ghost_protocol.h` are compared byte for byte with the originals, and
only `firmware/ghost_protocol.c` may change. A changed contract file stops the
run before anything is built and prints the diff.

Both objects, the native one and the one for the tag, are inspected before anything
runs. An object is refused, with the reason, if it:

- has a section other than code, data, read-only data and unwind tables (no
  constructors, destructors, `.init_array` or custom sections);
- defines a global symbol that is not a function declared in
  `include/ghost_protocol.h` (make helpers and file-scope variables `static`);
- calls a library function other than the `<string.h>` routines `memcpy`,
  `memmove`, `memset`, `memcmp`, `memchr`, `strlen`, `strnlen`, `strcmp`,
  `strncmp` and the `<stdio.h>` output functions `printf`, `fprintf`, `puts`,
  `putchar`, `fputs`, `fputc`, `fwrite`, `fflush`, `snprintf`, `sprintf`;
- contains inline assembly.

The native suite runs your object in a process of its own and calls it from outside.
Every `ghost_state_boot` gets a new process, so a static variable is lost at a reboot,
as on the tag. A crash, an exit, or a call that takes more than 10 s is reported as a
failed check with the name of the function; the suite may take 300 s in total.

<!-- level 1 -->
`firmware/tests/test_protocol.c` is a small sample; at level 1 it runs the
`SipHash and wire contract` area only: all 64 SipHash vectors, the epoch-16
ratchet known answer, the worked 28-byte packet, EID binding to the device seed
for one epoch and sector, EID rotation, a valid payload and tampered flags. The graded native suite at level 1 runs the
same area and prints its area and check names. In the sample, a failing
known-answer check prints the expected and the got value on the next line.
<!-- end level -->
<!-- level 2,3 -->
`firmware/tests/test_protocol.c` is a small sample; at levels 2 and 3 its first
area is `SipHash and wire contract` and it then has the journal areas; the graded native suite runs
139 checks and prints every area and check name. The two suites are different
programs: their area names (`torn body recovery` in the sample, `torn writes` in the
graded suite) and their numbers of checks do not match. In the sample, a failing
known-answer check prints the expected and the got value on the next line; in
the graded suite a failing check prints its area, its name and `mismatch`, not
the expected value. The sample has one torn-body and one page-rollover test,
with different parameters from the graded ones, so you can debug those areas
without spending a run; it also has CRC-32, decoded-record and
all-records-corrupt checks. The graded suite has more corruption and recovery
fixtures.

<!-- end level -->
A failing suite ends the run: the tag firmware is not built and the other checks are
reported as not run, neither passed nor failed. Fix the suite first.

## Tests and resource limits

<!-- level 1 -->
The native suite at level 1 checks all 64 SipHash vectors, an exact ratchet
vector, an exact 28-byte packet, and every one-byte tamper in the `SipHash and
wire contract` area.

The runtime energy formula is fixed:

```text
units = flash_writes * 8 + page_erases * 40 + advertisements
```

`ghost_state_energy_units` is given at level 1; with no flash writes or erases
it returns `advertisements`. The energy check itself does not exist at level 1.
`main.c` counts each advertisement itself and passes the count to
`ghost_state_energy_units`.
<!-- end level -->
<!-- level 2,3 -->
The native suite checks all 64 SipHash vectors, an exact ratchet vector, an
exact 28-byte packet, every one-byte tamper, torn body writes, torn commits,
CRC corruption, reboot recovery, and 2000-epoch endurance.

The runtime energy formula is fixed:

```text
units = flash_writes * 8 + page_erases * 40 + advertisements
```

One journal record costs two writes. `ghost_state_energy_units` returns
generation x 2 x 8 + erase count x 40 + advertisements, where generation
counts every record ever written (it survives reboots) and advertisements
counts this boot. The run counts flash writes and erases itself and compares
them with what the firmware reports.

Tag 1 must stay at or below 80 units in the run. Only what it spends in the run
counts: the run subtracts the records and erases its flash already held at the start,
so `units=` in `output/tag-sample.log` is a much larger number than the one in the
result. The reference uses 75: two records (32), one page erase (40) and three
advertisements since the last boot. A third record would cost 16 more and exceed the
budget. In the 2000-epoch fixture the suite checks write and erase counts instead. `main.c` counts
advertisements itself and passes the count to `ghost_state_energy_units`, so the
state does not need to store them. Across 2000 sequential
epochs the reference writes 1 boot record + 124 renewal records = 125 records = 250
writes (the limit is 252) and erases exactly one page, when the 102 slots of
the first page are full.

<!-- end level -->

A check that says `NOT JUDGED`, and a result `RUN VOID`, mean that the simulation or
the grader failed, not your code: such a run does not count, start it again.

Passing native tests is necessary but not sufficient. The final output must
include:

```text
GHOST_VALIDATION passed=1 ... replays=... recovered=1 energy=.../80
>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<
```

Refresh Results after the run to inspect the generated HTML report.
