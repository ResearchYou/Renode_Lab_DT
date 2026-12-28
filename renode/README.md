# SteadyCut emulated hardware

The evaluation runs one STM32F4 (`stm32f4_disco`, Zephyr 4.4.1) with the lab's spindle-motor
plant on the bus at `0x50000000`. The bridge is driven through `sc.h` only: TIM1 CH1..3 carry the
duty and PD0..2 the enables. PB5..7 are the Hall lines A, B, C and PB8 the over-current line.
The plant's registers hold the command number at `0x04`, the commanded rpm at `0x08` and the
three phase currents in mA at `0x10`, `0x14` and `0x18`; the layer `sc_io.c` reads them for you.
The plant's motor model and its plan for a run are trusted and are not in this directory.
