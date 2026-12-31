# The emulated hardware

One STM32F4 Discovery (Cortex-M4F, Zephyr 4.4.1, 168 MHz) with a trusted SPI flash chip `CN128` on
`spi1` (chip select PA4) and the trusted bench `CargoBench` on the system bus at `0x50000000`
(interrupt line 62). CargoBench owns the chip's 64 KiB array: 16 sectors of 16 pages of 256 bytes,
with factory-bad sectors, cuts, bit flips, a plan drawn from the seed and the data of each write.
It offers one request at a time through its registers and writes its own side to `cargo.log`; it
grades nothing the firmware prints on the console.

The bench's register window (`firmware/src/cl_bench.c` holds the same offsets):

| Offset | Access | Meaning |
|---|---|---|
| `0x04` | write | `ready`, written when the firmware has mounted and is ready for requests |
| `0x08` | read | number of the open request, 0 if none |
| `0x0C` | read | operation: 1 write, 2 read |
| `0x10` | read | logical page 0..95 |
| `0x14` | write | interrupt acknowledge |
| `0x20` | write | answer status (`cl_status`) |
| `0x24` | write | commit the answer for the open request |
| `0x100..0x1BF` | read | the 192 data bytes of a write request |
| `0x200..0x2BF` | write | the 192 data bytes of a read answer |

## The report

After a run, `/workspace/output/results.json` and `/workspace/output/report.html` show the score
and one row per check (`build`, `host-tests`, `trusted-inputs`, `run-completes`, then the run
checks of the level). `build.log` holds the compiler output, `host_tests.log` the pure-function
cases, `plan.txt` the drawn plan, `cargo.log` the bench's event log and `image.bin` the chip's
array at the end; `renode.log` and `console.log` are Renode's and the firmware's console output.

## Reading `cargo.log`

Each line is `<t_us> KIND ...` in virtual microseconds; `0 MODEL cargolog 1 level= seed=` is the
first line and `END` the last. The events:

- `REQ n= i= op= lpn= crc=` -- a request is offered (`crc` of the data given).
- `ANS n= st= crc= stored=` -- the firmware answered a request; `st=` is `done`, `data`, `empty`,
  `damaged` or `full`, and `stored=1` means the chip then holds a whole page with this number and
  data.
- `PROG page= blank= mark= bad=` and `PDONE page= fail=` -- a page program command and its end.
- `ERASE sector= used= bad=` and `EDONE sector= fail=` -- a sector erase command and its end.
- `FLIP lpn= bits= field=` -- the bench flipped bits of a page.
- `CUT during=prog|erase|idle`, `BOOT`, `READY` -- supply off, supply on, firmware ready.
- `GIVEUP` -- three requests in a row unanswered, or the virtual run limit.
- `SELFRESET` -- the firmware asked for a processor reset.
- `STAMP` every 100 ms from the bench's clock, `END` -- the run is over.

The run is judged only from `cargo.log`, `image.bin` and the plan: an absent `MODEL`, `END`,
`STAMP`, `REQ` or image makes the run void, an absent or wrong answer fails its check.
