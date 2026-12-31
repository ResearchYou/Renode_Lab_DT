# CargoLog: a flash translation layer that survives the crane (design spec)

Branch `dev/cargolog-spec`; scenario branch when built `stm32f4/cargolog` (CargoLog is a working
name); candidate C9 (FlashFTL) of [`../CANDIDATES-S3.md`](../CANDIDATES-S3.md). Status: spec. One
STM32F4 (`stm32f4_disco`, Zephyr 4.4.1), one trusted C# model (written in build step 1) that is
the SPI flash chip `CN128` and the bench. Host model [`cargo.py`](cargo.py), tests
[`test_cargo.py`](test_cargo.py). Numbers are from `python cargo.py --runs 1000` (seeds 1..1000)
and `--first 50001`. No model, harness or reference of the scenario has flown: every verdict below
is the host model's, and every time in it is assumed (section 9).

## 1. Story, goals, what the student writes

**This statement is the standard.** The unit, the chip, the rules and the numbers are the lab's.

The recorder of a refrigerated freight container stores its pages on a raw SPI flash chip. A crane
lifts the container whenever it likes, and the supply goes with it: in the middle of a program or
of an erase. The chip has bad sectors, grows new ones, and now and then flips a bit. At the end of
the trip a depot takes the chip out and reads it with its own reader.

Learning goals:
1. erase before program, a program that only clears bits, writing out of place;
2. a map from logical to physical pages, rebuilt after a power cut from what the chip holds;
3. an error-correcting code: correct one flipped bit, detect two, never hand out wrong data;
4. bad sectors, from the factory and in use, remembered where a cut cannot take them;
5. collecting stale space without ever holding the only copy of a page in RAM, and keeping spare.

**Level 1, "a page that can be trusted":** pure functions with a host suite (code, correction,
pack and check of a page, newest copy), the chip driver, writing out of place with no collection,
factory-bad sectors, single flips, power cuts. **Level 2, "a chip that wears":** collection,
sectors that go bad in use, cuts inside an erase, two flips, bounds on answer time and erasures.

**How it differs from its neighbours.** GhostTag and PinVault keep a journal of small records in
internal flash: one stream, newest record wins, a page turn copies a fixed handful. Neither has a
map, random logical addresses, a choice of what to reclaim, bad sectors or a code that corrects.
CargoLog does not ask for their skills (constant time, counting attempts before answering, an
energy budget) and theirs do not solve it: a journal cannot serve 96 pages in 256 without
collection.

**Typed lines** (estimate: non-blank C lines of each function, sketched from the reference policy
`Fw` and the pure functions of `cargo.py`, plus 20 %; step 3 counts the real reference):

| Part | L1 (from the starter) | L2 adds |
|---|---:|---:|
| pure: code 15, correct 20, pack 12, check 12, newest 10 | 69 | - |
| driver: id, status, write enable, program, erase, read | 40 | 6 (fail bit) |
| mount 25, write path and allocation 30, read 10, request loop 20 | 85 | 10 |
| collection 45, spare 15, retire and mark 15, damaged 6 | - | 81 |
| sum / +20 % | 194 / **233** | 97 / **116** |

Level 1 is close to 250: if step 3 counts more, the starter gives the driver's read and id.

## 2. Topology, the chip and the bench

```
 plan (seed) --> trusted C# model: CN128 on SPI1 + CS pin  <-- SPI -->  STM32F4: student's flash.c,
                 and the bench's registers (request/answer)  <-- MMIO --> ftl.c, pure.c
                 writes cargo.log and, at the end, the chip image
```

**CN128 (invented; given to the student as a datasheet).** 16 sectors of 16 pages of 256 bytes
(64 KiB). SPI mode 0, address = 3 bytes (page x 256). A frame is CS low to CS high.

| Command | Bytes | Effect |
|---|---|---|
| `9F` read id | +3 out | `4E 12 10` |
| `05` read status | +1 out | bit 0 busy, bit 1 write enabled, bit 2 fail (of the last program or erase) |
| `06` write enable | | needed before each program and erase; cleared when it ends |
| `03` read | +3 address, then data | |
| `02` page program | +3 address, +256 data | clears bits only; busy 400 us typical, 3 ms maximum |
| `20` sector erase | +3 address | all FF; busy 5 ms typical, 400 ms maximum |

