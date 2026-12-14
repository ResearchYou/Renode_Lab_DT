# Journal of Mihai Dumitrescu

## Blocks 1-8
All six TODOs written and re-written. Terminal dead since minute 0, so every block
opened with a repair of whatever the clock had clipped out of the previous one.

## Block 9, min 160-170
No loss reported this time. Read the file end to end for compile blockers:
- declaration order: `sip_round`/`sip_rounds`, `derive_eid`/`derive_mac_key` all
  precede their callers; types all come from the header; no missing includes.
- ratchet input checked against the spec: `0x52` at 0, epoch_le at 1..4, lane at
  5, lanes going to bytes 0..7 and 8..15, `ghost_ratchet_key` stepping 1..epoch.
  Matches the epoch-16 known answer shape.
No compiler, so "no blockers found" is a claim, not a fact.

## Block 9, end
Outcome: **not verified.** Six TODOs complete, two genuine bugs found by hand
(write-over-invalid-record on flash that only goes 1->0, and the trailing-invalid
flag being wiped so epochs could be reused), plus an energy-budget overrun (34
writes where the test allows 32). All three fixed. But nothing has been compiled or
executed — 180 minutes, 20 runs available, 0 used, 0 hints taken, and no report.

What the lab cost me vs. what it gave me: the contract itself is excellent, far
clearer than most tickets I get at work. What killed the session was purely the
feedback loop. A developer is worth nothing without a red/green bar, and for three
hours I had neither. My hand-written code is probably close, but "probably" is the
weakest thing I have ever handed in.

Biggest lesson: write in ascending order and save constantly, because a clipped
tail is recoverable but a splice that glues an old stub into the middle of a
function is not.
BLOCK DONE