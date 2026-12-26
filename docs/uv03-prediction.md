# uv03 prediction (committed before the first run)

Task uv03, build step 1 of UndaVerde. No run in this task had started when this file was
committed. Values are predictions from `factory/plans/undaverde/SPEC.md`, `corridor.py`,
`tm02.md` (TideMark step 1), `drv-spike` Q3/Q5 and the ledger.

## The eight assumed constants

| Constant | Spec assumption | Prediction on the Renode twin | Why |
|---|---:|---:|---|
| `FW_BOOT_US` | 10 000 us | 100..500 us (point 100 us) | tm02 first SPI frame after main is at 100 us and `SMOKE BOOT at=0`; Renode executes boot code in a few hundred microseconds, much faster than the 10 ms allowance |
| `LAMP_WRITE_US` | 3 us | 0..3 us (point 0 us) | a GPIO write calls the receiver `OnGPIO` synchronously in the register write; with `SyncTime` the timestamp is the write microsecond plus cycle delay, well under the 3 us assumption |
| `CONTROL_LOOP_US` | 1000 us | median 1000 us, jitter 0..100 us (point 1000/1000) | fixed 2 kHz Zephyr tick (`CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`), `k_sleep` of one bench ms is two ticks; loop work adds a few hundred cycles inside the 100 us quantum |
| `FRAME_REACTION_US` | 103 us | 100..300 us (point 101 us) | USART RX interrupt on the 100 us quantum (Q3 measured 101 us raise-to-read); frame handling in the ISR sets a lamp; the 3 us work item of tm02 is a lower bound |
| `FAULT_REACTION_US` | 0 us | 101..200 us (point 101 us) | GPIO EXTI interrupt is serviced at the next quantum boundary like Q3, not at zero |
| `PRESS_HOLD_MS` | 120 ms | 120.0 ms exactly (120000 us) | the model's press hold is a LimitTimer at 120 ms; the edge timestamps are virtual microseconds |
| `BOOT_ALIVE_US` | 500 000 us | 500..510 ms (point 502 ms) | centre firmware sleeps to 500 ms of uptime; its boot time to main adds sub-millisecond to a few ms |
| `UART_TX_US` | 0 us | 0 us | TRUSTED.md (tm02): Renode UART output takes no virtual time; hub/file timestamps coincide |

## GPIO input driven by a C# model

Yes, expected to work. A C# peripheral exposes public `GPIO` output properties (`button`,
`fault`, `strap0`, `strap1`) and the platform description connects them to STM32 GPIO port
pins, the form `Miscellaneous.Button @ gpioPortA -> gpioPortA@0` uses in the board `.repl`
and `IRQ -> nvic@62` uses in TM24: `signal_head: Miscellaneous.SignalHead @ sysbus
0x50000000 { button -> gpioPortC@0; fault -> gpioPortC@1; strap0 -> gpioPortC@2; strap1 ->
gpioPortC@3 }`. The board's `STM32_GPIOPort` receives the write through its `IGPIOReceiver`
input connection; Zephyr reads the input pin and EXTI sees the edge. If that form fails,
the next two attempts are the `gpioPortC: { 0 -> signal_head@0 }` map form and separate
per-connection `LoadPlatformDescriptionFromString` lines. Lamp outputs use the proven
direction `gpioPortB: { 0 -> signal_head@0 ... }` (`IGPIOReceiver.OnGPIO`).

## Cost and repeatability

| Run | Prediction wall | Prediction peak MiB | Basis |
|---|---:|---:|---|
| 60 virtual s, 5 machines | 110..150 s (point 130 s) | 1300..1700 (point 1500) | spec section 8: 2.13 wall s per virtual s for 5 machines in QuakeNet, four controllers light; tm02 one machine 0.79 GiB |
| 90 virtual s, 5 machines | 170..220 s (point 190 s) | 1400..1800 (point 1600) | same, `90 x 2.13 = 192 s`; risk 200 s threshold |

Two runs of the same seed in one pod: predicted byte-identical `lamps<i>.log` (all four)
and `bus.log`, as tm02 got for its model and UART logs with serial execution, deterministic
C# draws and a fixed 2 kHz tick. CPU host load can change wall time but not virtual edge
times; any difference in a lamp log would be a finding.