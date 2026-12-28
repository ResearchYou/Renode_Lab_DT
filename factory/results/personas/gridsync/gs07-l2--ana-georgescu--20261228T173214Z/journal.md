# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the whole problem once and the starter sources. Level 1 works; the five level-2 functions are stubs. I'll implement them in one go: BMCA + masters table with a 2 s timeout (Announce is 0.5 s, one lost gives a 1 s gap, 2 s is inside the 2.5 s limit), asymmetry minus in the filter, a median filter over recent clean exchanges, and holdover = integral term only. On the filter: a late message adds positive delay to ms or sm, and round-trip (ms+sm)/2 is delay only, so I can gate spikes on round-trip delay relative to its running minimum, then median the last 5. Will retune the PI gains because the median adds lag.

## Block 1, run 1 (~min 38 due to 150 typed lines)
Doing: implemented BMCA ordered compare, masters table with 2 s timeout, asymmetry-subtracted median filter (5 samples, round-trip delay gate for late messages), PI retuned Kp=1.5 Ki=1, holdover returns integral only, quality_lost returns HOLDOVER only if was locked.
Expect: sample tests pass (they do, 0 failed). Twin should build and hopefully pass acquire/accuracy; watch for swinging servo because of median lag and for honest-quality around holdover.
Result: all 15 checks pass, 31/31. Host suite 115/115. Locked at 5.59 s, max error 0.331 us, holdover error 0.480 us, recovery 1.93 s. No hints used.
Feeling: confidence 5/5, frustration 1/5. The scenario behaved like real PTP: late messages are one-sided delay spikes, asymmetry sign matters, median adds lag that needed lower gains, and the learned integral is the right holdover rate.
Next: done. Mentoring notes: students will trip on asymmetry sign, the median delay vs PI gain interaction, and on HOLDOVER vs UNSYNC after a loss; the 2.5 s Announce timeout is another easy off-by-one. Realism note: the emulated hardware has no usable timers/RTC (read 0), which differs from any real nRF/STM32 target, and gc_now_ns moving in ~1 ms steps means software timestamping cannot be used; the exchange timestamps from registers hide that.
BLOCK DONE