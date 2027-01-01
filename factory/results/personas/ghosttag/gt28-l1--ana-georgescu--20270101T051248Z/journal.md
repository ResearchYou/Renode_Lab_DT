# Journal of Ana Georgescu

## Block 1, start (min 0)
Read problem.md and header quickly. Level 1: TODO 1-4 in ghost_protocol.c only.
Renode notes are thin; nothing about peripheral quirks in the repl README yet.

Implemented SipHash-2-4, two-lane ratchet (0x52||epoch||lane), EID/MAC with mac_key mask and 0x45 EID domain, constant-time verify that rebuilds the expected packet and rejects bad company/version/flags/epoch>1,000,000.

## Block 1, check 1 and 2 (~min 8)
First check: values matching for lengths 0, 8, 16... but not 8? Actually lengths multiples of 8 failed and non-multiples passed. Cause: my block loop used `remaining > 8` instead of `remaining >= 8`, leaving 8 bytes in the final word where canonical SipHash requires a separate final word b = len<<56. Fixed to `>= 8`.
Second check: all 70 checks pass, object inspection accepted. (Typed 105 lines, block cost 26 min.)

Feeling: straightforward, spec is precise. Realism: SipHash-2-4 and the packet layout are fine, but the "key ratchet" is essentially a custom PRF chain — on real hardware I would expect something like X25519/AES or at least HKDF, and syncing epoch across 6 tags in an 8 s BLE scenario with 2 s epochs is a stretch for a 1% duty-cycle advertisement. Also a critical security note: verify rebuilds from device_seed, so gateways must know every seed; okay for the scenario.

Next: run the twin to see the Zephyr/Renode side.

## Block 1, run 1 (~min 26)
Running `run-twin` on the starter main.c with my TODO 1-4 implementation.
Expect: protocol checks green; swarm maybe green since level 1 is RAM-only.
Result: all 113 host checks pass (including all 28 single-byte tampers and re-signed header/epoch tamper checks), tag firmware builds cleanly, Renode reaches 8.0 s virtual, GHOST_VALIDATION passed=1 6/6 tags, 57 rogue packets rejected, 27 replays rejected, energy=4/80. 8/8 checks. Done in first block, ~26 min.

Mentor notes / realism discrepancies:
- `ghost_verify_payload` derives the expected key by ratcheting from epoch 0 for every epoch. The graded test rejects epoch > 1,000,000 "before derivation" — with SipHash ratcheting that is up to a million SipHash pairs per verification on an nRF52840, far too slow for a gateway hearing tags every 2 s in real life. A real design would cache the epoch key per tag/epoch or store the key in the packet epoch chain. Twin passed because level 1 emits epochs 0..3 only.
- The swarm gateway sees only 3 of 6 tags per gateway (sparse placement) and validates each tag heard by at least one? The summary "entire authorized fleet is discoverable: all tags seen" passes on the union across gateways; realistic enough for sparse rescue gateways, though in practice a tag must be heard by a gateway to be found — only the union matters here.
- Renode time: 227 s wall for 8 virtual seconds, ~28x slowdown, mostly BLE radio modelling. Worth telling students not to be alarmed by the wait.
- No power cut, no flash, no replay of non-zero epoch at level 1; the "apocalypse" story is mostly carried by the protocol checks at this level. Students will hit the SipHash length%8==0 final-block rule (I did) and the domain separation details; the checkpoints in problem.md are enough to debug SipHash in one pass.
- Contract is very explicit; TODOs 1-4 took ~35 min including reading and two checks — the stated 7-hour schedule is generous for level 1.

BLOCK DONE