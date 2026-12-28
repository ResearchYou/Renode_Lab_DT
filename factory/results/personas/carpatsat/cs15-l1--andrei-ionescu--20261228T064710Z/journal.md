# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 10)
Read the starter first, then the problem statement. The four empty modules are straightforward: CCSDS header, HMAC-checked telecommand with the counter window, the mode machine with the 10-calm/3-fast counters, and the HK field. Wrote all four in one go. Main.c already handles the 50 ms loop and calls the modules.
Expect: host tests mostly green; bench should run. I kept the MAC check before trusting opcode/counter and only spend the counter after it passes.
Feeling: confidence 4/5, frustration 1/5. Nothing exotic here, just Zephyr boilerplate.
Next: run-twin and see what the host suite says.

## Block 1, after run 1 (~min 35)
Result: 66/66 host cases, 11/11 bench checks, 24/24 points. All green on the first run. Worst HK jitter 19 ms, R3 49 ms, steps 23 ms; 0 wrong answers. The whole thing took one build.
Feeling: confidence 5/5, frustration 1/5. Honestly easier than the STM32 HAL bring-up at work; the HAL hides less than Zephyr's Kconfig here.
Next: nothing left at level 1. If there is a level 2 I will take it; otherwise I am done and want to show this to my team lead.

BLOCK DONE

