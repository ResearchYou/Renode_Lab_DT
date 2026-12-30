# Journal of Cristian Neagu

## Block 1, run 1 (~min 4)
Running the untouched starter to see what the leaderboard says. Got 24/102, 6 checks red: hk-deadline/hk-latency late right at CAL and the whole second science pass, science missing blocks 233-258, uplink crc mismatch at the end, dump-log dead at 7.0/8.6, and safe mode.
Looking at main.c/meteo.c: CAL takes the info_lock semaphore for ~20ms, blocking bus_sched (prio 2) behind meteo (prio 10). Also meteo holds info_lock then takes log_lock, while logbook holds log_lock and takes info_lock in logbook_format -> classic deadlock. And execute_cmd runs in the UART ISR doing params_crc + params_persist.
Plan: move info_lock to a mutex, compute CAL outside the lock, release info_lock before logbook_add_meteo, defer CMD handling from the ISR to a thread, and make the ACK/cmd_count/param update atomic vs HK. Expect HK latency to drop and deadlock to go away.
Feeling: confidence 3/5, frustration 2/5. At 2am I just want green checks, copying patterns from the hints.
Next: edit and rerun.

## Block 1, run 2 (~min 14)
Did: changed info_lock to mutex, moved CAL compute out of the lock, released info_lock before logbook add, moved CMD execution to an uplink thread via msgq so the ISR only queues, wrapped params_set/cmd_count/ACK under info_lock, fixed sync draining and trace thread mapping.
Expect: HK latency fine, dump deadlock gone, science back.
Result: 102/102, all 12 checks green on the first patched run. p99 0.7 ms max 1.0 ms. CAL window max ~0.6 ms.
Feeling: confidence 5/5, frustration 1/5. Nice, leaderboard points. The deadlock at 7.0 was the sneaky one (two locks in opposite order), moving commands out of the ISR fixed the uplink ordering.
Next: done, go get pizza.
BLOCK DONE

