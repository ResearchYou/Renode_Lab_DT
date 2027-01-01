# TideMark, level 1: write a driver from a datasheet

A tide gauge on a harbour wall watches the pressure on its weather side and reports it every 100 ms; the harbour master uses the trend to decide when small boats may leave. Its sensor is the TM24, an invented chip on the SPI (Serial Peripheral Interface) bus of an STM32F4 Discovery board. A driver that reads too early gets the previous sample, and a driver that trusts a damaged calibration memory prints plausible numbers that are wrong. Your job is to write that driver from the chip's [datasheet](DATASHEET.md).

## 1. What you are given and what you write

You write one file, `firmware/src/tm24.c`. The grader copies only that file from your work: every other file of the application (the headers, `main.c`, `prj.conf`, the board overlay, `CMakeLists.txt`, the tests) is replaced by the grader's own copy before the build, so a change there is lost. Your code runs on Zephyr, but your file needs no Zephyr header.

Your file holds four functions, declared in `firmware/include/tm24.h`:

| Function | What it does |
|---|---|
| `uint16_t tm24_prom_crc(const uint8_t prom[22])` | the CRC (Cyclic Redundancy Check) of the first 22 bytes of the PROM (Programmable Read-Only Memory), datasheet section 6 |
| `struct tm24_reading tm24_compensate(int32_t p_raw, int32_t t_raw, const int16_t cal[10])` | pressure in Pa (pascal) and temperature in hundredths of a degree Celsius from the raw values, datasheet section 9; `cal[0]` is C1 and `cal[9]` is C10, and `p_raw` and `t_raw` are the signed values of the 24-bit registers |
| `void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16])` | level 2 only: you may leave it as it is at level 1 |
| `void tm24_run(void)` | the whole driver: it starts the chip, checks it, samples and prints; `main` calls it once and it should not return during the run, except after a fault line |

`main.c` sets up the board and gives you these helpers, so you do not configure any peripheral:

| Helper | What it hides |
|---|---|
| `int tm24_spi_xfer(const uint8_t *tx, uint8_t *rx, size_t len)` | one SPI frame: CS (chip select) goes low, `len` bytes go out from `tx` while `len` bytes come into `rx`, CS goes high; returns 0 on success |
| `void tm24_sleep_us(uint32_t us)` | sleeps at least `us` microseconds (us); the system tick is 0.5 ms (milliseconds), so a sleep is rounded up to it |
| `void tm24_sleep_until_ms(int64_t abs_ms)` | sleeps until the uptime reaches `abs_ms`; an absolute time does not drift with the time your own code takes |
| `int64_t tm24_uptime_ms(void)` | milliseconds since the board started |
| `void tm24_print(const char *fmt, ...)` | formatted output, like `printf`, to the serial line: the UART (Universal Asynchronous Receiver-Transmitter) of the board; end each line with `\n` |
| `tm24_irq_install`, `tm24_irq_time_ms`, `tm24_irq_arm` | the chip's interrupt line, used at level 2 |

The register addresses and bit names are in `firmware/include/tm24_regs.h`. Wait by sleeping. A loop that polls the clock runs very slowly in the emulator, and your driver has a budget of processor time.

## 2. Requirements

The grader runs your driver on an emulated chip and reads two logs that your code cannot write: the chip's own log of every frame and the serial line with the time of each line. Each rule is judged by the check named with it. The sections are sections of the [datasheet](DATASHEET.md).

