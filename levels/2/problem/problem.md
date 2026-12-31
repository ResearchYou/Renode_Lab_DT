# CargoLog, level 2: a chip that wears

**This statement is the standard.** The unit, chip, rules and numbers are the lab's own.

## Story

A refrigerated container's recorder stores pages on a raw SPI flash chip. A crane lifts the container whenever it likes, cutting the supply in the middle of whatever the chip is doing. The chip has bad places, grows new ones, and now and then changes a bit by itself. At the end of the trip a depot reads the chip with its own reader. You write the layer that keeps the pages safe, over a trip long enough that old space must be used again.

## What you get

| File in `firmware/` | What is in it |
|---|---|
| yours: `src/cl_pure.c` | five functions that only compute |
| yours: `src/cl_flash.c`, `src/cl_flash.h` | the chip's driver; its interface is yours to change |
| yours: `src/cl_ftl.c` | `cl_start`, `cl_write`, `cl_read` |
| given: `include/`, `src/main.c`, `src/cl_bench.c`, build files, `tests/` | headers, request loop, bench registers, sample suite |

The grader builds its own copy of the given files plus your four; nothing else of yours reaches the build. The grader also compiles `cl_pure.c` on its host without Zephyr: include only `cl_pure.h`, `cl.h` and standard C headers.

The starter is a working level 1 solution with `TODO(level 2)` comments in `cl_ftl.c`. Before any change it passes every check but `answers` and `double` (28 of 33 points).

`main.c` calls `cl_bench_init`, `cl_start`, `cl_bench_ready`, then serves one request at a time through `cl_write` or `cl_read`. All run in the main thread (4096-byte stack), so yours may sleep.

| Prototype | By; what it does; may it wait? |
|---|---|
| `void cl_bench_init(void)` | given; sets up the interrupt; no |
| `void cl_start(void)` | you; gets ready from what the chip holds; yes |
| `void cl_bench_ready(void)` | given; requests may come; no |
| `void cl_bench_wait(struct cl_request *req)` | given; fetches the next request; yes |
| `enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA])` | you; stores page `lpn` (0..95); yes, also to make room |
| `enum cl_status cl_read(uint16_t lpn, uint8_t data[CL_DATA])` | you; gives back page `lpn`; yes |
| `void cl_bench_answer(uint32_t n, enum cl_status status, const uint8_t data[CL_DATA])` | given; sends your answer, `data` only with `CL_DATA_OK`; no |

The answers of `enum cl_status` at level 2:

| Answer | Meaning |
|---|---|
| `CL_DONE` | to a write: the data is now stored on the chip |
| `CL_DATA_OK` | to a read: `data` holds the page's 192 bytes |
| `CL_EMPTY` | to a read: this page number was never stored |
| `CL_DAMAGED` | to a read: two bits of the stored page changed, it cannot be given back |
| `CL_FULL` | no room left; with 96 pages never right |

## Terms

- **logical page**: one of the 96 pages of 192 bytes that the recorder stores, numbered 0..95 (`lpn`).
- **physical page**: one of the 256 places of 256 bytes on the chip, numbered 0..255.
- **sector**: 16 physical pages that can only be erased together; sector s holds physical pages 16s to 16s+15.
- **erase**: setting every bit of a sector to 1.
- **program**: writing into one physical page, which can only turn bits from 1 to 0.
- **blank**: said of a physical page whose 256 bytes are all `FF`.
- **live page**: the physical page that holds the newest copy of a logical page.
- **stale page**: a physical page that is not blank and is no live page (an old copy, or junk).
- **map**: your table in RAM that says where the live page of each logical page is.
- **sequence number**: a 32-bit number stored with each copy, which tells which copy is newer.
- **mark**: byte 255 of page 0 of a sector with a value other than `FF`, which says that the sector is bad.
- **factory-bad sector**: a sector that is already bad, and marked, when the chip arrives.
- **power cut**: the supply going away at once, and coming back.
- **cold start**: the processor starting from nothing, at power-on and after every power cut.
- **mount**: what `cl_start` does after a cold start: reading the chip and rebuilding the map.
- **acknowledged write**: a write that your firmware has answered `done`.
- **flip**: a stored bit changing by itself.
- **code word**: the 16 bits in bytes 248..249 of a stored page that let one flip be put right.
- **depot**: the station at the end of the trip, which reads the chip with its own reader.
- **collection**: copying the live pages of a sector elsewhere, so that the sector can be erased and used again.
- **victim**: the sector that a collection empties.
- **spare sector**: a good sector without live pages, kept in hand so that a collection has somewhere to copy to.
- **fail bit**: bit 2 of the chip's status, set when the last program or erase failed.
- **retire**: marking a sector that failed and never programming or erasing it again.

