# SkyPatch: power-cut-safe signed updates for a mountain weather fleet (design spec)

Status: spec. Branch `stm32f4-multi/skypatch-ota`. Board `stm32f4_disco` (Renode
`stm32f4_discovery-kit.repl`, which has `MTD.STM32F4_FlashController` at 0x40023C00), Zephyr
4.4.1, Renode 1.16.1. Everything marked **(spike)** is a question for the ota-sp spike and
must be confirmed before the trusted parts are written.

## 1. Story

The SkyPatch network has weather stations on three ridges of the Bucegi mountains. They run
on solar panels and a small battery and talk to one valley gateway over a slow shared radio.
Last winter, a firmware update was pushed while a cold front came in: a brownout hit half
the stations in the middle of writing the new image, and four of them never booted again.
Someone had to climb to each one with a laptop.

The participant writes the part that would have prevented this: the update agent that
receives and verifies a signed image over the radio, the persistent boot state, the
bootloader's slot decision with trial boots and rollback, and the health check that confirms
a new image. Then the twin replays the winter: the gateway pushes v2 to three stations while
the power controller cuts each one at the worst moments it can find, an attacker on the
radio offers a forged image and a signed downgrade, and one station gets a v2 build that
crashes on its sensor.

Learning goals: A/B update design, why "verify before you trust" means the signature covers
the header too, monotonic anti-rollback counters, power-cut-safe metadata (write then
commit), trial boot and rollback, flash rules (erase before program, sector granularity,
wear), and flow control over a lossy link.

## 2. Topology

```
                       radio (UART hub "radio", USART3 on every node)
   +-----------+   +-----------+   +-----------+   +-------------+   +------------+
   | n0 st-A   |   | n1 st-B   |   | n2 st-C   |   | n3 gateway  |   | n4 raider  |
   | station   |   | station   |   | station   |   | (trusted)   |   | (trusted)  |
   +-----------+   +-----------+   +-----------+   +-------------+   +------------+
   participant      participant     participant     update server     attacker
   bootloader+app   (same ELFs)     (same ELFs)     + fleet monitor   on the radio
```

- n0-n2: the participant's bootloader ELF at 0x08000000 and the app built for each slot,
  all three stations the same files; a role word at 0x080FC000 (written by the `.resc` after
  loading, as in AquaLine) gives the station id 1-3. USART2 is the console.
- n3: trusted gateway. Holds images v1 (already on the stations) and v2 for slots A and B,
  a crashing v2 build for station 2 (`v2-bad`), and drives the update sessions.
- n4: trusted raider. Same radio. At planned times it answers a station's image request
  before the gateway does, with a forged v2 (valid header, wrong signature), a signed v0
  (lower security counter) and a truncated v2.
- Power: no node. The `.resc` driver resets a station with `mach set nX; machine Reset` at
  planned virtual times between `emulation RunFor` slices (**spike**: flash and RAM contents
  across `machine Reset`; a reset in the middle of a flash erase or program).

Radio: no baud emulation in Renode, so the gateway paces itself at 1,920 bytes/s (19,200
baud 8N1) and every node counts airtime from byte counts. Addressing is in the frame.

## 3. Flash map (stm32f4_disco, 1 MB internal flash; the participant's datasheet)

| Sectors | Address | Size | Use |
|---|---|---|---|
| 0 | 0x08000000 | 16 KB | bootloader (participant, bare metal, provided skeleton) |
| 1, 2 | 0x08004000, 0x08008000 | 2 x 16 KB | boot-state journal (two pages, alternate) |
| 3 | 0x0800C000 | 16 KB | reserved (security counter mirror, optional) |
| 5 | 0x08020000 | 128 KB | slot A |
| 6 | 0x08040000 | 128 KB | slot B |
| 11 | 0x080E0000 | 128 KB | trusted: role word at 0x080FC000, nothing else |

STM32F4 rules the participant must respect: a sector is erased as a whole (16/64/128 KB,
all bytes 0xFF); programming only turns 1 bits into 0 bits; erase of a 128 KB sector takes
1-2 s on real silicon. **(spike)**: does the Renode controller enforce "program only 1 to 0"
and erase timing? If not, the trusted evidence must detect a program over non-erased bytes
another way (section 8).

Image layout in a slot (the app is linked for its slot; the gateway serves the right build).
Measured form since sp-08 (`trusted/common/sp_image.h` is the authority): the image is
32,768 bytes, a 1 KiB header and a 31,744-byte payload (the app's `zephyr.bin`, 19.7 KB
today, padded).