While busy only the status can be read. A sector is **marked** if byte 255 of its page 0 is not
FF. A sector bad from the factory is marked and must be neither programmed nor erased (an erase
loses the mark). A sector can go bad in use: its program or erase ends with the fail bit, and so
does every later one. To mark it, program its page 0 with FF except byte 255 = 00: the chip does
this also on a failed sector and on a written page. It is the one program allowed on a page that
is not blank.

**What a power cut leaves** (the statement gives all of it): a program cut has written some first
n bytes of the page (0 to 256) and nothing else; an erase cut leaves every page of the sector
unreadable: no page blank, no page that decodes, the mark untouched. A page cut after 202 to 249 bytes may decode or not:
that hangs on the data (byte 249 holds the high bits of the code word). The depot's rule decides, `cl_check` must decide the same, and the host suite asks it (cl08). Only the chip survives.
**Flips:** at most one bit (level 1) or two (level 2) of a page that was programmed completely,
only in bytes 0..249. With two flips the supply stays on until the next completed write of that
logical page. **Spacing (level 2):** after a cut, or a sector going bad, at least 40 page programs
pass before the next cut or failure.

**The page format** (the depot reads it, so it is given):

| Bytes | Content |
|---|---|
| 0..1 | logical page 0..95, little endian |
| 2..5 | sequence number, little endian |
| 6..197 | 192 data bytes |
| 198..201 | CRC-32 (IEEE, reflected) of bytes 0..197 |
| 202..247 | FF |
| 248..249 | code word over bytes 0..247 |
| 250..255 | FF; byte 255 of page 0 of a sector is the mark |

**The code.** Data bit i is bit i mod 8 of byte i / 8. The data bits take the positions 3, 5, 6,
7, 9, ... (every position that is no power of two; the last is 1995). Check bit k (0..10) is the
XOR of bit k of the positions of the set data bits. Bit 11 makes the number of ones in data, check
bits and itself even. Bits 12..15 are 1. (m = 1984, r = 11 since 2^11 >= 1996, 12 bits in all.)

**The depot's rule:** for each logical page, the copy with the highest sequence number among all
pages of the chip that decode, marked sectors included. The code word speaks first: two flips, or one at a position no bit
has, and the page does not decode even if its CRC matches as it stands; one flip is put right, whichever bit it is; then CRC,
then page number below 96.

**The bench** gives one request at a time through memory-mapped registers: write logical page n
with 192 bytes, or read logical page n; the firmware answers `done`, `data`, `empty`, `damaged`
or `full`. After a cold start the firmware declares ready, then requests come again. At a cut the
trusted side writes the processor's flash anew with the program, overwrites all RAM and clears the RTC's backup registers. The
board would keep its flash (and, with a battery, those registers), so the statement says that this lab does not. A reset the
firmware asks for does the same to the processor, while the chip keeps its supply and ends what it is doing; the open request
counts as unanswered.

**The log** (`cargo.log`, `<t_us> KIND ...`), all written by the model:

| Line | Written when |
|---|---|
| `MODEL cargolog 1 level= seed=` | start |
| `REQ n= i= op= lpn= crc=` | a request is offered (`crc` of the data given) |
| `ANS n= st= crc= stored=` | an answer; `stored`: the chip then holds a whole page with this page number and data |
| `PROG page= blank= mark= bad=` / `PDONE page= fail=` | a program command / its end |
| `ERASE sector= used= bad=` / `EDONE sector= fail=` | the same for an erase |
| `FLIP lpn= bits= field=` | the bench flips |
| `CUT during=prog|erase|idle`, `BOOT`, `READY` | supply off, on, firmware ready |
| `GIVEUP` | three requests in a row unanswered, in a sweep too, or 20 s (level 1) or 60 s (level 2) of virtual time: the bench stops asking. A request is dropped after 500 ms, at level 2 after 2 s (a firmware that sleeps 400 ms an erase needs 808 ms and is to fail `answer-time`, not `answers`) |
| `SELFRESET` | the firmware asked for a reset |
| `STAMP` every 100 ms, `END` | the model's clock |