## The chip CN128

It has 16 sectors of 16 pages of 256 bytes (64 KiB), on `spi1` (devicetree node `cn128`, SPI mode 0, chip select PA4). An address is 3 bytes, most significant first: physical page x 256. A frame runs from chip select low to high; the command takes effect at its end.

| Command | Frame | Effect |
|---|---|---|
| `9F` read id | 1 byte out, 3 in | `4E 12 10` |
| `05` read status | 1 out, 1 in | the status byte |
| `06` write enable | exactly 1 byte | needed before each program and each erase |
| `03` read | 4 out (command, address), then as many in as you like | runs on into the following pages; wraps at 64 KiB |
| `02` page program | 4 out + 256 data = 260 bytes, address on a page boundary | clears bits; busy 400 us typical, 3 ms longest |
| `20` sector erase | exactly 4 bytes, any address inside the sector | the sector becomes all `FF`; busy 5 ms typical, 400 ms longest |

Status byte: bit 0 = busy, bit 1 = write enabled, bit 2 = fail (the last program or erase failed; it shows from the end of that operation until the next one starts). Write enabled is cleared when the operation ends.

The array changes when the busy time ends, not before. While busy the chip serves only `05`; other commands are ignored and a read returns `FF`. Also ignored, with no sign but a `chip.log` line: `02` or `20` without a `06` before it, `06`, `02` or `20` of another length, `02` whose address is not on a page boundary, and unknown commands.

A sector is **marked** if byte 255 of its page 0 is not `FF`. To mark a sector, program its page 0 with `FF` in all bytes except byte 255 = `00`. A factory-bad sector is marked and must be neither programmed nor erased: an erase loses the mark, and a program into it leaves junk without setting the fail bit.

A sector can also go bad in use. From then on each of its programs and erases ends with the fail bit set; you find out at the first one. A failed program leaves junk in that page the first time and writes nothing later; a failed erase leaves the sector as it was. Its other pages can still be read, so its live pages are not lost. Mark it: the mark's program is allowed on a page that is not blank, the chip performs it on a failed sector too, and it clears only byte 255, so the rest of page 0 stays. It is the one program allowed on a page that is not blank.

## What a power cut leaves

Only the chip survives. This lab writes the processor's flash anew at every cold start, overwrites all RAM and clears the RTC's backup registers; a real board would keep its flash and, with a battery, those registers.

A cut comes at one of these moments:

- **inside a program**: the first n bytes of the 256 are written (n from 0 to 256) and nothing else;
- **inside an erase**: every page of the sector is unreadable: none is blank and none decodes (see the page format); byte 255 of page 0 is as it was;
- **between two requests**, right after an answer.

A cut can fall inside any program or erase, also one that `cl_start` makes.

A page cut after 0 bytes is still blank. After 4 to 200 bytes of a packed page it does not decode, and `cl_check` must say `CL_BAD`. After 202 to 249 bytes the CRC is complete but the code word is not: whether such a page decodes hangs on the data, and the depot's rule (below) decides. `cl_check` must decide the same, or your reads and the depot take different copies. After 1 to 3 or 201 bytes this statement promises nothing. After 250 bytes or more the whole page is there, because bytes 250..255 are `FF`.

