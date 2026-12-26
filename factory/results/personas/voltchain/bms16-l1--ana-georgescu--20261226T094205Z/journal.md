# Journal of Ana Georgescu

## Block 1, min ~10
Read problem.md completely once. chain.c and bms.c look already implemented; the real stubs are soc_update, limits_update and protect_update in proto.c (balance_update is done). Filled all three: per-cell coulomb counting with cell 6 at 10 Ah, OCV mean after 2 s rest, derating tables with charge latch, protection flags/one-shot opening with 50 A guard and comms never opening. Expect host tests and the twin to behave; main worry is SoC accuracy at the 17 s mark and whether the OCV correction from the mean of reported cell voltages is near enough to true pack SoC.
Feeling: confidence 4/5, frustration 1/5 (shell tool was refused, so I cannot run the host tests directly).
Next: run the twin once and read the report.

## Block 1, run 1 (~min 15)
Doing: ran the twin with the three proto.c implementations; no hints taken.
Result: 34/34 points, 18/18 checks PASS on the first run; SoC 400/400 samples inside +-5 % and inside +-2 % after rest. Taper hit 6 A at 8.05 s, F7 opened at 35.148 s after the 120 ms in-band hold, balancing bled cell 13 for 3.00 s of rest.
Feeling: confidence 5/5, satisfaction high; frustration 1/5 only that the local host-test command was not runnable through the blocked shell, so I relied on the twin.
Mentor notes for the lab: the starter already ships working chain.c and bms.c here, so all the challenge sits in proto.c; that is realistic enough, but the brief's level table may mislead students into thinking every TODO is open. The F6 timing (410 ms detect, 203 ms gap) and the 50 A/120 ms opening hold are well calibrated. Hardware realism: the instantaneous 4.200 V false OV from module 2 is plausible as a sense-wire/open-wire fault; a real CMU would flag OPEN_WIRE, here status bit 2 is ignored by the checks. Students will struggle most with the stale-seq vs bad-CRC distinction (F9 vs F5/F8) and with the charge latch release condition; both are clearly explained in problem.md and the host tests.
Next: done; session passed.

