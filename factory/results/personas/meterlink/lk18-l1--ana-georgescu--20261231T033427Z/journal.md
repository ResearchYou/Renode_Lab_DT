# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md fully once. The setup is a standard HDLC-like framing over a byte queue, Zephyr thread. Rules R1-R15 are clear; nothing exotic. The two functions in `ml_frame.c` take the CRC and stuffing; `ml_run` needs connect/disconnect/refuse, one-frame request/answer, duplicate detect via N(S), and a 2 s idle timer. I'll write both files now, check the host suite with `check` first, then one run-twin. Not using hints unless the twin misbehaves.

## Block 1, pre-run (~min 40)
Doing: wrote ml_fcs/ml_build/ml_rx_byte (X-25, stuffing, short/long/bad-FCS/esc-tail rejection) and ml_run (connect/disconnect accepted, refusal, reassembly with RR, one-frame answer, N(S) duplicate -> RR, 2 s idle timeout). Host `check` passed 3/3.
Expect: host-tests green; most twin checks green, maybe an edge in idle or sequence.
Feeling: confidence 4/5, frustration 1/5. The spec is complete, though the typing allowance forced me to compact lines awkwardly.
Next: run-twin once and read the first red check.

## Block 1, post-run (~min 44)
Result: run-twin passed 12/12 checks, 27/27 points on the first run (host 395/395). Build, framing, connect, reads, split, sequence, ignores, once, idle-end all green.
Feeling: confidence 5/5, satisfaction high. Nothing surprising; the twin behaved as the spec says.
Mentor notes: (1) The typing-line accounting is strict: a straightforward implementation is ~166 lines, slightly over the 160-line hard block allowance, which forces awkward line compaction; students who write verbose comments or split declarations will hit the block restore. (2) The given ml_io.c `ml_send` holds irq_lock while polling out bytes; realistic enough for a lab but on real hardware you would use uart_tx with a semaphore. (3) `ml_now_us` wraps every ~25 s and relies on the keep_time timer; students who call it only rarely could see a wrap, though the harness timer covers it. (4) The spec is very complete; the main student trap is repeated-request handling (duplicate N(S) must answer RR without re-reading) and resetting R/S on reconnect. (5) Renode timing ignores baud/bit time; fine for level 1, worth telling students.
BLOCK DONE