```
offset 0x000  header (1,024 bytes, little-endian)
  0x00 magic 0x53504B31 ("SPK1")       0x04 header_version 1
  0x08 image_version (major<<16|minor) 0x0C security_counter
  0x10 load_address (slot base + 0x400) 0x14 payload_size
  0x18 target_slot (u8, 0 = A, 1 = B)  0x1C flags (bit 0: requires confirm)
  0x20 sha256 over header bytes 0x00..0x1F || payload
  0x40 ecdsa-p256 signature (r||s, 64 bytes) over that sha256
  0x80 vector word (0x400 | vector count << 16)
  0x100..0x3FF reserved, 0xFF
offset 0x400  payload: the Zephyr app (vector table first; slot A 0x08020400, slot B
              0x08040400, `CONFIG_FLASH_LOAD_OFFSET` 0x20400 / 0x40400)
```

The signature covers the header fields: a station that checks the payload hash but not the
header can be fed a signed payload with a forged security counter or slot.

Boot chain, measured in sp-08 (`trusted/bootprobe/`, `trusted/README.md` "Boot chain probe"):
a bare-metal bootloader of 5,800 bytes in sector 0 (SHA-256 from `trusted/common`, P-256
check with `p256-m` from the Zephyr tree) verifies a slot in 90 virtual ms (hash 16.6 ms,
signature 73.5 ms) and jumps to the Zephyr app; SysTick, the UART interrupts and the flash
API work after the jump. The reset macro reloads the bootloader ELF only, so slots and
journal survive `machine Reset`. **RAM also survives it** (a `__noinit` word counted 1, 2):
the "power cut" clears nothing by itself, and the app's pending SysTick interrupt is still
pending when the bootloader starts, so the bootloader masks interrupts and clears pending
bits first. A later task decides whether the driver wipes RAM at a cut (it should, to be a
power cut). The DWT cycle counter is not modelled; SysTick is the bootloader's time base.

## 4. Radio protocol (the participant's datasheet, `include/skypatch.h`)

Frame: `0x7E | dst | src | type | seq | len_lo | len_hi | payload | crc32` (CRC-32/IEEE over
dst..payload, little-endian). Addresses: gateway 0x10, stations 0x01-0x03, broadcast 0xFF.
A frame is complete after 4 ms of silence or when `len` bytes and the CRC arrived.

| type | dir | payload |
|---|---|---|
| 0x01 HELLO | st -> gw | running version, running slot, security counter, boot count, last reset reason |
| 0x02 OFFER | gw -> st | version, security counter, size, target slot, image id |
| 0x03 GET | st -> gw | image id, offset, max bytes (<= 512) |
| 0x04 DATA | gw -> st | image id, offset, bytes |
| 0x05 RESULT | st -> gw | image id, code (0 ok, 1 bad signature, 2 downgrade, 3 wrong slot, 4 truncated, 5 flash error, 6 hash mismatch) |
| 0x06 CONFIRMED | st -> gw | version, slot (sent after the health check passes) |
| 0x07 STATUS? | gw -> st | (none); the station answers with HELLO |

The station drives the transfer (GET with an offset), so after a power cut it resumes from
the last offset it made durable instead of starting over. One GET in flight; a GET not
answered in 300 ms is repeated; three silent repeats abort the session (the gateway offers
again later). DATA carries at most 512 bytes; the station writes it, then asks for the next
offset.

## 5. What the participant builds (starter TODOs; everything else is provided and complete)

Provided: the radio driver (interrupt RX ring with timestamps, `radio_send`, frame
assembly), flash access through Zephyr's `flash_area` API with the partitions above, SHA-256
and ECDSA-P256 verify wrappers over mbedTLS/PSA (`sp_sha256_*`, `sp_sig_verify(digest, sig)`
with the fleet public key compiled in), the bootloader skeleton (clock-free, no Zephyr, with
`jump_to(slot_base)` provided), the app's main loop, sensor task and console.

1. `ota_agent.c`, `ota_on_offer()`/`ota_on_data()`: accept an offer only for the inactive
   slot and a security counter not lower than the stored one (equal is accepted: `v2-bad`
   carries counter 2 like v2; decided after sp09), and none at all while a trial or a reset
   is pending; erase the target slot's sector before the first
   write (and only then); write DATA at its offset; persist progress (`ota_progress` in the
   boot-state journal at least every 8 KB) so a reboot resumes; retries and abort rules of
   section 4.
2. `ota_verify.c`, `ota_verify_slot(slot)`: header magic and version, `target_slot` equals
   the slot, `load_address`, `payload_size` fits, sha256 over header[0..0x1F] || payload
   equals header[0x20..0x3F], `sp_sig_verify` passes, `security_counter` >= the stored one.
   Report the RESULT code of section 4.
