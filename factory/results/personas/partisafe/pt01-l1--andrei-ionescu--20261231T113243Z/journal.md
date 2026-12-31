# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 5)
Read the starter tree first, then the problem statement. Classic Zephyr userspace exercise: pure helpers + memory domain + unprivileged thread. I wrote all six pure functions and the whole supervisor in one go (I know how MPU domains work from STM32; Zephyr API names are the only guess). Domain grants scratch (256), the plugin stack (1024) and z_libc_partition; the done semaphore is granted to the thread; faults answered right in ps_on_fault with ps_classify + address; plugin lower priority than main/control loop.
Expect: host tests green, then a run where the wall stops the bad writes and faults get reported.
Feeling: confidence 4/5, a bit annoyed I can't look up Zephyr headers with ls/grep.
Next: check host suite, then run-twin.

## Block 1, after run 1 / before run 2 (~min 9)
Host suite 29/29 green. Twin build failed: in Zephyr 4.4 K_NO_WAIT is a k_timeout_t struct, I OR'd it with K_USER. Moved K_USER into the options argument.
Expect: build passes and the run checks start reporting.
Feeling: confidence 3/5, irritation 4/5 at Zephyr changing macros from the STM32 headers I know.
Next: run-twin.

## Block 1, after run 2 (~min 14)
Result: PASS 25/25, 12/12 checks, all 6.4 s of plan done. Unprivileged, honest, wall-write, wall-read, report, held, restart, heartbeat all green.
Why it worked: the wall is just the domain list (scratch 256, plugin stack 1024, z_libc_partition) plus the single semaphore grant; fault handler answers immediately and gives the sem. The lower-priority user thread never starves the control loop.
Feeling: confidence 5/5, satisfaction 5/5. Annoyed at the 10-minute K_NO_WAIT macro surprise, but that is a one-line fix and Zephyr 4.4 is otherwise sane. 90 typed lines for a 25-point task in two runs is a good ratio.
Next: done passing; write feedback.
BLOCK DONE

