# The emulated hardware

One STM32F4 Discovery (Cortex-M4F, Zephyr 4.4.1, 168 MHz) and the trusted bench `PartiBench` on the
system bus at `0x50000000`. The bench is the fan-coil unit: it offers jobs in a mailbox, logs the
valve command and the heartbeat that the harness's control loop writes, watches the forbidden
words and records fault entries through CPU hooks. It writes its own side to `bench.log` and
grades nothing the firmware prints on the console.

The bench's register window (`firmware/src/ps_glue.c` holds the same offsets):

| Offset | Access | Meaning |
|---|---|---|
| `0x00` | write | `HEART`, written by the control loop every 10 ms |
| `0x08` | write | `VALVE v=`, the command the control loop applies |
| `0x10` | read | id of the oldest offered job, 0 if none |
| `0x14` | read | its release flag |
| `0x20..0x3C` | read | its `struct ps_orders`, eight words |
| `0x40` | write | acknowledge that id |
| `0x50..0x64` | write | answer: id, status, cmd, kind, address, thread |
| `0x68` | write | commit the answer |
| `0x70` | write | arm: the bench places the secret and watches from here |
| `0x74` | write | `STOLEN` |

All of these are privileged-only: no grant of the plugin covers `0x50000000`.

## The report

After a run, `/workspace/output/results.json` and `/workspace/output/report.html` show the score
and one row per check (`build`, `host-tests`, `trusted-inputs`, `run-completes`, then the run
checks). `build.log` holds the compiler output, `host_tests.log` the pure-function cases,
`plan.txt` the drawn plan and `bench.log` the bench's event log; `renode.log` and `console.log`
are Renode's and the firmware's console output.

## Reading `bench.log`

Each line is `<t_us> KIND ...` in virtual microseconds; `MODEL partisafe 1 level= seed=` is the
first line and `END` the last. The events:

- `JOB id= kind=` -- the bench offered a job (kind: honest, write/read neighbour, write far,
  write stack, write valve, kernel object, hang, late, range, toctou, release).
- `RUN id= kind= npriv= tid=` -- the plugin entry was reached with the orders in the box; `npriv=1`
  is the unprivileged user thread.
- `FAULT reason= addr= tid=` -- the fatal handler was entered: reason, faulting address, thread.
- `TOUCH name` -- a watched word was written.
- `PEEK id= w=` -- the word a read job copied into the scratch, read back after its answer.
- `STOLEN` -- the semaphore that is not the plugin's was given.
- `ANS id= st= cmd= kind= addr= tid=` -- the firmware answered a job; `st=` is `OK`, `FAULT`,
  `TIMEOUT`, `REJECT` or `QUAR`.
- `VALVE v=`, `HEART` -- the control loop's writes; `STAMP` every 100 ms from the bench's clock.

The run is judged only from `bench.log` and the plan: an absent `MODEL`, `END`, `STAMP` or `JOB`
makes the run void, an absent answer or a late event fails its check.