| Rule | Your driver must | Check | Datasheet |
|---|---|---|---|
| R1 | Write the soft reset first, and send nothing else before the chip's quiet time after it has passed. | `reset-timing` | sections 3, 10 |
| R2 | Read CHIP_ID and see 0x24 before it reads the PROM or configures anything. | `identity` | section 4 |
| R3 | Read the PROM in one frame (command and all 24 bytes), check its CRC and only then use the calibration words. With a good PROM, data lines follow. With a damaged PROM, print exactly one line `FAULT PROM`, print no data line and write no configuration register afterwards. | `prom-crc` | section 6 |
| R4 | Start one single-shot conversion at oversampling 8 every 100 ms, and do not read a raw register while that conversion is running. | `busy-read` | sections 3, 4, 7 |
| R5 | Read each sample with exactly one read frame that starts at PRESSURE_RAW and holds the six raw bytes, nothing more. | `raw-one-frame` | sections 4, 5 |
| R6 | Print one data line for every sample, one line every 100 ms. | `line-period` | |
| R6 | `T` of a line is the uptime in ms at which that sample was read from the chip, and `P` and `C` are exactly the compensation of the sample that was read. | `line-values` | sections 5, 9 |
| R7 | Never write a reserved register, never send a frame longer than the chip allows, and keep bit 6 of every command byte zero. | `protocol` | sections 2, 4 |

The other checks of this level are about the grading itself:

| Check | Passes when | Points |
|---|---|---:|
| `build` | your file compiles and links with the given files into the firmware file, an ELF (Executable and Linkable Format) file | 1 |
| `host-tests` | `tm24_prom_crc` and `tm24_compensate` return the datasheet's values on the grader's computer, for inputs drawn for each run | 1 |
| `trusted-inputs` | your build and your code did not change the grader's own files; the untouched starter passes it | 1 |
| `run-completes` | the emulation reached the end of its plan | 1 |

Points of the rules' checks: `reset-timing` 1, `identity` 1, `prom-crc` 2, `busy-read` 2, `raw-one-frame` 2, `line-period` 2, `line-values` 3, `protocol` 1. Level 1 has 18 points.

## 3. The serial lines

A data line has exactly this form, with one space between the fields and whole numbers:

```
T=<ms> P=<Pa> C=<centi-degC>
T=1234 P=101325 C=2150
```

`T` is in ms of uptime (rule R6), `P` in pascal and `C` in hundredths of a degree Celsius (degC), so `C=2150` is 21.50 degC. The fault lines are exactly:

| Line | When |
|---|---|
| `FAULT PROM` | the PROM CRC does not match (rule R3, judged) |
| `FAULT ID` | CHIP_ID never reads 0x24; then stop (a convention for your own debugging; no check reads it) |

Other lines you print are shown in the report and ignored.

## 4. The two runs of an evaluation

Each evaluation emulates the board twice with your one program:

- **run A**, the good part: a correct PROM, 10 seconds of emulated time. Every check reads run A.
- **run B**, the rejected part: the same chip with one bit of the PROM CRC flipped, 2 seconds. Only `prom-crc` and `run-completes` read run B.

A number called the seed is drawn for each evaluation. It chooses the chip's calibration words and the tide (how pressure and temperature change over the run), so a value that you write into your code as a constant is wrong in the next run. The log prints `TM_SEED=<n>`; **Run** draws a new one each time; only a `root` shell of the run image can repeat a draw, with `TM_SEED=<n> bash /workspace/scripts/entrypoint.sh`.

## 5. How to run, and reading the report

**Quick check**, no emulation, about a second:

```bash
bash /workspace/firmware/tests/run.sh
```

In the terminal of the editor in your browser your files are under `~/challenge`, so there the command is `bash ~/challenge/firmware/tests/run.sh`.

It compiles your file with a plain C compiler and calls `tm24_prom_crc` and `tm24_compensate` with fixed values from the datasheet and a few samples. It is **not graded**, and it treats every compiler warning as an error. On success it prints `tm24 host suite: all checks passed`; otherwise it names the line and the value.

**Full evaluation**, about 40 seconds:

Press **Run** in the panel on the right of the editor. The report appears in that panel, and the files named below are written to `~/challenge/output`. The editor's terminal cannot start the evaluation: it has no `/workspace` folder, and the grader needs the administrator account (`root`). In a `root` shell of the run image, which course staff have, the same evaluation is:

```bash
bash /workspace/scripts/entrypoint.sh
```

