# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once and the given code. Level 1 is a synchronous poll loop calling transact(); it cannot do pipelines, stalls or reconnect correctly because it blocks in transact and has no per-client queue.
Realism note: timeout 200 ms in starter vs 300 ms reference; use 300 ms. Poll loop is single threaded so transactions block socket reads — acceptable if I poll before every queue pick, otherwise pipe_other can jump ahead by more than one.
Plan: per-client bounded queue of 4 full requests; parse everything received before picking next request; reserved units 0x0A immediately; queue full 0x06 immediately; proto!=0 skip; bad length closes that client; broadcast unit 0 sends once, no reply, 100 ms bus rest; flush rx before every send (R15). Round robin between clients.
Next: edit gateway.c.
Done: rewrote gateway.c with per-client queue (depth 4), round-robin q_next, immediate 0x0A for reserved units, immediate 0x06 when full, proto!=0 skip, bad length drop, broadcast path with 100 ms rest, timeout 300 ms, poll timeout 0 whenever a queue is non-empty so new client data is read before picking the next request. 137 typed lines this block (34.2 min cost).
Expect: build clean; starter checks plus queue/broadcast/bad-requests should turn green.
Run 1: running run-twin.
Result: 40/40, 18/18 checks passed, task 3/3, first run. All level 1 and level 2 checks green.
Feeling: confidence 5/5, frustration 1/5. Clean problem, the single-threaded poll loop with per-client queues mapped directly once the poll-before-pick rule was respected.
Mentor notes for realism: starter comment says 200 ms timeout while problem reference says 300 ms; the 100 ms broadcast rest blocks the poll loop for that time, which is acceptable here but a real gateway would probably use a deadline and keep polling the sockets. Also the given rs485_send busy-waits on TX complete; on real nRF9161 that would waste CPU and likely want an interrupt/DMA-driven path. Students will struggle most with round-robin fairness while a transaction blocks the loop (poll timeout 0 before each pick) and with not sending a response to broadcast while still keeping the client's connection and following requests intact.
Next: write feedback.json when the harness gives the schema.
BLOCK DONE