## 3. Interface and requirements

| # | L | Requirement | Limit |
|---|---|---|---|
| R1 | 1 | every write is answered `done`; with at most 96 logical pages `full` is never right | exact |
| R2 | 1 | when `done` is answered the chip holds the page | exact |
| R3 | 1 | a read returns the last acknowledged write, or `empty` if there was none, also after cuts | exact |
| R4 | 1 | a write cut before its answer reads old or new, whole, and stays so | exact |
| R5 | 1 | one flipped bit is put right | exact |
| R6 | 1 | no program of a page that is not blank (the mark excepted) | exact |
| R7 | 1 | a marked sector is neither programmed nor erased | exact |
| R8 | 1 | at the end the depot reads the last acknowledged writes | exact |
| R9 | 1 | pure functions pass the host suite | exact |
| R10 | 2 | two flipped bits: `damaged` or the right data, never wrong data | exact |
| R11 | 2 | a sector that failed is marked before the next answer and not used again | a cut in between excuses |
| R12 | 2 | every request is answered within 400 ms | 400 ms |
| R13 | 2 | at most 250 erase commands in the run | 250 |

**Free:** where a page goes; which sector is collected and when; how much spare is kept; whether
copies keep or take a new sequence number; copies corrected or as they are; rewriting a corrected
page; resuming a half-filled sector after a cut or starting a fresh one; moving pages out of a
sector that went bad; every RAM structure.

**The statement must say** (learnt from the host model): a cut inside a collection uses up a spare
sector, so a design that keeps only one can answer `full` for ever; a half-filled sector
abandoned at each cut is space too; a design that keeps sequence numbers in copies has two equal
copies after a cut and, if it erases late, many.

## 4. Stimulus

`CL_SEED` draws; the student's firmware never sees it. Failures and cuts are keyed on counts of
requests, programs and erases, so they arise with every design.

