# Journal of Andrei Ionescu

## Block 1, run 1 (~min 0)
Read the given modules first: CCSDS, telecommand and mode stuff look fine. New for me is this Zephyr/Renode setup, but it is just C. Wrote all three level-2 modules at once: predictive planner that projects the reported charge to eclipse entry with the payload off and requires 46 + 14.4 + 20 points; record keeps a static generation after load, zeroes reserved, CRCs the first 12 bytes and writes both copies; fault counts three EPS reports over 40, holds payload off 2 s, and trips ADCS after 500 ms without a rate report while bit 0 is set, holding it off 1 s. Expect host tests green on these, maybe the planner bounds need tuning. Let's see what the toolchain says.
Result: all 16 checks green on the first run, 34/34, 104/104 host cases. R11 worst 61.1% true charge vs 44 limit, R12 payload 59.6% of best, R13/R14/R15 all pass.
Feeling: confidence 5/5, satisfaction 5/5. Honestly smoother than our vendor toolchain; still, the CLI-only workflow (no debugger, no memory view, can't cat a log without a file tool) is annoying, and Zephyr hides everything behind Kconfig/devicetree for no reason here.
Next: nothing needed, task passed.

