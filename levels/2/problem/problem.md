# TideMark, level 2: the chip's buffer, its interrupt and faults

The tide gauge on the harbour wall now has to record one hundred samples a second, without missing one, while the harbour's power supply dips and the sensor takes its time to start. The sensor is the TM24, an invented chip on the SPI (Serial Peripheral Interface) bus of an STM32F4 Discovery board. A driver that is late loses samples from the chip's buffer, and one that does not notice a brown-out keeps reporting nothing while looking healthy. You extend your level 1 driver to use the chip's buffer and interrupt, from the chip's [datasheet](DATASHEET.md).

## 1. What you start from and what is new

The starter `firmware/src/tm24.c` is a finished level 1 driver: reset, CHIP_ID, PROM (Programmable Read-Only Memory) check with its CRC (Cyclic Redundancy Check), one single-shot conversion every 100 ms and the data line. `tm24_prom_crc` and `tm24_compensate` work and pass their tests. Two things happen first when you run it:

1. `tm24_fifo_times` is still empty, so the grader's host suite is red and the evaluation stops before the emulation.
2. When you have written it, the emulation runs and the starter prints `FAULT ID` and stops: at this level the chip answers 0xFF for a while after power-on (datasheet section 10) and the starter reads CHIP_ID only once.

**New work:** continuous conversion with the chip's FIFO (First In, First Out buffer) and watermark interrupt (IRQ, interrupt request), sample times, a brown-out, and the slow start. The rules R1, R2, R3 and R7 of level 1 still hold.

The grader copies only `firmware/src/tm24.c` from your work: every other file of the application (the headers, `main.c`, `prj.conf`, the board overlay, `CMakeLists.txt`, the tests) is replaced by the grader's own copy before the build, so a change there is lost. Your file needs no Zephyr header.

| Function | What it does |
|---|---|
| `uint16_t tm24_prom_crc(const uint8_t prom[22])` | the CRC of the first 22 PROM bytes, datasheet section 6 (done) |
| `struct tm24_reading tm24_compensate(int32_t p_raw, int32_t t_raw, const int16_t cal[10])` | pressure in Pa (pascal) and temperature in hundredths of a degree Celsius, datasheet section 9 (done) |
| `void tm24_fifo_times(int32_t t_wm_ms, int n_samples, int32_t out_ms[16])` | **new**: fills `out_ms[0]` to `out_ms[n_samples - 1]` with the completion times in ms of `n_samples` consecutive samples, oldest first, where `t_wm_ms` is the completion time of the newest of them; `n_samples` is 0 to 16; datasheet sections 7 and 8 |
| `void tm24_run(void)` | the whole driver; `main` calls it once and it should not return during the run, except after a fault line that ends it |

`main.c` sets up the board and gives you these helpers:

| Helper | What it hides |
|---|---|
| `int tm24_spi_xfer(const uint8_t *tx, uint8_t *rx, size_t len)` | one SPI frame: CS (chip select) low for the whole buffer; returns 0 on success; a lock in `main.c` keeps two callers from mixing their frames |
| `void tm24_sleep_us(uint32_t us)` | sleeps at least `us` microseconds (us); the system tick is 0.5 ms (milliseconds), so a sleep is rounded up to it |
| `void tm24_sleep_until_ms(int64_t abs_ms)` | sleeps until the uptime reaches `abs_ms` |
| `int64_t tm24_uptime_ms(void)` | milliseconds since the board started |
| `void tm24_print(const char *fmt, ...)` | formatted output to the serial line: the UART (Universal Asynchronous Receiver-Transmitter) of the board; end each line with `\n` |
| `void tm24_irq_install(void (*handler)(void))` | registers your handler; it runs in a normal thread (a work queue) after the pin interrupt, so it may use SPI and print |
| `int64_t tm24_irq_time_ms(void)` | the uptime in ms at which the pin interrupt happened |
| `void tm24_irq_arm(void)` | clears a pending interrupt and enables the line; the board disables the line each time it fires, so without this call you get no further interrupt |

The register addresses and bit names are in `firmware/include/tm24_regs.h`. Wait by sleeping. A loop that polls the clock runs very slowly in the emulator, and your driver has a budget of processor time.

## 2. Requirements

The grader reads two logs that your code cannot write: the chip's own log of every frame and the serial line with the time of each line. Each rule is judged by the check named with it. The sections are sections of the [datasheet](DATASHEET.md).

