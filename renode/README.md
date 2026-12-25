# The emulated hardware

One STM32F4 (Cortex-M4, Zephyr board `stm32f4_disco`) that executes 16 million instructions a second. It has an audio codec at
`0x50000000` with its interrupt on line 62. USART2 is your debug log; the report shows it and grades nothing in it.

`src/codec.c` wraps the codec's registers; you need the table only to read that file.

| Offset | Access | Content |
|---|---|---|
| `0x00` | read | `0x47564F43` |
| `0x04` | read | bit 0: half 0 is filled, bit 1: half 1 is filled, bit 2: the clock is lost (level 2). Reading clears them and takes the interrupt back |
| `0x08` | write | address of `rx`: 256 samples, 4-byte aligned, in the SRAM at `0x20000000` |
| `0x0C` | write | address of `tx`, the same |
| `0x10` | write | 1: start the transfers with the first sample. 0: stop |
| `0x14` | write | 0 or 1: this half of `tx` is final |
| `0x18` | read | the gain of the half that was filled last, 4096 is 1.0 (level 2; 4096 at level 1) |

- The codec has a clock of its own that starts at power-on. While it does not transfer it plays silence, and what it hears is lost.
- An address that is not aligned or not in the SRAM is refused; the codec then does not start.
- The processor has no floating-point unit: `float` works, through library functions that calculate with whole numbers.
