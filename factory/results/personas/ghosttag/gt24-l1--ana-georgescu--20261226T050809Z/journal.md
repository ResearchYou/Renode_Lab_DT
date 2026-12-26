# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once. Level 1: TODOs 1-4 (SipHash, ratchet, packet, verify); state is RAM-only and given. This is straightforward from the contract.
Noted for mentors: level 1 says "no power cut" and no journal, but the simulation section describes power cuts and flash dumps — students on level 1 may be confused how much of that applies to them; the harness says an image is built for one level. Will check what the twin actually runs.
Implemented SipHash-2-4, two-lane ratchet, v3 packet with EID domain 0x45 and MAC key XOR, and constant-time verify (header, flags 0/1, epoch <= 1,000,000).
`check` is not available in this lab (it said "no quick check; use run-twin"), so straight to run-twin.
Result: 113/113 wire tests pass, Renode 8/8 checks, energy 4/80, verdict pass on the first run. Level 1 has no flash journal, hence the tiny energy figure.
Mentor notes: the level-1 run is very easy for anyone who knows SipHash; the spec is precise and the worked packet vector lets you self-check. The confusing part is that problem.md describes the full journal/power-cut scenario even at level 1, where the twin reports power_cuts=0 and field_history=0 — students will wonder if they missed TODOs 5-6. Also `check` is advertised in the "Test locally" section but absent in this build; a small note in the brief would help. Realism: nRF52840 BLE packet format is simplified (28-byte manufacturer-specific payload without advertising headers), fine for a lab; the SipHash/ratchet design is sound. Time taken: ~1 block including the 2.5-minute Renode run.
BLOCK DONE

