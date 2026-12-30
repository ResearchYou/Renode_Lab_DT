# The emulated hardware

One STM32F4 Discovery (Cortex-M4F, Zephyr 4.4.1, 168 MHz) and the trusted plant `PanelPlant` on the
system bus at `0x50000000`. The plant plays the drawn plan: the pump's five fields, the rotary
encoder and the silence, acknowledge and push keys on PC0..PC4 (5..20 ms bounce on every gross
edge), the display frames written over SPI1, the buzzer on PB5 and the lamp on PB6. It writes its
own side to `panel.log` and grades nothing the firmware prints on the console (USART4, PC10/PC11).

The plant's register window (`firmware/src/mp_io.c` holds the same offsets):

| Offset | Access | Gives |
|---|---|---|
| `0x00` | read | `flow_mlh`, measured flow (signed) |
| `0x04` | read | `reservoir_ml` |
| `0x08` | read | `pressure_mmhg` |
| `0x0C` | read | `air_ul` |
| `0x10` | read | `battery_pct` |

All five are the snapshot of the last plant change; other offsets read 0 and writes are ignored.
`mp_pump_read` in `firmware/src/mp_io.c` copies the five registers into `struct mp_pump`.

Pins:

| Line | Pin | Direction |
|---|---|---|
| encoder A, B, silence, ack, push | PC0, PC1, PC2, PC3, PC4 | plant drives, firmware reads (poll or `mp_on_input` callback) |
| display: SCK, MISO, MOSI, CS | PA5, PA6, PA7, PA4 | firmware SPI1; `mp_display_write` hides the frame |
| buzzer, lamp | PB5, PB6 | firmware outputs (`mp_buzzer`, `mp_lamp`) |
| console | PC11, PC10 | USART4 |

`mp_sleep_us` sleeps on the 500 us tick (`CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`, tickless off), and
`mp_now_us` is the firmware's microsecond clock. `panel.log` (`<t_us> S|EV|IN|D|BZ|LAMP|STAMP|END`)
is under `/workspace/output/panel.log` after a graded run. The run's `results.json` and
`report.html` are beside it.