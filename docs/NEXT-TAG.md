# SlideStage: for the next image

What the round of `ss10-l1` (1 January 2027, six of six passed, five at the first judged run, all with `idle`) asks for. Nothing here changes
a check.

1. **TIM2 at a glance** in "What you get" or `renode/README.md` (four of six participants named it as the worst or the longest stop): its
   interrupt is number 28 (`TIM2_IRQn`), its clock is bit 0 of `RCC_APB1ENR`, and a table of the registers a one-tick timer needs (`CR1`,
   `DIER`, `SR`, `EGR`, `CNT`, `PSC`, `ARR`). Say that writing `UG` in `EGR` raises an update event: with the interrupt on, it is pending at
   once, also in the NVIC, and the first pulse comes immediately (one participant lost a run and 15 minutes to it).
2. Define `um` (micrometre) at its first use.
3. The name `tick` stands for the timer's count (1 to 10 us) and for the emulator's step of 20 us: give the second another name.
4. One sentence that `trusted-inputs` compares the given files, in the table of the checks.
5. May `sqrt` of the C library be used on the board: yes or no, in the row of `ss_interval_us`. Two participants wrote an integer square root
   because the statement is silent.
6. Two more sample host tests: a negative tie of `ss_steps_to_um` (-4 gives -42) and `total = 1` of `ss_interval_us`.
