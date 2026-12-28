# Journal of Ana Georgescu

## Block 1, start (~min 2)
Read problem.md and renode/README.md once. Starter is level 1: single-threaded zsock_poll
loop, blocking transact() up to 300 ms, direct serve() of one whole ADU.
Plan:
- per-client bounded queue (size 4, so pipe8 overflow gets 0x06 at once, 4 still served)
- drain socket buffer, parse all complete ADUs: proto!=0 skip, bad length -> drop only that
  client, reserved 248..255 -> exception 0x0A at once, queue full -> 0x06 at once
- scheduler round robin between the two clients, one transaction in flight
- unit 0 broadcast: send once, no reply, sleep 100 ms bus rest
- drop() clears socket, buffer and queue
- transact already flushes before send (R15)
Realism note for mentors: starter's transact blocks the poll loop for 300 ms, so a dead unit
stalls the other client's socket reads unless queue/round-robin is done carefully. In real
Zephyr I'd use a bus worker thread + k_msgq, but the single-thread poll/queue is acceptable
for this twin. Also rs485_send busy-waits on uart_irq_tx_complete, fine at 19200.

## Block 1, run 1 (~min 26, block cost 26.5)
Doing: implemented per-client queue QLEN=4, parse_client (proto!=0 skip, bad length drop,
reserved 0x0A, full 0x06), round-robin scheduler, unit 0 broadcast with 100 ms rest,
drop clears buffer+queue. 106 typed lines.
Expect: level 1 checks stay green; queue, broadcast, bad-requests should pass.
Result: 40/40, 18/18 checks pass on the first twin run (seed 2110512789), 3/3 task checks.
Every level 1 check stayed green; late-reply, stalled-client, reconnect, queue, broadcast
and bad-requests all pass. 0 hints used.
Feeling: confidence 5/5, satisfied. Straightforward once the poll loop was split into a
non-blocking parse/queue stage and a one-transaction execute stage.
Mentor notes:
- Students will struggle most with the interaction between queue-full 0x06, per-client
  ordering and round robin; also with skipping proto!=0 without consuming the next ADU in
  the same TCP segment, and with clearing the queue on close.
- Realism: twin behaviour matches a simple single-threaded gateway. On real Zephyr I would
  isolate the RS-485 transaction in its own thread with a k_msgq, so the 300 ms timeout and
  the 100 ms broadcast rest do not block Ethernet socket reads; here poll timeout 0 and
  the bounded queues make the single thread acceptable. rs485_send busy-waiting on UART TX
  complete is plausible at 19200 baud. The 100 ms k_usleep during broadcast does delay the
  other client's poll by 100 ms, but the 250 ms stalled-client limit still has margin.
Next: none, solved.

BLOCK DONE