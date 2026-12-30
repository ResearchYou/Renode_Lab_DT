# The emulated hardware

One STM32F4 Discovery (Cortex-M4F, Zephyr 4.4.1), and the trusted handheld reader `ReaderPeer` on
USART2 (PA2/PA3, `usart2` in `firmware/boards/stm32f4_disco.overlay`, 38400 baud). USART4 (PC10/PC11)
is the console; the reader logs its own side of the wire to `reader.log` and grades nothing the
firmware prints on the console.

The reader's register window at `0x50000000` (`firmware/src/ml_io.c` holds the same offsets):

| Offset | Access | Gives or does |
|---|---|---|
| `0x000` | read | the meter's own address |
| `0x004` | write | ask for a register by number; the reader latches the value of its latest request for that register |
| `0x008` | read | bit 31 ready, bits 15..0 length of the value just asked for |
| `0x100 + 4*i` | read | bytes `4*i .. 4*i+3` of the latched value, little end first |

`ml_reg_read` in `firmware/src/ml_io.c` does the three accesses for you. The receive interrupt is
harness-owned and only queues bytes; `ml_byte_get(b, wait_us)` blocks up to `wait_us` and `0` polls.

The run's `reader.log` is under `/workspace/output/reader.log` after a graded run.