| Rule | Your driver must | Check | Datasheet |
|---|---|---|---|
| R1 | Write the soft reset first, and send nothing else before the chip's quiet time after it has passed. | `reset-timing` | sections 3, 10 |
| R2 | Read CHIP_ID and see 0x24 before it reads the PROM or configures anything. | `identity` | sections 4, 10 |
| R3 | Read the PROM in one frame (command and all 24 bytes) and check its CRC before using it. With a good PROM, data lines follow. | `prom-crc` | section 6 |
| R12 | With a damaged PROM, print exactly one line `FAULT PROM`, print no data line and write no configuration register afterwards. | `prom-crc` | section 6 |
| R7 | Never write a reserved register, never send a frame longer than the chip allows, and keep bit 6 of every command byte zero. | `protocol` | sections 2, 4 |
| R8 | Use continuous mode at 100 Hz with oversampling 16 and enable the watermark interrupt. | `fifo-config` | sections 4, 7, 8 |
| R8 | Fill the FIFO in continuous mode and never let it overflow or fill up towards its 16 samples; a FIFO that is never used does not count. | `fifo-overrun` | section 8 |
| R9 | Empty the FIFO at each watermark with one read frame of FIFO_DATA that takes every sample present, and start it at most 5 ms after the interrupt. | `fifo-drain` | section 8 |
| R10 | Print every sample you read once, in the order the chip made them. `T` is the uptime in ms at which the chip completed that sample; `P` and `C` are exactly its compensation. | `fifo-samples` | sections 7, 8, 9 |
| R11 | When the chip has had a brown-out, print exactly one line `FAULT POR` within 50 ms, clear the flag that reports it, and take samples again within 100 ms of the brown-out. At power-on POR_SEEN is set too: clear it then without a line, because a `FAULT POR` line at power-on fails this check. | `por-recovery` | sections 4, 10 |
| R13 | When the chip is slow to start, keep asking for CHIP_ID without hanging, and print the first data line within 100 ms of the chip answering. | `boot-retry` | section 10 |

The other checks are about the grading itself:

| Check | Passes when | Points |
|---|---|---:|
| `build` | your file compiles and links with the given files into the firmware file, an ELF (Executable and Linkable Format) file | 1 |
| `host-tests` | `tm24_prom_crc`, `tm24_compensate` and `tm24_fifo_times` return the right values on the grader's computer, for inputs drawn for each run | 1 |
| `trusted-inputs` | your build and your code did not change the grader's own files; the untouched starter passes it | 1 |
| `run-completes` | the emulation reached the end of its plan | 1 |

Points of the rules' checks: `reset-timing` 1, `identity` 1, `prom-crc` 2, `protocol` 1, `fifo-config` 1, `fifo-drain` 2, `fifo-overrun` 2, `fifo-samples` 4, `por-recovery` 3, `boot-retry` 2. Level 2 has 23 points.

## 3. The serial lines

A data line has exactly this form, with one space between the fields and whole numbers:

```
T=<ms> P=<Pa> C=<centi-degC>
T=1234 P=101325 C=2150
```

`T` is in ms of uptime (rule R10), `P` in pascal and `C` in hundredths of a degree Celsius (degC), so `C=2150` is 21.50 degC. The fault lines are exactly:

| Line | When |
|---|---|
| `FAULT POR` | after a brown-out (rule R11, judged) |
| `FAULT PROM` | the PROM CRC does not match (rules R3 and R12, judged) |
| `FAULT ID` | CHIP_ID never reads 0x24; then stop (a convention of the starter) |

Other lines you print are shown in the report and ignored.

## 4. The two runs of an evaluation

Each evaluation emulates the board twice with your one program:

- **run A**, the good part: a correct PROM, 30 seconds of emulated time. The chip is slow to start and has one brown-out, at drawn times. Every check reads run A.
- **run B**, the rejected part: the same chip with one bit of the PROM CRC flipped, 2 seconds, with no slow start and no brown-out. Only `prom-crc` and `run-completes` read run B.

A number called the seed is drawn for each evaluation. It chooses the chip's calibration words, the tide (how pressure and temperature change over the run), the length of the start-up and the time of the brown-out, so a value that you write into your code as a constant is wrong in the next run. The log prints `TM_SEED=<n>`; **Run** draws a new one each time; only a `root` shell of the run image can repeat a draw, with `TM_SEED=<n> bash /workspace/scripts/entrypoint.sh`.

## 5. How to run, and reading the report

**Quick check**, no emulation, about a second:

```bash
bash /workspace/firmware/tests/run.sh
```

In the terminal of the editor in your browser your files are under `~/challenge`, so there the command is `bash ~/challenge/firmware/tests/run.sh`.

