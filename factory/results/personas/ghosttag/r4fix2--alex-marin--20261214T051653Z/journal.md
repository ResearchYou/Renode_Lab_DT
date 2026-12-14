# Journal

## Notes to self (cheat sheet, not part of the log)

- Editable file only: `firmware/ghost_protocol.c`. Contract files are byte-compared.
- Journal layout: record 36 bytes. 0 = stamp byte, 1 = timer word,
  2..3 links, 4..19 key, 20 edition, 21..24 epoch, 25..28 resume,
  29..31 erase count, 32 CRC, 33..35 footer, 36 commit word.
- Start byte (0): `start value | stamp bits`; page 1 record start = `0xc0 | stamp`,
  page 0 start = `0x80 | 0x10 | land low`, timer word 1 = `0xd0 | land high |
  strip 0x10 | claim 0x20`. The record's own land low is in the start byte of the
  record *below*, the first record of a copy carries it itself.
- Scan: from the end, page 1 down; slug/a/"footer only" handling; cage bits
  `raw[12] >> 5` hold the slot's start value so a torn footer is told apart.
- `settle()` leaves: fresh flash = page 1 claim, held copy stripped, page 0 claim
  carried on, older copy restarted on page 0.
- Command is `run-twin`, `run-twin --last` is free.

## Block 10, start (~min 380)
Doing: the start-byte scheme rewrite is half in. The scan now reads a start
byte as "start value + stamp + land low", `start_of_record` exists twice, and
`append_record`/`fixed_footer` still write the older "start = value with the
land baked in" bytes. Reconciling: one owner per byte, dead helpers out.
Expect: compiles, then a first run tells me which of the layout rules I got
wrong.
Feeling: confidence 2/5, frustration 4/5. The file is a mess and I have no
shell here, only `check` between blocks.
Next: clear the compile, then attack lines.

## Block 10, end (~min 420)
Did: rewrote the byte layout owner. The start byte is now "segment value +
land low + stamp" (page 1: leaf `0xd8`, land above the stamp; page 0: leaf
`0x80`, no land), the timer word keeps the land high, the strip (bit 4) and
the claim (bit 5) over `0xd0`; the magic word carries no land any more and the
wipe's start-byte clearing moved to the commit word 36. `start_value` went back
to the frozen `0x80`/`0xc0` shape with the offset in `slot`, `open_jump` builds
its start byte out of it, `settle` writes `0xc7` / `0x80|0x17`, the turn pair
is `0x80|0x17` twice. The scan decodes the land out of start byte + timer
bits 0-1 again. Dead helpers (`grid`, `start_cage`, `start_at`, `flag`) gone,
`markers` bit 2 became bit 4, `claimed` replaced by `claiming`.
Expect: compiles; then the sample tests tell me if the layout holds at all.
Feeling: confidence 2/5, frustration 4/5. I changed most of the file in one
block and cannot compile in between, so the first check will be a wall of
errors. This is not how I normally work.
Next: fix the compile, then run and look at real failures. Only then the
remaining attacks.

BLOCK DONE