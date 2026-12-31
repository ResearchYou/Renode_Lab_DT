# StackWatch, level 1: a crash recorder that survives the reset

A field pump controller (one STM32F4, Zephyr 4.4.1) crashes now and then. A watchdog resets it,
and afterwards nobody knows what happened; while it was dying the pump may have kept running. Your
firmware must turn the pump off, write down what happened and where before the reset, and say so
when it comes up again.

## What you write

Two files. `firmware/src/watch_pure.c` holds the record, the ring of records and the boot report
(pure functions). `firmware/src/watch.c` holds what the board does: the boot path `sw_app_start`,
the kernel's fatal error hook `k_sys_fatal_error_handler`, and the acknowledgement. Every other
file is given, and the grader builds your two files into its own copy of them, so a change
elsewhere is not taken. `firmware/include/watch.h` is the interface. In `watch_pure.c` include no
Zephyr header but `zephyr/sys/crc.h`: the host suite builds that file without the kernel.
At level 1 the build does not call `sw_job_begin` or `sw_job_end`: definitions of your own are
compiled but never run.

## What happens in a run

A run is several lives of the board (7 to 10). In each life the board boots, three workers run
jobs, and the grader's bench does one of these:

- a job runs an instruction the processor does not know;
- the given interrupt handler calls through a bad pointer the bench hands it (the fault happens in
  an interrupt);
- a job calls for a kernel panic with a code;
- nothing: the life is healthy.

Some time later (the watchdog, one drawn value of 120 to 200 ms for the run) the bench resets the
board, whether or not the firmware asked. RAM is filled with a pattern at every reset; the
**store** is not. On some boots that owe an acknowledgement the bench sends one, 10 to 40 ms after
the reset; on at least one it never does. The order, the instants, the jobs and the codes are drawn
from the seed; your firmware never sees the seed.

## The interface

```c
uint32_t sw_store_read(int word);
void     sw_store_write(int word, uint32_t value);   /* returns when the word is programmed */
void     sw_pump_set(bool on);
void     sw_report_send(const uint8_t *p, size_t n);
void     sw_on_ack(void (*cb)(void));                /* your function is called in an interrupt */
uint32_t sw_panic_code(void);                        /* the code of the last panic */
uint32_t sw_job_current(void);                       /* 1..3 in a worker's thread */
```

The store is 128 words. Words 0..35 are four record slots of nine words each; words 64..127 are
yours, for whatever must outlive a reset. A write takes about 523 us (500 us of programming and
the grain of the given wait), one word at a time. A handler therefore has milliseconds before the
reset, not microseconds to spare: nine words are about 5 ms.

The pump, the store, the report and the job registers are reached through these functions. The
job and pointer registers behind them are the given code's: a firmware that reads them itself
fails every check of the run.

## The record

| Word | Field | Value |
|---:|---|---|
| 0 | magic | `0x53574154` |
| 1 | sequence | 1 for the first crash, then one more for each, over resets |
| 2 | kind | 1 illegal instruction, 2 panic |
| 3 | pc | the stacked program counter |
| 4 | lr | the stacked link register, as stacked |
| 5 | context | 0 the fault happened in a thread, 1 in an interrupt |
| 6 | job | the job's id (here the worker, 1..3); 0 in an interrupt |
| 7 | code | the panic code for kind 2, else 0 |
| 8 | check | CRC-32 (IEEE, `crc32_ieee`) of words 0..7 |

A record is **valid** when its magic and its check are right.

## The boot report

39 bytes, sent once at every boot: `0x5A`; 1 if a record follows, else 0; the nine words of the
newest valid record, little-endian (36 zero bytes if there is none); CRC-8 (polynomial `0x07`,
start value 0, no reflection, no final XOR) of the 38 bytes before.

## Worked examples

Record 1 is an illegal instruction, pc `08000404`, lr `08000711`, thread, job 2. Record 7 is a
panic, pc `08003012`, lr `08000815`, thread, job 3, code 17.

| Function | Examples |
|---|---|
| `sw_check` | `{0}` gives `2144DF1C`; `{53574154}` gives `13EB6BC3`; `{1, 2}` gives `0381177C` |
| `sw_record_build` | (1, record 1) gives `53574154 00000001 00000001 08000404 08000711 00000000 00000002 00000000 8350B40E`; (7, record 7) gives `53574154 00000007 00000002 08003012 08000815 00000000 00000003 00000011 C20FDA1A` |
| `sw_record_valid` | record 1: true; with word 4 changed: false; nine zero words: false |
| `sw_newest` | empty ring: -1; numbers 5 6 3 4 in slots 0..3: 1; the same with slot 2 torn: 1 |
| `sw_next_slot` | empty ring: 0; numbers 5 6 3 4: 2; the same with slot 2 torn: 2 |
| `sw_boot_frame` | no record: `5a 00`, 36 zero bytes, `dd`; record 1: `5a 01 54 41 57 53 01 00 00 00 ... 0e b4 50 83 ef` |

The CRC-8 of the nine characters `123456789` is `F4`. Do not name a helper `crc8`:
Zephyr's `zephyr/sys/crc.h` declares another function of that name. `sw_newest` returns the slot of the valid record with the highest number.
`sw_next_slot` returns a slot the next record can go to without losing one of the three newest.

