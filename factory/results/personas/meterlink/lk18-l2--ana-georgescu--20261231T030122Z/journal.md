# Journal of Ana Georgescu

## Block 1, pre-run 1 (~min 0)
Read the whole statement once, plus renode/README and the starter. This is HDLC-ish LAPB: modulo-8 N(S)/N(R), window from connect, RNR pause, 200 ms retransmit, cumulative ack, 2 s idle. Starter's level-1 reassembly and refusal code is sound; the TODOs map cleanly onto the statement.
Implemented:
- `ml_may_send(vs, va, w)`: outstanding count `(vs - va) & 7 < w`.
- `ml_acked(nr, va, vs)`: distance `(nr - va) & 7`, valid if `<= (vs - va) & 7`, else 0. Matches E1-level host cases.
- `meterlink.c`: window/max-info from connect, per-seq copy of sent info fields, slice answer at `min(max_info, remaining)` using `size_t send_off`, burst on request/ack, pause on RNR and resend from N(R) on RR, 200 ms retransmit timer restarted on every send and on forward ack, stopped under RNR, cumulative ack via `ml_acked`, timeout 2 s on good frames only.
12 typed lines over pace this block, acceptable. This is a fairly mechanical extension of level 1 — realistic lab, though the statement is dense; students will trip on timer restart semantics and N(R) validation.
Expect: host tests already green (`check` 5/5). Twin should mostly pass; risk areas are exact window timing (R10), RNR resume (R12), and the retransmit timer edge in E6.
Feeling: confidence 4/5, frustration 1/5, mostly curiosity about the twin's timing model.
Next: run-twin.

## Block 1, run 1 (~min 31)
Ran the twin. 44/44, all 18 checks green on the first run (seed 394864432). Host suite also 1138/1138 randomised cases.
Notes for mentors / realism:
- Statement is well written but dense; the hard parts for students will be R13's timer restart rule (restart on every send, not just oldest), R12's "resend everything from its R then continue", and R14 duplicate handling (answer RR only, no register read). The starter's TODO ordering is a good ladder.
- Emulator realism: byte transmission takes zero simulated time, and `ml_send` holds `irq_lock` across the whole frame; on a real 38400-baud port a long frame (~68 bytes) is ~18 ms and the receive ISR keeps running. Also no inter-frame gap or turnaround modelling. Fine for teaching link-layer sequencing; worth saying aloud to students that the twin ignores bit time.
- The `ml_byte_get` wait/timeout design is clean; blocking with a deadline-derived wait stays well inside the CPU budget (14 s wall).
- One nit: the README says `bash firmware/tests/run.sh` but the participant terminal only accepts `check`/`run-twin`; `check` covered it.
Nothing stuck, no hints needed. Done in ~31 min including reading.
BLOCK DONE