A write that was cut before its answer reads old or new, whole; the first read afterwards fixes which.

A reset your firmware asks for is no cut: the chip keeps its supply and the open request counts as not answered.

## Flips

A flip happens only in bytes 0..249 of a page that was programmed completely: at most two bits per page. The bench flips every copy that carries the highest sequence number of that logical page. The flipped bits stay on the chip; a program can only clear bits, so nothing is repaired in place.

With two flips the supply stays on, and no sector goes bad, until the next completed write of that logical page. After a cut inside a program or an erase, or a sector going bad, at least 40 page programs pass before the next such cut or failure.

**What a level 2 run does.** 802 writes on a chip of 256 pages; 1 factory-bad sector; 2 sectors go bad (one at a program early on, one at an erase); cuts inside programs, inside erases and between requests; 6 single flips (two of them followed by a cut before anything reads the page) and 4 double flips, each read and then written. After every cut and at the end the bench reads all 96 logical pages.

## The page format

Each copy of a logical page is one physical page. All numbers are little endian. The depot reads this format, so it is fixed.

| Bytes | Content |
|---|---|
| 0..1 | logical page number, 0..95 |
| 2..5 | sequence number |
| 6..197 | the 192 data bytes |
| 198..201 | CRC-32 of bytes 0..197 |
| 202..247 | `FF` |
| 248..249 | code word over bytes 0..247 |
| 250..255 | `FF`; byte 255 of page 0 of a sector is the mark |

CRC-32 is the IEEE one: reflected, polynomial `0xEDB88320`, start value `FFFFFFFF`, result inverted. The CRC-32 of the nine characters `123456789` is `CBF43926`. The mark is covered by neither CRC nor code word, so a marked page 0 still decodes.

**The depot's rule.** The code word speaks first. If it finds two flips, or one at a position that no bit has, the page does not decode, even if its CRC matches as the bytes stand. If it finds one, that bit is put right, whichever it is. Then the page *decodes* if its CRC matches and its page number is below 96. Nothing else is looked at (not bytes 202..247, not 250..255, not bits 12..15 of the code word). For each logical page the depot takes, among all physical pages that decode, the one with the highest sequence number, **marked sectors included**. It compares the numbers as plain unsigned values, so count upward and do not let them wrap; of two equal numbers it takes one, and which is not promised. What your reads answer after a cut must be what the depot would read.

## The code word

Take bytes 0..247 as 1984 *protected bits*: bit i is bit (i mod 8) of byte (i / 8, rounded down). In order, the protected bits get the positions 3, 5, 6, 7, 9, ...: the whole numbers from 3 up that are no power of two.

<!-- example E2 -->
| Protected bit | Position |
|---:|---:|
| 0 | 3 |
| 1 | 5 |
| 2 | 6 |
| 3 | 7 |
| 4 | 9 |
| 5 | 10 |
| 6 | 11 |
| 1983 | 1995 |

The code word has:

- bits 0..10, the check bits: the XOR of the positions of all protected bits that are 1;
- bit 11: chosen so that the number of ones in the protected bits, the check bits and bit 11 together is even;
- bits 12..15: 1.

Byte 248 holds its low half, byte 249 its high half. By hand, bits 0 and 1 set: 3 XOR 5 is 6, so check bits 1 and 2 are set; four ones is even, so bit 11 is 0: `F006`. This Hamming code with a parity bit corrects one flipped bit and detects two.

<!-- example E1 -->
| Protected bits set | `cl_code` |
|---|---|
| none | `F000` |
| bit 0 | `F803` |
| bit 1 | `F805` |
| bits 0 and 1 | `F006` |
| bit 4 | `F809` |
| bit 1983 | `FFCB` |

### A packed page

<!-- example E3 -->
Page number 5, sequence number 7, data bytes 0, 1, 2, ... 191. Three rows of the 256 bytes (offset in hex):

```text
0000: 05 00 07 00 00 00 00 01 02 03 04 05 06 07 08 09
00c0: BA BB BC BD BE BF 80 AA 38 DE FF FF FF FF FF FF
00f0: FF FF FF FF FF FF FF FF 65 F1 FF FF FF FF FF FF
```