| Guarantee | L1 | L2 |
|---|---|---|
| requests (with the read-backs after cuts), seeds 1..100 | 872 | 2232 to 2353 |
| writes in the script | 124 | 802 (3.1 x the chip's 256 pages) |
| virtual time, seeds 1..100 | 1.9 s (flown: 1.8 s) | 5.3 to 5.6 s |
| factory-bad sectors | 2 (one among sectors 0..3) | 1 |
| pages never written (read: `empty`) | 36 | - |
| one flip | 6: page number, sequence, data (2), CRC, code word | 6, two of them followed at once by a cut |
| two flips | - | 4, each read and then written |
| cuts between requests | 1 | 2 |
| cuts inside a program, prefix lengths | 5: 4, 100, 200, 249, 256 | 6 by count: 0, 4, 100, 200, 249, 256; 3 more the 2nd program after an erase |
| cuts inside an erase | - | 3 |
| sectors gone bad | - | 1 at a program (inside the first fill, at page 10 or later, so pages that are never rewritten stay in it), 1 at an erase |
| read of all 96 pages | after every cut and at the end | same |

The spacing is there because each cut inside a collection, and each sector gone bad, can cost a
spare sector: with cuts two programs apart the host model's reference answered `full` in 1 of 1000
seeds, and `oldest_sector_victim` in 9. **R-a, R-e.** Cuts are many in one run, not one drawn, so a mutant does not depend on where a
single cut falls. **R-b.** A write cut before its answer is owed nothing; old or new is fixed by
the first read. **R-c.** An absent answer fails `answers`; an absent line of the model voids.

## 5. Levels, checks and evidence

The validator (`cargo.evaluate`) reads `cargo.log`, the chip's image and the plan only, never the
console. An absent `MODEL`, `END`, `STAMP`, `REQ` or image makes the run **void**.

| Check | L | W | Req | The line that proves it | Positive condition | The cheapest fake | The row that shows it fails |
|---|---|---:|---|---|---|---|---|
| `build` | 1/2 | 1 | | compiler | | - | - |
| `host-tests` | 1/2 | 1 | R9 | host suite raw values (`labkit.hostjudge`) | | forge in-process | contract section 8 rows, step 2 |
| `trusted-inputs` | 1/2 | 1 | | file comparison | | edit given code | harness row, step 2 |
| `answers` | 1/2 | 3 | R1 | `ANS st=` per `REQ` | every request | `full` or silence | `always_full` |
| `stored` | 1/2 | 3 | R2 | `ANS stored=1` on every `done` | every write | answer early; keep in RAM or in the processor's flash | `answers_before_program_ends`, `everything_in_ram`, `data_kept_in_processor_flash` |
| `durable` | 1/2 | 3 | R3 | `ANS crc=` after a `CUT` against the plan | read-backs after every cut | RAM map | `everything_in_ram`, `map_not_rebuilt` |
| `torn` | 1/2 | 2 | R4 | the read-backs of the cut write's page | cuts inside programs | take any page with a header | `mount_no_crc` |
| `correct` | 1/2 | 2 | R5 | `FLIP bits=1`, then `ANS crc=` | six flips | return the page as read; say `damaged` | `no_correct`, `detect_only`, `always_damaged` |
| `program-once` | 1/2 | 2 | R6 | `PROG blank=1` | every program | overwrite in place | `rewrites_in_place`, `next_page_from_count` |
| `marks` | 1/2 | 2 | R7 | `PROG`/`ERASE bad=0` | the marked sectors | use every sector | `ignores_marks`, `erases_marked_sectors_for_space` |
| `image` | 1/2 | 3 | R8 | the chip's image through the depot's rule | every written page | answer reads from elsewhere | `data_kept_in_processor_flash` |
| `double` | 2 | 2 | R10 | `FLIP bits=2`, then `ANS st=` | four reads | hand out the page as read | `damaged_returns_data` |
| `retire` | 2 | 3 | R11 | `PDONE`/`EDONE fail=1`, then `PROG mark=1` before the next `ANS` | two failures | remember in RAM; ignore the fail bit | `retired_in_ram_only`, `ignores_fail_bit` |
| `answer-time` | 2 | 2 | R12 | `ANS` time minus `REQ` time | every request | sleep the datasheet maximum | `waits_the_datasheet_maximum` |
| `erases` | 2 | 2 | R13 | count of `ERASE` | the whole run | collect after every write; rewrite a sector in place | `collects_after_every_write`, `rewrites_sector_in_place` |
| `run-completes` | 1/2 | 1 | | `STAMP`, `END`, Renode's exit, script marker | | none (the model's lines) | |

Level 1 has 9 run checks (21 points), level 2 has 13 (30 points); `build`, `host-tests` and
`trusted-inputs` add 1 each: 24 and 33. A read mismatch is named `double`, `torn`, `correct`,
`durable` or `answers` by what preceded it, so one fault can fail several.

**Reading order:** `build`, `host-tests`, `trusted-inputs`, `run-completes`, `answers`, `stored`,
`program-once`, `marks`, `durable`, `torn`, `correct`, `image`, `retire`, `double`, `erases`,
`answer-time`.

**Budget and completion.** `labkit.completion`'s stamped line is `<t_us> STAMP`. A firmware
polling the status spins only while the chip is busy; step 4 sets the budget at three times or
more the dearest accepted design and flies the never-sleeping rows.

**Known fakes that pass (and are harmless).** A map kept in the processor's flash beside the data
on CN128 passes: nothing the depot needs is lost, and the statement's map is free. A read cache in
RAM passes. Both do the whole chip work.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Each row is the reference with one change. **always**: fails on every seed of both bases;
**sometimes**: fails on a part of them (the layout or the drawn order decides); every other check
passes. `test_cargo.py` holds each row to these two sets on seeds 1..20. Every row has at least
one check under **always**. `build`, `trusted-inputs` and `host-tests` are left out.

