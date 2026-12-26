# Journal of Andrei Ionescu

## Block 1, pre-run 1 (~min 18)
Skimmed the starter first, then the problem statement (Zephyr/renode is new to me). Implemented the level-1 TODOs: E2E DLC/CRC/counter check, 0x300 conversions/timeout/recovery, 0x210 door packing and routing in on_body, plus UDS 10 01/10 03, 22 F1 95 and NRC 31 for unknown DIDs. I think PackPower raw scaling is /100000 for kW from 0.1 V * 0.1 A; the comments call it /1000 on physical units. Expect build and native-tests to show whether the host tests agree.
Feeling: confidence 3/5, frustration 1/5.
Next: run-twin and read host_tests.log.

## Block 1, post-run 1 (~min 22)
Result: everything passed on the first run, 23/23, 151/151 host cases. The PackPower /100000 scale was right. Build and report are clean.
Feeling: confidence 5/5, frustration 1/5. Annoying that Renode/Zephyr setup took reading time, but the CAN/E2E logic is standard automotive stuff.
Next: session done at level 1.