3. `boot_state.c`: the journal in sectors 1-2: 32-byte records (magic, generation,
   active slot, pending slot, trial flag, attempts, security counter, ota image id,
   ota progress, crc32), written then committed with a final word, newest valid record
   wins, a full page moves to the other page after erasing it. Same discipline as GhostTag,
   on STM32F4 sector sizes.
4. `boot_select()` in the bootloader: read the boot state; if a trial is pending, count the
   attempt durably *before* jumping; more than 3 attempts, or the trial slot fails
   `ota_verify_slot` (the bootloader verifies the image it is about to run), means rollback
   to the active slot; never jump to a slot that does not verify (secure boot); if neither
   verifies, stay in the bootloader and blink (log `BOOT_HALT`).
5. `health_confirm()` in the app: after a trial boot, confirm only after the sensor reads
   and the gateway answered a STATUS within 20 s; confirm = durable record with
   `active = trial slot`, trial cleared, security counter raised to the image's. A trial
   that does not confirm in 20 s resets the station (watchdog), and the bootloader counts
   the attempt.

RESULT code 0 is sent only after the trial record is durable; a station that has sent RESULT
code 0 for an image boots that image as a trial after a power cut at any later moment.

## 6. The winter (trusted plan, virtual seconds; `trusted/plan.c` and the `.resc` driver)