## The pure functions

The grader's host suite (235 cases, drawn anew each run) judges these facts and nothing else. A *place* is a bit of bytes 0..247 or one of bits 0..11 of the code word.

| Prototype | What it returns | Not judged |
|---|---|---|
| `uint16_t cl_code(const uint8_t prot[248])` | the whole 16-bit code word of any 248 bytes, bits 12..15 set | |
| `enum cl_fix cl_correct(uint8_t page[CL_PAGE])` | for a packed page: `CL_CLEAN`, bytes 0..249 unchanged; with one place flipped: `CL_CORRECTED`, bytes 0..247 as packed | whether it repairs the code word too; two flips (`cl_check` judges them); flips anywhere else; blank and torn pages |
| `void cl_pack(uint8_t page[CL_PAGE], uint16_t lpn, uint32_t seq, const uint8_t data[CL_DATA])` | all 256 bytes of the page format, for page numbers 0..95, any sequence number and data | a page number from 96 on |
| `enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)` | `CL_BLANK`: 256 bytes `FF`. `CL_GOOD`, with `*lpn`, `*seq` and bytes 6..197 of `page` as packed: a packed page, also with one place flipped or byte 255 = `00`. Two places flipped: `CL_BAD`, or `CL_GOOD` all right. `CL_BAD`: only the first 4 to 200 bytes of a packed page, the rest `FF`; junk in bytes 0..249; a right code word over a wrong CRC; a packed page with number 96 or more. `FF` but byte 255 = `00`: anything but `CL_GOOD`. A page cut after 202 to 249 bytes: `CL_GOOD` or `CL_BAD`, as the depot's rule says | a page cut after 1 to 3 or after 201 bytes; what `*lpn`, `*seq` and `page` hold when it is not `CL_GOOD` |
| `bool cl_newer(uint32_t seq, bool have, uint32_t have_seq)` | `true` if `have` is false; else whether `seq` is higher than `have_seq`, where they differ by less than 2^31 | equal numbers (two copies of the same data); larger differences |

| Value | Meaning |
|---|---|
| `CL_CLEAN` | `cl_correct`: nothing was wrong |
| `CL_CORRECTED` | `cl_correct`: one flipped place; data now right |
| `CL_BROKEN` | `cl_correct`: more wrong than it can repair |
| `CL_BLANK` | `cl_check`: all 256 bytes are `FF` |
| `CL_GOOD` | `cl_check`: the page decodes, fields are right |
| `CL_BAD` | `cl_check`: neither blank nor decodable |

<!-- example E4 -->
| Call | Returns |
|---|---|
| `cl_newer(0, false, 0)` | true |
| `cl_newer(6, true, 5)` | true |
| `cl_newer(4, true, 5)` | false |
| `cl_newer(4000000000, true, 2000000000)` | true |

<!-- example E5 -->
| Page | What it is | `cl_check` returns |
|---|---|---|
| blank | 256 bytes `FF` | `CL_BLANK` |
| packed | the page of E3 | `CL_GOOD`, number 5, sequence number 7 |
| one flip | E3 with bit 0 of byte 10 flipped | `CL_GOOD`, data as packed |
| two flips | E3 with bit 0 of byte 10 and bit 1 of byte 20 flipped | `CL_BAD`, or `CL_GOOD` with all right |
| cut | the first 100 bytes of E3, the rest `FF` | `CL_BAD` |
| cut late | the first 249 bytes of E3, the rest `FF` | `CL_BAD`: the CRC matches, but the torn code word names one flip in a data bit, and with that bit changed the CRC is wrong |

## The rules

Rules are measured on the bench's log and on the chip's final content.

