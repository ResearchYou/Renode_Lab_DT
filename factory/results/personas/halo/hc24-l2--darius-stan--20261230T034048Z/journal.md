# Journal of Darius Stan

## Block 1, run 1 (~min 8)
Ran the twin on the starter first. 6/12 checks pass, 24/102 points. The report lines are long but the big ones are CAL at 3 s making HK 10-20 ms late, missing science blocks, ACK param_crc mismatch, DUMP_LOG text wrong, and safe mode at frame 693. I skimmed main.c and halo.h glossary: info_lock is a plain semaphore, glossary says mutex has priority inheritance. Also CAL loop looks like it writes the single-precision value over the good double value in params.c. I changed info_lock to a mutex, raised meteo above telemetry, moved the calibration/publish work outside the lock, and let params_cal_verify stop overwriting. I did not get to the dump/uplink stuff yet (ran out of typing for this block). Expect CAL windows and latency to get better, maybe dump still red.
Result: wow 67/102, 10/12 checks pass now. CAL latency dropped from 24 ms to 0.6 ms, uplink/dump/science are green. Only thing red is command script around 6.5 s making HK 2-7 ms late.
Next: the CMD handler runs inside the UART interrupt and does ACK CRC and logging there; I moved commands into a small queue and a separate uplink thread (prio 3) so the interrupt just queues and returns. Typing was 30 lines this block, 30 min charged. Expect script HK late frames to go away.
Feeling: confidence 4/5, fatigue 3/5. This C stuff is weird but the verdict tells me where to look.

## Block 1, run 3 (~min 30)
Result: 102/102, all 12 checks green, max HK latency 0.7 ms. Done!
Feeling: confidence 5/5, excited. The twin is like an online judge with a huge statement; once I stopped reading and just looked at the failing verdict + numbers it went fast.
BLOCK DONE

