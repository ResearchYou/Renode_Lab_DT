# Spike C, part 1: Zephyr's driver suites as a judge of Renode's models

**Asked.** Do Zephyr's own driver test suites, unmodified, tell where a Renode model is wrong or missing? And how many
faults in a model do they catch?

**Answer: yes for what is missing, partly for what is wrong.** The suites name most absent blocks for which one could be built, but
not all: on the nRF52840, which has no PWM model, `pwm_api` passes two cases and then waits. Their view of a wrong model is
limited, see "Seeded faults".

Image `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1`
(`sha256:d20bbb79af01473394f1df9700eddb7744c0a7da65700225370cdf9f9af7f288`). No image was built.

| File | Content |
|---|---|
| `tests.tsv` | board and suite, 30 lines |
| `run_oracle.py TESTS.tsv OUT` | builds each suite, flies it, one line per suite in `OUT/oracle.tsv` |
| `can.sh OUT` | the two CAN suites against four variants of the controller; needs `models/TimedCAN.cs`, optionally `models/LabSTMCAN.cs` |
| `mutants.py` | seeds one fault at a time into `../timed-can/TimedCAN.cs` and asks both judges |

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p --cpu 4 --mem 6Gi --timeout 3000 \
  --collect /workspace/output --id rx-oracle-stock1 --out ~/lab-runs/rx/oracle-stock1 \
  --cmd 'cd /work/p && python3 run_oracle.py tests.tsv /workspace/output/o'
```

## Stock Renode, 30 suites in 392 s (rx-oracle-stock1)

| Reading | Suites |
|---|---|
| **A gap in Renode** | STM32 `can/api` (3 pass, 51 fail) and `can/timing`: the driver never leaves init. STM32 `adc`: no ADC. STM32 `uart_async` (10 fail): the USART has no DMA requests. nRF `adc` (6 fail): no SAADC. nRF `flash` (9 fail): no QSPI. nRF `temp_sensor`: no TEMP. `hwinfo` `test_clear_reset_cause` on both boards |
| **A fault, cause not found** | `counter_basic_api`, on both boards. Both stop first at `test_counter.c:804` (`test_all_channels_instance: nchan not equal`). On the nRF most later cases then fail in the tear-down with `-16`, so "10 fail" there is not ten faults |
| Passes | nRF `entropy`; STM32 `dac` only skips |
| Needs a wire or a typist, says nothing about the model | `pwm`, `gpio_basic`, `spi_loopback`, `uart_basic` |
| Does not build without a board alias | STM32 `i2c`, `wdt`, `pwm`, `rtc`, `flash`, `entropy`, `gpio`, `spi`, `dma`; nRF `i2c` |
| Undetermined | nRF `uart_async` (no result in 60 s virtual), nRF `wdt` (stays in its callback after the first case) |

So 13 of 30 suites say something about a model today. The others need an overlay with loop wires and aliases, which is work for a
few days and not a research question.

## A new model under the same judge (rx-oracle-can1, rx-oracle-can2)

`TimedSTMCAN`: `can/api pass 51 0 3`, `can/timing pass 1 0 1`. Stock: `fail 3 51 0`. The table is in
[../timed-can/README.md](../timed-can/README.md). In rx-oracle-can1 the row "stock with workaround" is void: the workaround
wrote to can1 and the board's `zephyr,canbus` is can2.

## Seeded faults

20 faults, one at a time, in the timed CAN controller and bus; the unchanged model passes both judges
(rx-mut0, rx-mut1, `mutants.py`).

| Caught by | Count | Which |
|---|---|---|
| Zephyr's suites (one node in loopback) | 5 of 20 | extended flag, remote flag, filter mask, high data word, length 8 read as 0 |
| the bus judge as it was | 6 of 20 | bit time, TEC +1 instead of +8, no status interrupt, length, arbitration reversed, no gap between frames |
| the bus judge after reading the survivors | 13 of 20 | also: ACK not needed, no suspend time, wrong rate unnoticed, no ACK exception, no automatic recovery, REC frozen, "sent" never reported |
| both together | 17 of 20 | |
| nobody | 3 | FIFO of two instead of three, one-shot mode ignored, abort ignored |

Zephyr's suites see registers and filters, and nothing of the bus: 51 passed tests say little about a CAN *bus*. The two judges
overlap in one fault only. That is the argument for a method with more than one oracle. The third row is not
independent, since its checks were written after the survivors were known; they were run on the saved traces, not in a new run.
The 20 faults were chosen by the author of the model.

## Not checked

- One run per suite. The virtual limit is 60 s and the real one 150 s.
- Whether a suite that passes on Renode also passes on the board. Zephyr's own CI says so for some boards; not looked up.
