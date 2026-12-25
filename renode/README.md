# The emulated hardware

One nRF52840 (Cortex-M4F at 64 MHz, Zephyr board `nrf52840dk/nrf52840`), and the vault hub at `0x50030000` with its
interrupt on line 45. `uart0` is your debug log; the report shows it and grades nothing in it.

| Offset | Access | Content |
|---|---|---|
| `0x00` | read | `0x50564C54` |
| `0x04` | read | 1: an entry waits; reading takes the interrupt back |
| `0x08` | read | slot of the entry |
| `0x10` to `0x24` | read | the six digits |
| `0x40` | write | the answer: 1 OPEN, 2 WRONG, 3 LOCKED |
| `0x44` | write | the bolt: 1 open, 0 closed |
| `0x50` | write | word index in the store, 0 to 4095 |
| `0x54` | write | program that word; bits can only be cleared |
| `0x5C` | read | that word |
| `0x80` to `0xBC` | read | PIN of slot 0 to 15 |

- The chip's own flash cannot be written here: the emulator has no flash controller. Use the hub's store.
- A reset that the firmware asks for loses the RAM too, as a cut does.
- The processor executes one instruction in 1/64 us.