| Rule | What must hold | Limit; from what to what | Check |
|---|---|---|---|
| R1 | every write is answered `done`; with at most 96 logical pages `full` is never right | exact; each write, its `REQ` to its `ANS` | `answers` |
| R2 | when `done` is answered the chip already holds a page that decodes to this number and data | exact; at the `ANS` | `stored` |
| R3 | a read returns the last acknowledged write, or `empty` if there was none, also after cuts | exact; from that write's `ANS` to each later read | `durable` |
| R4 | a write cut before its answer reads old or new, whole, and stays so | exact; from the cut, through the first read, to the next acknowledged write of that page | `torn` |
| R5 | one flipped bit is put right | exact; from the flip (`FLIP`) to every later read of that page | `correct` |
| R6 | no program of a page that is not blank (the mark excepted) | exact; at each program command, whole run | `program-once` |
| R7 | a marked sector is neither programmed nor erased (marking excepted) | exact; at each program and erase command | `marks` |
| R8 | at the end the depot reads the last acknowledged writes (old or new for a cut write that no read has fixed) | exact; the chip at `END` | `image` |
| R9 | the pure functions pass the host suite | exact; before the run | `host-tests` |
| R10 | two flipped bits: `damaged` or the right data, never wrong data and never `empty` | exact; from the `FLIP` to the next write of that page answered `done` | `double` |
| R11 | a sector that failed is marked before the next answer and not used again | before the next `ANS` after the failing `PDONE` or `EDONE`; a cut in between excuses; "not used": no program or erase of it after it failed, the mark excepted | `retire` |
| R12 | every request is answered within 400 ms | 400 ms; from its `REQ` to its `ANS` | `answer-time` |
| R13 | at most 250 erase commands | 250; all `ERASE` lines of the whole run | `erases` |

Limits of every run:

- A request that is not answered is dropped after 2 s, counts as not answered, and three in a row end the requests of the run (`GIVEUP`; every run check but `run-completes` then fails).
- After 60 s of virtual time the bench stops asking, with the same effect.
- `cl_start` should return within 1 s of the cold start: if you do not declare ready by then, the bench offers requests anyway.
- A run is stopped after 230 s of processor time: `run-completes` fails if it had not reached half its plan, else the run is void. Sleep while the chip is busy (`k_sleep`, rounded up to a 500 us tick).
- A run that hits the wall clock limit of 690 s is void and is run again.

Three facts about room and copies:

- A cut inside a collection uses up room, so one spare sector is too few.
- A half-filled sector left behind at a cut is room too.
- A design that keeps sequence numbers in copies can meet two equal copies after a cut.

**Free:** where a page goes; which sector is collected and when; how much spare is kept; whether copies keep or take a new sequence number; whether they are copied corrected or as they are; rewriting a corrected page; resuming a half-filled sector after a cut or starting a fresh one; moving pages out of a sector that went bad; every RAM structure.

## The checks

| Check | Points | Asks |
|---|---:|---|
| `build` | 1 | the firmware builds |
| `host-tests` | 1 | R9: all host cases right |
| `trusted-inputs` | 1 | building and testing your code changed none of the grader's own files, the harness |
| `run-completes` | 1 | the run ends properly: the bench's 100 ms time stamps and `END`, Renode's exit and the script's closing line (marker) |
| `answers` | 3 | R1; every request answered |
| `stored` | 3 | R2 |
| `program-once` | 2 | R6 |
| `marks` | 2 | R7 |
| `durable` | 3 | R3 |
| `torn` | 2 | R4 |
| `correct` | 2 | R5 |
| `image` | 3 | R8 |
| `retire` | 3 | R11 |
| `double` | 2 | R10 |
| `erases` | 2 | R13 |
| `answer-time` | 2 | R12 |

33 points in all. A red `build`, `host-tests` or `trusted-inputs` ends the run; the rest is "not run". Read the report from the top, in this order; one fault can fail several checks. A wrong read is charged by what preceded it: `double`, `torn`, `correct`, `durable` or, with no cut before, `answers`. In the messages "page N" is the logical page, except in `program-once`, where it is the physical page.

## How to run