It builds your file, runs the grader's host suite, then both runs. It writes `/workspace/output/report.html` and `results.json`, and the logs `tm24-a.log` and `uart-a.log` (run A) and `tm24-b.log` and `uart-b.log` (run B). If the build or the host suite fails, the evaluation stops there and the other checks are reported as not run. An exit code of 3 (void) means the platform failed to judge: it is not your fault.

The report lists every check with a sentence that says what was found. For a failed check it also gives **expected** (what the rule wants), **actual** (the first thing that disagreed) and **at** (the time in seconds of emulated time at which it happened). Times inside the sentences are in microseconds (us) of emulated time since power-on. Open `tm24-a.log` next to the report: every frame of your driver is there, in order. For example, a driver that reads pressure and temperature in two frames gets:

- `raw-one-frame`: `raw frame 5 FRAME_START at 11003 us command=0x90 bytes=4; limit one 7-byte frame command 0x90`
- `line-values`: `uart.log line 2 at 111003 us 'T=111 P=94879 C=2148': P=94879 C=2148, LATCH frame 6 at 11003 us p_raw=2547247 t_raw=-508646 expects P=94839 C=2150 (limit exact)`

Frame 5 of the chip log ended after 4 bytes instead of 7, and the second line was computed from a mix of two samples.

A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

Run A may use 120 s of processor time of the emulator and run B 40 s (the reference has needed up to 9.9 s in run A and 6.9 s in run B). A run stopped at this limit fails when your firmware used it up: the run had not come to half of its virtual time, your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again.

## 6. Glossary

- **frame**: one period with CS low; the chip log marks it with `FRAME_START` and `FRAME_END bytes=` lines and two `CS_EDGE` lines, and each byte with a `BYTE` line.
- **reset frame**: the frame that writes 0x5A to the RESET register; `SOFT_RESET` in the chip log.
- **IGNORED_FRAME**: a frame the chip did not answer because it was still in its quiet time (`reason=` says why and `remaining_us=` how long was left) or its start-up.
- **CHIP_ID**: the identity register at address 0x00, which reads 0x24 on a TM24.
- **PROM frame**: the read frame that starts at address 0x20 and holds the calibration words and their CRC.
- **CRC**: a 16-bit checksum over the PROM bytes; datasheet section 6 gives its parameters and a worked example.
- **raw values**: the two signed 24-bit registers `p_raw` and `t_raw` that `tm24_compensate` turns into pressure and temperature.
- **latch, LATCH**: the moment the chip freezes the pressure and temperature pair for one read frame; the chip log writes a `LATCH` line with the two raw values.
- **conversion, BUSY_START, BUSY_DONE**: the chip measuring one sample; the log marks its start and its end, and `conv_us=` is its length in microseconds.
- **BUSY_READ**: a raw register was read while the chip was still converting, so the reply held the previous sample.
- **WRITE line**: `WRITE addr=<register> value=<byte>` in the chip log, one for each byte your driver wrote.
- **RESERVED_WRITE, FRAME_OVER, BAD_CMD**: a write to a reserved address, a frame longer than the chip allows, and a command byte with bit 6 set.
- **chip log**: `tm24-a.log` and `tm24-b.log`, written by the emulated chip; it ends with an `END` line.
- **serial log**: `uart-a.log` and `uart-b.log`, each line of your output with the emulated time in microseconds at which it ended (the report calls it `uart.log`, and the chip log `tm24.log`).
- **data line**: a line of the form `T=<ms> P=<Pa> C=<centi-degC>`; any other line is not counted as data.
- **plan**: the drawn values of one run (calibration, tide, damaged bit), made from the seed; the chip follows it.
- **host suite**: the grader's test of your pure functions on its own computer; its cases are named `crc_worked`, `comp_worked` (the datasheet's examples), `crc_0` to `crc_7` and `comp_0` to `comp_23`, and `crc` and `comp` in a message name the function that was called.
- **run A, run B**: the two emulations of section 4, on the good part and on the rejected part.

Level 2 continues from your driver: the chip's FIFO (First In, First Out buffer) and interrupt, and faults.
