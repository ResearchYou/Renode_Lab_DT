# The simulated board

The files that run are in [`harness/renode/`](../harness/renode), out of reach of the
participant's build. This page is for reading.

| | Level 3 | Level 4 |
|---|---|---|
| Script | `level3.resc` | `level4.resc` |
| Board | Renode's `stm32f4_discovery-kit.repl` | `level4.repl`: CPU, 16 KiB of program flash, 128 KiB RAM, USART1 |
| Flash for records | Renode's memory: takes any store | `NorSectors`: a word can be programmed once per erase, and only through `FLASH_CR` |
| Host | `MockUSBHIDHost` at `0x50000000` | `PowerCutBench` at `0x50000000`, which is also the power supply |
| A power cut | after requests 6 and 20, one second after power-on | in the middle of a flash operation |

Registers of the host, the same in both levels: `0x00` status (bit 0 request waiting, bit 2
touch, bit 3 script done), `0x04` control (bit 0 request taken, bit 1 answer ready), `0x100` the
request, `0x200` the answer.
