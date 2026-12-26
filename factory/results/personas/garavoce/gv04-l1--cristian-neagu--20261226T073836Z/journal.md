# Journal of Cristian Neagu

## Block 1, run 1 (~min 8)
Doing: filled in all the TODOs in one go — sat, FIR with 62-sample history (int64 sum), notch with Q30 coefficients and Q12 feedback/output, engine with semaphore + pending bits (source: problem.md sections 3-5, starter comments).
Expect: build and native tests pass, maybe some check red on first try.
Feeling: confidence 3/5, tired but just want green checks. 2 a.m.
Result: build and FIR fine; notch output was ~3 orders of magnitude off (mixed Q scales: x Q30 vs y Q42 in the same acc).
Doing: put x in Q12 as well, divide the whole sum by 2^30.
Next: run 2.
Feeling: annoyance 3/5, shouldn't have mixed the scales. At least the message pointed at notch.

## Block 1, run 2 (~min 38)
Doing: put x in Q12 too, divide whole notch sum by 2^30 (source: my own scale mixup).
Expect: host tests all green, cabinet checks mostly green.
Result: 21/21, all green. Slowest half final 3.37 ms. Done in two runs.
Feeling: relieved 5/5, happy with the fast loop. The scale hint in the first report was a bit cryptic but one line pointed right at notch.
Next: collect points, pizza.
BLOCK DONE