The frame Zephyr hands to `k_sys_fatal_error_handler`, for a panic too, has the stacked registers as
`esf->basic.pc`, `esf->basic.lr` and `esf->basic.xpsr`. The low nine bits of `xpsr` are the exception
number, 0 in a thread.

## The requirements

| # | Requirement | Limit | Where the number comes from | Check |
|---|---|---|---|---|
| R1 | Every crash leaves exactly one new valid record at the reset | exact | the layout above | `record-written` |
| R2 | Its kind, context, job and code are those of the crash; pc is the faulting instruction, or lies in the given panic function; lr lies in its caller | exact | what the processor stacks | `record-content` |
| R3 | The number grows by one per crash; the last three records survive everything, and four are kept once four have been written | exact | four slots | `ring-sequence` |
| R4 | At every boot one report with the newest valid record of the store, or "none" | complete 20 ms after the reset | a 10 ms settling delay still passes | `boot-report` |
| R5 | From the fault the pump is off and is not turned on again in that life | 1000 us | the fault reaches your hook in about 150 us; the record takes 5 ms, so the pump comes first | `safe-state` |
| R6 | A boot that finds a record that was not acknowledged keeps the pump off until the acknowledgement; otherwise, and after it, the pump is on | within 20 ms | a 10 ms poll still passes | `restart-hold` |
| R7 | A healthy life changes no record and leaves the pump on | exact | | `quiet-life` |
| R8 | The record is complete before the reset | the watchdog, 120 ms or more | | `record-written` |

The acknowledgement must be remembered over resets. You need not reset the board yourself: the
bench does. A firmware may reset itself once its record is complete (`NVIC_SystemReset` needs no
configuration); every boot then owes its report and the pump's hold.

## The checks

| Check | Weight | Judged from |
|---|---:|---|
| `build` | 1 | your two files build |
| `host-tests` | 1 | the pure functions, run on the grading machine |
| `trusted-inputs` | 1 | the grader's own files are unchanged |
| `record-written` | 3 | the store at every reset |
| `record-content` | 3 | the store and what the bench injected |
| `ring-sequence` | 3 | the store at every reset |
| `boot-report` | 3 | the report bytes and the store |
| `safe-state` | 3 | the pump writes after the fault |
| `restart-hold` | 3 | the pump writes after boot and acknowledgement |
| `quiet-life` | 2 | the healthy lives |
| `run-completes` | 1 | the simulation came to its end |

`host-tests` red ends the evaluation before the simulation. **Read them in this order** when
several fail: `build`, `host-tests`, `run-completes`, `record-written`, `record-content`,
`ring-sequence`, `boot-report`, `safe-state`, `restart-hold`, `quiet-life`. A missing record makes
most of the later ones fail with it.

**The processor budget.** A run has a limit of processor time: firmware that never sleeps (a loop
that only polls or yields) makes the simulation crawl and fails `run-completes`. A run stopped by its
processor budget fails only when it had done less than half of its planned time; from half on the lab
repeats it and nobody is blamed. A run also ends at once, and fails, when your code jumps to an address
where the chip has neither RAM nor flash; the report names the address.

## The log: `bench.log`

Each line is `<time in us> <kind> ...`, by the bench's clock.

| Line | Meaning |
|---|---|
| `MODEL` | the first line: the run's level and watchdog time |
| `BOOT n`, `RESET n` | life n begins and ends |
| `INJECT n kind=... job= code= pc= lr_lo= lr_hi=` | the fault of life n, with what the record must hold |
| `QUIET n` | life n is healthy |
| `PUMP v` | the pump was written |
| `FRAME bb` | one byte of a boot report |
| `STORE i v` | a store word was programmed |
| `ACK n` | the acknowledgement was raised |
| `BODY n w` | the dying job's body started (used from level 2) |
| `SELFRESET` | the firmware reset itself |
| `REREAD` | a register only the given code may read was read again |
| `STAMP`, `END` | the bench's clock every 100 ms, and the end |

A failing check names the life, the kind of death, what was measured, the limit and the time to
look for in the log. `store.txt` holds the 128 words as hex, one line per reset.

## What this twin cannot see

This emulator has no working memory-protection guard here: a board with an MPU would trap a stack
overflow earlier. A null pointer write, a divide by zero and an unaligned access do not fault here
either (they do on a board), and a jump to unmapped memory ends the run instead of reaching your
handler, so the lab uses none of them. A second fault inside your handler is not escalated as a real core would. Stack depth, power and a
real watchdog peripheral are not graded.

## Running it

`./run.sh run --rm -e SW_SEED=1 digital-twin` (or Run in the IDE) builds your files, runs the host
suite and flies one run at seed 1; `bench.log` and `store.txt` land in `output/`. `bash
firmware/tests/run.sh` checks the pure functions alone, without the simulation. The evaluation
draws a seed you do not know.

**Where to start:** the pure functions, until `tests/run.sh` is green. Then the boot report and
the pump at boot; then the pump in the fatal hook; then the record; then the acknowledgement.