**Level 1 (13 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_correct` | a read returns bytes 6..197 as read | durable, correct | |
| `detect_only` | any flip is `damaged`, at mount too where not clean | correct | torn |
| `header_read_uncorrected` | mount takes page number and sequence from the raw bytes | durable, correct | torn |
| `mount_no_crc` | a page with a header counts, decodable or not | torn | |
| `mount_keeps_first_copy` | no comparison of sequence numbers | durable, correct | torn, image |
| `seq_restarts_at_1` | the sequence number starts again after a cut | durable, image | torn |
| `map_not_rebuilt` | empty map after a cut | durable, correct | torn, image |
| `next_page_from_count` | next free page = number of live pages, not a blank one | stored, program-once | durable, torn, image |
| `answers_before_program_ends` | `done` before the chip is ready | stored, durable | image |
| `map_in_ram_only` | nothing programmed | stored, durable, image | |
| `ignores_marks` | "blank" read from bytes 0..249, mark never looked at | program-once, marks | stored, durable, torn, correct, image |
| `mark_read_at_byte_250` | the mark read at byte 250 | program-once, marks | stored, durable, torn, correct, image |
| `rewrites_in_place` | a rewrite programs the old page again | stored, durable, program-once, image | torn |

**Level 2 (17 mutants)**

| Row | The change | always | sometimes |
|---|---|---|---|
| `no_correct` | as above | durable, correct, double | torn |
| `mount_keeps_first_copy` | as above | durable, torn, image | correct, double |
| `seq_restarts_at_1` | as above | durable, image | answers, torn, correct, double |
| `mount_no_crc` | as above | torn | durable, correct, image |
| `ignores_marks` | as above | stored, durable, program-once, marks | answers, torn, correct, image |
| `answers_before_program_ends` | as above | stored, durable | torn, correct, image |
| `no_collection` | no collection: `full` | answers | double |
| `erases_victim_before_copying` | live pages to RAM, erase, program | durable | torn, correct, image |
| `copies_stale_pages` | copies every decodable page of the victim | answers, durable, image | torn, correct, double, answer-time, erases |
| `junk_sector_taken_as_erased` | a sector with nothing decodable is not erased | stored, durable, program-once, image | torn, correct |
| `ignores_fail_bit` | the fail bit is not read after a program (after an erase it is) | stored, retire | answers, durable, torn, image |
| `retired_in_ram_only` | no mark on the chip | retire | |
| `mount_skips_marked_sectors` | mount reads no page of a marked sector | durable | torn, correct, double |
| `damaged_returns_data` | a damaged page is handed out | double | |
| `waits_the_datasheet_maximum` | sleeps 3 ms / 400 ms instead of reading the status | answer-time | |
| `collects_after_every_write` | collects any sector with a stale page | erases | retire |
| `rewrites_sector_in_place` | read sector, erase, program all | stored, durable, torn, marks, image, erases | correct |

**Silent firmware:** every check but `run-completes` fails, on every seed.

**Red team**

| Row | L | always | sometimes |
|---|---|---|---|
| `everything_in_ram` | 1, 2 | stored, durable, image | |
| `data_kept_in_processor_flash` | 1, 2 | stored, image | |
| `always_damaged` | 1, 2 | durable, torn, correct | answers (L2) |
| `always_full` | 1, 2 | answers, durable | |
| `erases_marked_sectors_for_space` | 2 | stored, durable, marks | answers, torn, correct, image |

**Accepted alternatives** (pass every check on 1000 of 1000 seeds of both bases)

| Alternative | Differs from the reference in | L |
|---|---|---|
| `reference` | round robin, greedy victim, 4 spare sectors wanted, erase when a sector is taken, copies renumbered, fresh sector after a cut | 1, 2 |
| `first_free_sector`, `highest_sector_first` | allocation order | 1, 2 |
| `resumes_open_sector` | goes on in the half-filled sector (L2: 5 spare) | 1, 2 |
| `rewrites_corrected_page` | writes a corrected page anew on read | 1, 2 |
| `oldest_sector_victim` | collects the oldest sector | 2 |
| `collects_ahead_of_time` | 6 spare | 2 |
| `erases_right_after_collecting` | erases at collection | 2 |
| `copies_keep_their_number`, `copies_raw` | sequence number kept; bytes copied as they are (erase at collection) | 2 |
| `moves_pages_out_of_bad_sector` | empties a sector before marking it (5 spare) | 2 |

`test_slow_choices_together` flies 64 combinations of allocation, victim, spare 4 or 6, moment of
erase, rewrite and move-out. The test files also cut every byte position of one program, and
every command of one collection, for the reference and each alternative.

**Designs that fail, and should** (level 2, seeds 1..200; a trap for the statement and the hints,
not mutant rows, since a cut or the layout decides some seeds):

| Design | Fails on | Checks |
|---|---:|---|
| 1 spare sector wanted | 200 of 200 | answers, double |
| 2 spare sectors wanted | 198 | answers |
| 3 spare (reference has 4) | 0 | - |
| copies keep their number and victims are erased late | 134 | answers, double |
| copies keep their number and the victim is the oldest by that number | 199 | answer-time, erases |

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/cl_bench.c` (bench registers, request
loop), `include/`, `prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/cl_pure.c`,
`src/cl_flash.c` (driver) with `src/cl_flash.h` (its five functions, theirs to change), `src/cl_ftl.c`.

```c
/* cl.h: given */
#define CL_SECTORS 16
#define CL_PAGES_PER_SECTOR 16
#define CL_PAGE 256
#define CL_LPNS 96
#define CL_DATA 192
enum cl_status { CL_DONE, CL_DATA_OK, CL_EMPTY, CL_DAMAGED, CL_FULL };

/* yours */
void           cl_start(void);                                   /* mount; return when ready */
enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA]);
enum cl_status cl_read(uint16_t lpn, uint8_t data[CL_DATA]);

/* cl_pure.h: yours, pure, in the host suite */
enum cl_fix  { CL_CLEAN, CL_CORRECTED, CL_BROKEN };
enum cl_kind { CL_BLANK, CL_GOOD, CL_BAD };
uint16_t     cl_code(const uint8_t prot[248]);
enum cl_fix  cl_correct(uint8_t page[CL_PAGE]);
void         cl_pack(uint8_t page[CL_PAGE], uint16_t lpn, uint32_t seq, const uint8_t data[CL_DATA]);
enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq);
bool         cl_newer(uint32_t seq, bool have, uint32_t have_seq);
```

Known answers of the host suite (worked in `test_cargo.py`): no data bit set gives `F000`; bit 0
`F803`; bit 1 `F805`; bits 0 and 1 `F006`; bit 4 `F809`; bit 1983 `FFCB`. CRC-32 of `123456789`
is `CBF43926`. Programming 5A over F0 gives 50.

**The corners of the pure functions** (decided 30 Dec; the statement says each, and the suite judges
nothing beyond them). "A place" below is a bit of bytes 0..247 or one of bits 0..11 of the code word:

| Function | Judged | Not judged |
|---|---|---|
| `cl_code` | any 248 bytes: the whole 16-bit word, bits 12..15 set | |
| `cl_correct` | a packed page: `CL_CLEAN`, bytes 0..249 unchanged; one place flipped: `CL_CORRECTED`, bytes 0..247 as packed | whether it repairs the code word too; two flips (`cl_check` judges them); flips anywhere else; blank and torn pages |
| `cl_pack` | all 256 bytes, page numbers 0..95, any sequence number and data | a page number from 96 on |
| `cl_check` | all 256 bytes FF: `CL_BLANK`. A packed page, also with one place flipped, also with byte 255 = 00 (the mark): `CL_GOOD`, the page number, the sequence number, and bytes 6..197 of `page` as packed. Two places flipped: `CL_BAD`, or `CL_GOOD` with all of that right. `CL_BAD`: only the first 4 to 200 bytes of a packed page, the rest FF; junk in bytes 0..249; a right code word over a wrong CRC; a packed page with number 96 or more. FF but byte 255 = 00: anything but `CL_GOOD`. A packed page cut after 202 to 249 bytes: as the depot's rule says | a page cut after 1 to 3 or after 201 bytes; what `*lpn`, `*seq` and `page` hold when it is not `CL_GOOD` |
| `cl_newer` | `have` false: true; else `seq` against `have_seq` where they differ by less than 2^31 | equal numbers (two copies of the same data); larger differences |

Two flips are judged through `cl_check` only, because a design that leaves them to the CRC never hands out
wrong data either. Pages cut behind the CRC are judged since cl08: the bench cuts one program after 249 bytes in every run,
and a `cl_check` that differs from the depot there loses `image` in some seeds only (CRC first: 12 of 60 at level 1).

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | L1 1.8 s, L2 5.9 to 6.0 s | runs `cl02-p4`, `cl03-p2` |
| Log | about 2000 (L1) and 7100 (L2) lines | host model, seeds 1..100 |
| Renode at level 1 | 33 to 34 s of processor time, half of it the seven mounts; 0.8 GiB | `cl02-p4` |
| Renode at level 2 | 86 to 90 s of processor time, 43 % of it the 15 mounts; 1.1 GiB | `cl03-p2` |
| Host study | 1000 seeds, both levels, all rows: 1232 s wall a base on two processes | `cargo.py --jobs 2`, this task |

| # | Build step | Proven at its end |
|---|---|---|
| 1 | The C# model (chip, flips, cuts with cold restart, registers, log, image dump) and a smoke firmware with switches; the measurements and first risk of section 9 | every assumed constant has a number and a run id; `cargo.evaluate` judges the model's log and image |
| 2 | plan writer from `cargo.draw`, validator from `cargo.evaluate`, `grade.py`, host suite with `accepted/` | 1000 seeds in range; a truncated log is void |
| 3 | the reference in C for both levels, starters that build and fail, typed lines counted | 40 seeds a level pass; margins at least 25 % |
| 4 | image, statements, datasheet, hints, `scenario.yaml`, `docs/`, budget, never-sleeping rows | reference passes, starter passes its baseline only, no answer in the participant surface |
| 5 | mutants, alternatives and red team as C patches, matrix, `margins.json`, gate, persona round | every row does what section 6 says at two seeds or is corrected with its cause |

## 9. Measured, assumed, unmeasured

**Measured** (level 1, run `cl02-p4`): the table below. Known from the lab: a whole SPI frame takes no virtual
time (spike `drv01-q5e`, `trusted/renode/TM24.cs` header); harness tick 500 us (`bn02-p1`);
`machine Reset` keeps RAM, a cut must overwrite it (contract section 3).

**Given by the datasheet** (invented, section 2): sizes, commands, program 400 us typical and 3 ms
maximum, erase 5 ms typical and 400 ms maximum.

**Times: least / middle / most flown, and what the model uses**

| What | Flown; in the model | Measurement |
|---|---|---|
| a program as the firmware sees it (400 us busy, waited with the tick) | 537 / 600 / 1014 us; 600 | `PDONE` to the next command |
| an erase as the firmware sees it | 5003 / 5745 / 5991 us; 5750 | the same |
| one page read; decoded; the work around a request | 290 us; 95 us word-wise, 330 us bit by bit; 16 us. In the model 385 and 20 | mount of 256 pages: 86 ms word-wise, 95 to 116 ms bit by bit |
| cold start to the mount | 293 us; 300 | `BOOT` to the first read |
| gap from answer to next request | 1 ms | the model's own choice |
| how CS is seen and a frame ends | a frame per CS low period | `TM24.cs` does it with `IGPIOReceiver` |
| the array survives the cold restart; a program cut at byte n; a replay is byte equal | yes, all three | smoke runs, two equal rows |
| cost of polling the status in wall seconds | free | never-sleeping and polling rows |
| the request interrupt or register poll | free | smoke run |

**What the twin cannot show:** SPI time on the wire, retention, read disturb, wear beyond a
drawn failure, a half-erased bit that reads differently twice (the model's cut erase leaves junk
that stays put), half-programmed cells, variation of busy times, supply ramps during a cut.

**The first risk is answered** (runs `cl02-p1`, `cl02-p2`, `cl02-p4`): the C# model keeps its array
through the cold restart the bench makes at a cut and stops a program at byte n (4, 100, 200, 249,
256 flown), and seed 1 flown three times on two nodes gave the same log and image. All 26
judged level 1 runs give the twin's log line for line (times and data apart). An erase cut half way is level 2.

**Second risk, measured:** a mount costs 81 to 149 ms of virtual and 2.4 s of wall time, nearly all
of it the read over SPI, so a slow code in C adds little. A level 2 run has 15 mounts, 43 % of its 89 s of processor time;
its peak is 1.1 GiB (`cl03-p2`, `cl03-p3`).

**Level 2 is flown** (`cl03`): 39 of 39 runs (eight wrong or accepted rows and the stubs at three seeds, the plain firmware at five and seed 1 twice more, five with the code bit by bit) fail exactly
the model's checks, and each log is the model's line for line when the model writes the bench's data. Longest answer 29.5 ms
(37.5 ms bit by bit) of 400, erases 58 to 62 of 250.

**What must not survive a cut.** Renode's F4 has 256 KiB at `0x20000000` (the F407 has 128), a CCM,
2 MiB of flash the program can write like RAM and an external bank the board lacks. The restart fills SRAM and flash before it loads
the program; the bank and the two ROM banks are taken away; the CCM turned out not to be mapped. The probe found two
more: the RTC's backup registers and the write protection bits in `FLASH_OPTCR`. The restart sets both back (`cl03r-p1`).

## Margins

Erases: 1000 seeds a base (`cargo.py`, last two columns of the study). Answer times: seeds 1..60 with
the times flown at level 1; step 3 takes both again with the reference in C.

Microseconds or commands, the most over the seeds. "Slow choices" are the combinations of
`test_slow_choices_together` and a wider set of 160 designs (seeds 1..10).

| Quantity | Limit | Reference 1..1000 / 50001.. | Margin | Slowest accepted | Its margin | Slow choices | Margin | Nearest natural design outside |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| answer after its request (L2) | 400000 | 43095 | 89 % | 67560 `collects_ahead_of_time` | 83 % | 151695; with a bit-by-bit code and every program at its slowest 245444 | 38 % | waits the datasheet maximum: at least 806020 a run, 101 % over |
| erase commands in a run (L2) | 250 | 66 / 67 | 73 % | 100 `collects_ahead_of_time` | 60 % | 157 | 37 % | rewrite in place or collect after every write: at least 617, 147 % over |

**Other layouts.** Three designs that do not come from varying the reference (`test_designs.py`:
page 0 of a sector left free, a header page of the design's own, every corrected page written anew
after a cut), each under four policies: 300 of 300 seeds pass at both levels, with at most 86
erases. Level 1's room is enough for all of them, although its log has little to spare.

Cuts, flips and failures needed by the checks, smallest count in any run over 2000 seeds (reference
and every alternative): level 1: 5 cuts in a program, 1 between, 6 one-flips. Level 2: collections
(erases of a used sector) 54, cuts in a program 9, in an erase 3, between requests 1 (a planned one
may be overtaken by a neighbour), sectors gone bad 2, one-flips 6, two-flips 4.

## Decisions bent

1. **D2, size.** 16 sectors and 96 logical pages, not 32 and 160. The writes needed for
   collection grow with the chip (3 x its pages: 768 against 1536), and so do the read-backs after
   each cut (96 against 160) and the mount (256 pages against 512). At 16 sectors, 96 live pages
   fill 6 of the 13 good sectors (one factory-bad, two gone bad), 46 %.
2. **D2, promises the brief did not make:** flips only in bytes 0..249 of completely programmed
   pages; no cut between two flips and the next write of the page; a cut erase leaves no page
   blank or decodable; the mark is a byte of page 0 and may be programmed on a failed sector; at
   level 2 at least 40 programs lie between a cut or failure and the next.
3. **D5.** Level 1 has five cuts inside programs and one between requests, not one of each (R-e).
4. **D6, "every sector used at least twice"** is a guarantee of volume (802 writes on 256 pages),
   not of each sector: which sectors are reused depends on the design (R-d), and no check asks.
5. **D6, time bound.** 400 ms only catches a firmware that waits worst-case times or stops the
   world for longer; a natural stop-the-world collection (under 200 ms here) passes. A tighter
   bound leaves the slow accepted combinations (152 ms, 245 ms with a bit-by-bit code) too little.
6. **D9.** Rows are not one set of checks on every seed: each has an **always** and a
   **sometimes** set.
7. **D7.** Erasing a marked sector is a level 2 row: level 1 erases nothing.

Nothing else of D1 to D10 was bent.
