# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, header, starter ghost_protocol.c, main.c and renode README.
Level 1, TODOs 1-4: SipHash-2-4, two-lane ratchet, packet with EID/MAC using
mac_key domain masks, constant-time verify. The starter's RAM-only state is
remarkably simple for what the text calls a hackathon; fine, this is level 1.
Noticed the verify contract mentions rejecting flags other than 0/1 and epochs
above 1,000,000. Implementing all four TODOs now, then `check`.

## Block 1, check (~min 8)
Implemented SipHash-2-4 with SIPROUND macro, two-lane ratchet, EID with domain
0x45 and MAC with mac_key XOR masks, constant-time compare of bytes 12..27 in
verify. First `check` passed 70/70, object inspection accepted. Very fast for
"1:00-7:00" of expected schedule; either I know this problem class or the
warm-up is generous. Now one twin run to see the swarm and logs, expecting
PASS with no flash writes (level 1 is RAM only, so tag 1's power cut at sec 3
shouldn't matter for the level-1 checks).

## Block 1, after twin run (~min 12)
Result: 8/8, 113/113 host contract checks in run-01 (and 70/70 in `check`),
GHOST_VALIDATION passed=1 ... recovered=0 energy=4/80. Tag log shows epochs 0-3
rotating, zero flash writes. PASS on first twin run, no hints used.

Mentor notes / realism observations:
- Level 1 is a clean crypto warm-up (SipHash-2-4, ratchet, EID/MAC, constant-time
  verify). Expected 1:00-7:00 is generous for anyone who has implemented SipHash.
- Problem text says "tag 1 loses power at second 3" and mentions power cuts, but
  the level-1 scenario reports power_cuts=0 and tag 1 rotates through epoch 3:
  students reading carefully will expect a reset/recovery that does not happen at
  level 1. `recovered=0` in validation confirms it.
- Flash/journal/lease machinery in the header and RAM-only given state are
  unused at level 1; energy budget 80 vs actual 4 is trivial here.
- Replay rejection is done by gateway address/history tracking, not by our
  verify code; nothing in ghost_protocol.c can distinguish the replay-0 attack
  from a genuine epoch-0 packet. The problem wording ("the gateways refuse the
  replay") is consistent with that, but students might waste time trying to
  prevent it in firmware.
- Renode warnings about unhandled radio registers flood the log; harmless but
  noisy for novices reading logs.
- One tb detail: `check` with 70 checks vs run's 113 checks adds re-signed
  header/EID tamper checks and the epoch>1,000,000 check; my early header/epoch
  rejection order matched the "unreasonable ratchet epoch is rejected before
  derivation" test.

Session complete, passed first try, ~12 minutes of 300.
BLOCK DONE