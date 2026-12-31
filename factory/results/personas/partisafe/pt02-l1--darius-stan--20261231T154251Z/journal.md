# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed `problem/problem.md`, mostly looked at the examples E1-E5 and the jobs/checks tables. It's C with kernel stuff I don't really know. The six pure functions look like normal Python logic I can do: power of two rounding, alignment check, overlap check, classify numbers, wait 0. Did that in `src/ps_pure.c` (source: problem.md "The pure functions", E1-E4).
For `src/supervisor.c` I copied the style from the kernel calls table in problem.md (source: problem.md "Kernel calls you need"): made a mem domain with scratch 256, stack 1024, libc partition, created an unprivileged thread with K_USER, granted the semaphore, wait on sem, answer OK with box->cmd. On fault, answer FAULT with classify and address from the handler (source: problem.md R5, "The jobs" for what plugin may reach). I also started a baseline run first by mistake before editing, it is still cooking.

## Block 1, baseline run (~min 10)
Doing: ran the starter by accident first.
Result: build green, but host-tests red (69/106) because ps_pure was placeholders. Run aborted there, 9 checks not run. Lost one run.
Feeling: confidence 1/5, frustration 3/5. Should have edited first.

## Block 1, after pure fix (~min 22)
Doing: fixed ps_pure.c for real (size, legal, layout, classify, wait=0). I also wrote supervisor.c but the tool said block was 107 typed lines over 40-line allowance, so I reverted supervisor for now and only kept ps_pure. Ran `check`.
Result: 29/29 sample host tests green. Typing 22 lines, block will cost 22 min.
Feeling: confidence 3/5, frustration 2/5. Pure parts are easy Python-ish logic. The typing limit thing is annoying.
Next: write supervisor.c in the next block and run the twin.

BLOCK DONE

## Block 2, before run (~min 22+)
Doing: wrote supervisor.c: domain with ps_scratch 256, ps_plugin_stack 1024, z_libc_partition; unprivileged K_USER thread per job, granted sem_plug; wait on sem; answer OK with box->cmd and update held. ps_on_fault answers FAULT with ps_classify(reason), address, thread, then gives sem to wake supervisor (source: problem.md "Kernel calls you need", R5, "What the plugin may reach"). Kept it squished into ~36 lines because of the typing limit.
Expect: build, host-tests green; maybe unprivileged/honest/report green. If wall-read/write red, neighbour is in the domain somehow.
Feeling: confidence 3/5, frustration 2/5. The domain API is a lot of weird names.
Next: run-twin.

## Block 2, after run (~min 53)
Doing: ran run-twin with supervisor.c.
Result: 25/25, all 12 checks green! Even wall-read, wall-write, report, restart, heartbeat all passed first try. Pure functions 104/104.
Feeling: confidence 5/5, surprise 4/5. Didn't expect all of it to work in C on first real run. The twin is cool but the problem text was way too long.
Next: done.

BLOCK DONE