It compiles your file with a plain C compiler and calls `tm24_prom_crc`, `tm24_compensate` and `tm24_fifo_times` with fixed values. It is **not graded**, and it treats every compiler warning as an error. On success it prints `tm24 host suite: all checks passed`; otherwise it names the line and the value.

**Full evaluation**, about 50 seconds:

Press **Run** in the panel on the right of the editor. The report appears in that panel, and the files named below are written to `~/challenge/output`. The editor's terminal cannot start the evaluation: it has no `/workspace` folder, and the grader needs the administrator account (`root`). In a `root` shell of the run image, which course staff have, the same evaluation is:

```bash
bash /workspace/scripts/entrypoint.sh
```

It builds your file, runs the grader's host suite, then both runs. It writes `/workspace/output/report.html` and `results.json`, and the logs `tm24-a.log` and `uart-a.log` (run A) and `tm24-b.log` and `uart-b.log` (run B). If the build or the host suite fails, the evaluation stops there and the other checks are reported as not run. An exit code of 3 (void) means the platform failed to judge: it is not your fault.

The report lists every check with a sentence that says what was found. For a failed check it also gives **expected**, **actual** and **at** (the time in seconds of emulated time). Times inside the sentences are in microseconds (us) since power-on. Open `tm24-a.log` next to the report: every frame of your driver is there, in order. For example, the starter with `tm24_fifo_times` written gets this `identity` line: `CHIP_ID frame 2 at 4503 us returned rx=0xff; limit 0x24 and no frame returns 0x24`. Its second frame, 4503 us after power-on, read CHIP_ID while the chip was still starting, got 0xFF, and no later frame asked again.

A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

Run A may use 310 s of processor time of the emulator and run B 40 s (the reference has needed up to 20.1 s in run A and 7.0 s in run B). A run stopped at this limit fails when your firmware used it up: the run had not come to half of its virtual time, your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again.

## 6. Glossary

- **frame**: one period with CS low; the chip log marks it with `FRAME_START` and `FRAME_END bytes=` lines and two `CS_EDGE` lines, and each byte with a `BYTE` line.
- **reset frame, SOFT_RESET, IGNORED_FRAME**: the frame that writes 0x5A to RESET; a frame the chip did not answer because of its quiet time or its start-up (`reason=` says why and `remaining_us=` how long was left).
- **CHIP_ID and PROM frame**: the identity register at 0x00, which reads 0x24; and the read frame from 0x20 that holds the calibration words and their CRC.
- **raw values, p_raw, t_raw**: the two signed 24-bit numbers of one sample that `tm24_compensate` turns into pressure and temperature.
- **FIFO, FIFO_PUSH, FIFO_POP**: the chip's 16-sample buffer; the log writes `FIFO_PUSH` when a sample is completed and `FIFO_POP` when your frame has read it (`t_us=` is the completion time, `level=` the number held, `sample=` its number).
- **watermark, IRQ 1**: the chip raises its interrupt line when four samples are held; the log writes `IRQ 1` on the rise and `IRQ 0` on the fall.
- **FIFO_READ_FRAME, FIFO_DATA**: the read frame that empties the buffer, and the register it reads.
- **FIFO_OVERRUN**: a sample arrived while the buffer was full, so the oldest was thrown away (`dropped=` is its number).
- **CONT_START**: the chip started continuous conversions; `conv_us=` is the conversion time and `period_us=` the period.
- **WRITE line, STATUS_CLEAR**: `WRITE addr=<register> value=<byte>` for each byte you write; `STATUS_CLEAR` when you write 1 to clear a flag in STATUS (`por=1` for the brown-out flag).
- **BROWNOUT and POR**: the supply dipped and the chip lost its configuration; POR (power-on reset) is the flag in STATUS that reports it.
- **RESERVED_WRITE, FRAME_OVER, BAD_CMD**: a write to a reserved address, a frame longer than the chip allows, a command byte with bit 6 set.
- **chip log and serial log**: `tm24-a.log` and `uart-a.log`; messages call them `tm24.log` and `uart.log`; the chip log ends with an `END` line.
- **data line**: a line of the form `T=<ms> P=<Pa> C=<centi-degC>`; any other line is not counted as data.
- **host suite**: the grader's test of your pure functions; its cases are `crc_worked`, `comp_worked`, `crc_0` to `crc_7`, `comp_0` to `comp_23` and `fifo_0` to `fifo_5`, and `crc`, `comp`, `fifo` in a message name the function that was called.
- **run A, run B**: the two emulations of section 4, on the good part and on the rejected part.
