# Journal of Cristian Neagu

## Block 1, run 1 (~min 0)
Doing: copied the starter's transact/send loop and added a 4-slot queue per client, round-robin pick, immediate 0x06/0x0A answers, broadcast sleep 102 ms, skip non-zero proto, close on bad length. Left timeout at 200 ms (source: gateway.c starter).
Expect: queue, broadcast and bad-requests hopefully go green; watch compile first.
Result: built and passed all 18/18, 40/40 points on the first run. Queue size 4, round robin, 102 ms broadcast rest all worked.
Feeling: confidence 5/5, happiness 5/5. Got the points in one run, back to the pizza.
Next: done.

BLOCK DONE