- Host tests: `bash firmware/tests/run.sh` (`CC=clang` if there is no `cc`) runs known answers; the grader asks other values.
- Grader: the **Run** button of the IDE panel; each run draws a new seed.
- Results in `challenge/output`: `report.html` (shown in the panel), `cargo.log`, `build.log`, `host_tests.log`, `chip.log`, `image.bin`.

Only the bench writes `cargo.log`; console output is not judged. A line is `<virtual us> KIND fields`. From a level 1 run (not adjacent):

```text
0 MODEL cargolog 1 level=1 seed=1
83707 READY
84707 REQ n=1 i=0 op=W lpn=59 crc=1165276566
85108 PROG page=0 blank=1 mark=0 bad=0
85508 PDONE page=0 fail=0
85710 ANS n=1 st=done crc=1165276566 stored=1
100000 STAMP
1312608 FLIP lpn=74 bits=1 field=lpn
1428762 CUT during=idle
1800000 END
```

Erase lines, from a level 2 run (a cut inside an erase leaves no `EDONE`):

```text
997840 EDONE sector=1 fail=0
1947175 ERASE sector=14 used=1 bad=0
1949675 CUT during=erase
```

- `REQ`: number `n`, script index `i` (-1: a read-back), `op`, logical page `lpn`, CRC-32 of the data (0 for a read).
- `ANS`: `st` = `done`, `data`, `empty`, `damaged` or `full`; `crc` of the data (0: none); `stored=1`: the chip holds a write (reads: always 1).
- `PROG`, `PDONE`: physical `page`; `blank` before; `mark`: the mark's program; `bad`: sector marked; `fail` bit.
- `ERASE`, `EDONE`: `sector`; `used`: not all blank; `bad`: marked; `fail`.
- `CUT`: a cut program has no `PDONE`. `BOOT`: supply back. `STAMP`: the clock. `GIVEUP`: the bench stopped asking. `SELFRESET`: your firmware reset the processor.

### One write cut in its program

<!-- example E6 -->

Page 7 had been acknowledged; its next write is cut. The read after the restart fixes the page: its `crc` is that of the old write.

```text
293208 REQ n=104 i=103 op=W lpn=7 crc=3297340155
294208 ANS n=104 st=done crc=3297340155 stored=1
365605 REQ n=141 i=140 op=W lpn=7 crc=876359579
366004 PROG page=143 blank=1 mark=0 bad=0
366204 CUT during=prog
366300 BOOT
458133 READY
468923 REQ n=149 i=-1 op=R lpn=7 crc=0
469322 ANS n=149 st=data crc=3297340155 stored=1
```

### One sector going bad

<!-- example E7 -->
A program fails (`fail=1`); the firmware marks the sector, writes the data elsewhere and only then answers.

```text
233209 REQ n=75 i=74 op=W lpn=83 crc=2767243934
233607 PROG page=74 blank=1 mark=0 bad=0
234007 PDONE page=74 fail=1
234499 PROG page=64 blank=0 mark=1 bad=0
234899 PDONE page=64 fail=0
235597 PROG page=80 blank=1 mark=0 bad=0
235997 PDONE page=80 fail=0
236209 ANS n=75 st=done crc=2767243934 stored=1
```

## What the twin cannot see

No SPI time on the wire, retention, read disturb, wear beyond the drawn failures, half-programmed cells, bits that read differently twice after a cut erase, varying busy times or supply ramps.

## Where to start

1. Run the starter and read its report: `answers` and `double` are red. `retire`, `erases` and `answer-time` are green only as long as your new code keeps them so.
2. Make room: collection of stale space, so that no write is answered `full`. Turns `answers` green, and `double` with it if reads stay right (`double` is red in the starter because of the `full`).
3. Treat the fail bit after an erase as after a program, and retire the sector. Keeps `retire` green once you erase.
4. Think through a cut at every point of a collection, and through a second run over the same sectors: `durable`, `torn`, `image` and `program-once` must stay green, and so must `answers` with new seeds.
5. Watch the counts: `erases` (R13) and `answer-time` (R12).