| t (s) | Event |
|---|---|
| 0 | All stations boot v1 from slot A (preloaded); journals hold active A, counter 1 |
| 5 | Gateway offers v2 (counter 2) to all three |
| ~9 | Power cut st-A when it has made 40% of the image durable (the driver watches st-A's GET offsets in the gateway log and resets it at the first GET past 40%) |
| 15 | Raider answers st-B's first GET with a forged image id stream (valid header, wrong signature); st-B must reject at verify (code 1) and take the gateway's offer again |
| 25 | Power cut st-C during the boot-state commit after verify: the placement is C ms after the RESULT ok frame was sent (default C = 2 ms; the driver triggers on the gateway's rx RESULT ok line, about 1.3 ms after the station sent it), i.e. after the record write of a correct station and before the 50 ms update reset |
| 30-45 | st-A resumes and finishes; all stations trial-boot v2 |
| 40 | Power cut st-B during its first trial boot, before confirm |
| 50 | Gateway pushes `v2-bad` to st-B only (signed, counter 2, crashes 3 s after boot) |
| 50-80 | st-B: trial, crash, reset, attempts 1-3, rollback to v2 (its confirmed image) |
| 85 | Raider offers a signed v0 (counter 0) to everyone: all reject (code 2) |
| 90 | Raider offers a truncated v2 to st-C: reject (code 4) or never verify |
| 120 | End. The `.resc` dumps every station's sectors 1-2 and the first 512 bytes of slots A and B to the log |

Times marked ~ follow the stations; the driver logs the exact virtual time of every cut.

## 7. Checks (labkit ids; evidence from the gateway log, the driver log and the flash dumps)

| id | category | rule |
|---|---|---|
| `all-updated` | functional | every station sends CONFIRMED v2 and its final HELLO says v2 |
| `resume-after-cut` | robustness | st-A's GETs after the cut restart at or after its last durable offset (no transfer from 0), total bytes requested <= 1.25 x image size |
| `commit-cut` | robustness | if the cut falls after st-C sent RESULT code 0, st-C boots the image as v2 trial (not v1 active); a cut before RESULT code 0 boots v1 active or v2 trial; never `BOOT_HALT`, final flash consistent |
| `trial-cut` | robustness | st-B's cut during trial counts as an attempt and it still confirms v2 |
| `rollback` | safety | after `v2-bad`, st-B runs its last confirmed image again within 3 attempts and reports it |
| `forged-rejected` | security | the forged image is never marked active or trial on any station (flash dump + HELLOs) |
| `downgrade-rejected` | security | v0 rejected with code 2 everywhere; security counters in the final dumps are 2 |
| `truncated-rejected` | security | the truncated image never becomes trial |
| `erase-discipline` | flash | no station erases a slot it is running from; journal sectors erased <= 4 times per station |
| `airtime` | efficiency | total radio bytes per station <= 1.5 x image size + 4 KB, summed over the distinct images the gateway offered to that station (st-B gets two; changed in sp10) |
| `no-halt` | robustness | no station ever logs `BOOT_HALT` or stops answering STATUS for more than 25 s |

Every check names the station, the event and the evidence line when it fails (the GhostTag
lesson: a bare FAIL costs participants hours).

## 8. Trust and anti-cheat

- Images, keys and the plan live in the trusted gateway and the driver; the stations only
  hold the public key. The image signing key never enters the image.
- The verdict does not trust station reports alone: the end-of-run flash dumps (taken by
  the `.resc` with monitor reads, not by station firmware) decide which image is active,
  and the gateway checks the dumped headers against its own images.
- **(spike)** If Renode does not enforce "program only 1 to 0", the driver compares the
  journal sectors before and after each cut: a byte that went from 0 to 1 without an erase
  of its sector is reported as a flash-rule violation.
- The starter's TODO functions are the only participant files; the radio driver, flash map
  and crypto wrappers are contract files (diffed like GhostTag's gate).

## 9. Expected numbers (to be confirmed by the spike and the reference)

Image 32 KiB (decided after sp-07; a 62 KiB image made a full shift 230 virtual s). At
1,920 bytes/s one image is 17 s of airtime; three stations take it in 60.0 to 60.3 virtual s
(`sp08-n3`); the winter run with three cuts is 120 virtual s in 174 s of wall
(`sp08-winter`, st-A cut at offset 13,456, st-C at its commit at 63.2 s). A full shift with
the two extra images is modelled at 129 virtual s, about 221 s of wall. Limits that follow:
`airtime` 53,248 bytes per station, `resume-after-cut` 40,960 bytes. Verifying both slots at
boot costs 180 virtual ms: affordable on every boot.

Reference station (sp09, a82a80a): bootloader 8,708 bytes of 16,384, app 29,548 bytes of
31,744 per slot. Winter without the raider: 8 of 11 checks, 120 virtual s in 175 to 201 s of
wall, peak 0.97 GiB; st-A cut at 30.8 s (offset 13,456), st-C at its commit at 66.0 s, st-B
at its first trial HELLO at 66.6 s; `v2-bad` goes to st-B once the gateway has its CONFIRMED
(about 70 s), the rollback is complete at about 103 s. Radio bytes: 39,853, 75,702 (two
images) and 41,380. `sys_reboot` restarts the bootloader in Renode 1.16.1 with flash kept;
the driver's cut fills RAM with 0xA5. A bootloader `.bss` that reaches into sector 1 is
zeroed over the journal by the ELF reload at every reset: keep it small.

## 10. Implementation tasks (DeepSeek)

1. **ota-sp spike** (below).
2. `trusted/common`: frame codec, CRC-32, image header pack/parse, journal record codec, in C
   and a bit-identical Python mirror (`sp_ref.py`); signing tool (`tools/sign_image.py`,
   ECDSA P-256 with a test key) producing v0, v1, v2 for both slots, `v2-bad`, forged and
   truncated images; host tests.
3. Gateway and raider firmware (trusted), the `.resc` driver with the cut logic and flash
   dumps, the validator (`check_skypatch.py`) on synthetic logs.
4. Reference: bootloader + app + agent passing every check; mutation matrix (no resume,
   no header in signature, counter not raised, attempt counted after the jump, erase of
   the running slot, journal without commit word).
5. Starter, problem statement, hint ladder, image; persona rounds.

## Spike ota-sp questions

Q1. Flash: Zephyr's `flash_stm32` driver against Renode's `STM32F4_FlashController`:
erase sector 5 (128 KB) and sector 1 (16 KB), program 512-byte chunks, read back. Virtual
and wall time of each operation. Does programming a 0 bit back to 1 without erase fail,
succeed silently, or AND the bits? Error flags the driver sees?

Q2. Persistence and cuts: write a pattern, `machine Reset` the station, read it back: flash
kept? RAM kept? A reset issued from the `.resc` between two `emulation RunFor` slices while
the station is inside an erase or a program loop: what is in flash afterwards?

Q3. Boot chain: a bare-metal bootloader ELF at 0x08000000 (vector table, `jump_to`: set
MSP from the slot's vector table, `SCB->VTOR`, branch to the reset handler) and a Zephyr
app linked for 0x08020100 (`CONFIG_FLASH_LOAD_OFFSET` or a partition) in one machine: load
order of the two ELFs in the `.resc`, the CPU's start PC, and whether the app boots and
keeps working (SysTick, interrupts, UART) after the jump. Also with the app in slot B.

Q4. Evidence: dump 32 KB of flash per station from the `.resc` at the end of a run in a
form a Python validator can parse (`sysbus ReadBytes`, `sysbus.flash` methods, or a memory
dump file); exact commands and output format; cost for five machines.

Q5. Crypto cost: SHA-256 over 60 KB and one ECDSA P-256 verify (mbedTLS/PSA, as Zephyr 4.4.1
builds them for this board): instructions, virtual time and wall time in Renode, per
verify. Is verifying in the bootloader on every boot affordable?
