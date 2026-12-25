# How your firmware is run

You do not write or edit a Renode script in this lab. Pressing Run starts the trusted
harness, which:

1. builds `firmware/` for `stm32f4_disco` (your flight computer, FC) and builds the trusted
   bus controller (BC);
2. starts Renode with two STM32F4 machines: `n0` runs your ELF, `n1` runs the BC. Their
   USART3s are joined by one UART hub (halobus) and their USART1s by another (halolink);
3. runs 10.6 virtual seconds with a 100 µs time quantum, so both machines see the same
   clock and timing results repeat from run to run;
4. scores the BC's evidence log with the twelve checks of the task statement.

What comes back in the report and in `output/`:

| File | What it is |
|---|---|
| `report.html`, `results.json` | The twelve checks, the HK latency plot, per-window statistics |
| `fc_console.log` | Everything your firmware printed on its console UART (USART2) |
| `bc_evidence.log` | What the BC measured: one line per frame, command, block and reply |
| `build.log` | The compiler output of your firmware |
| `renode.log` | Renode's own messages; useful only when the run did not start or did not finish |

The run length, the plan (when CAL windows, bursts and DUMP_LOG arrive) and the BC are fixed
and cannot be changed from `firmware/`.
