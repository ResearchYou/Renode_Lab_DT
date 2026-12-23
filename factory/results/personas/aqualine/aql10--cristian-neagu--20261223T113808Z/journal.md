# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Skimmed the task, skipped the long intro, went straight to control.c and the TODO comments. The spec is pretty much written out in the comments so I filled all four functions in one shot: level hysteresis with overtemp stop, turbidity latch with 2 s reopen timer, alarm word ORing sched bits, and the chlorine PI with the 180 fail-safe. Expect most checks to go green; probably messed up some units or edge case on the PI. Running now.

Result: 33/33 points, all green on the first run! Chlorine 100% in band, dose-response rose 25 mL/h, level 1152..1848 mm, valve closed in 119 ms and reopened at 26.01 s. scada-mirror had one early sample off (t=1s flow 2660 vs 2351) but still 97%.
Feeling: confidence 5/5, happy. First try and done before the pizza gets cold.
Next: nothing left, submit.

BLOCK DONE