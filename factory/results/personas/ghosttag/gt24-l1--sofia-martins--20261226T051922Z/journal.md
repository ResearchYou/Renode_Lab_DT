# Journal of Sofia Martins

## Block 1, start (min 0)
Read problem.md and the starter `firmware/ghost_protocol.c`. I wrote the TODOs on paper:
1 SipHash, 2 ratchet, 3 packet/EID/MAC, 4 verify. The starter state functions are the
"level 1" RAM-only ones, so I think this image is level 1 (no journal yet). Words I had to
check in the table: epoch, RAM epoch, lease, lease_end. Abbreviations the text uses without
saying what they mean: EID (I guess "ephemeral ID" from the wire table "keyed ephemeral ID"),
MAC ("keyed MAC over bytes 0..19" — not expanded), CRC (appears as CRC32, not expanded),
BLE, nRF52840. I do not know SipHash-2-4 by heart, so I will look at the hint ladder / the
checkpoints. First I run `check` to see what the sample suite says.

Update: `check` is not available in this lab ("This lab has no quick check; use run-twin"),
although problem.md says to use it. So I used run-twin.

## Block 1, run 1 (~min 31, 47 typed lines)
Doing: implemented SipHash-2-4 (TODO 1) from the canonical 2-4 rounds I remembered, and
wrote the two lanes of ratchet_step (TODO 2) using input 0x52 || next_epoch_le32 || lane
(source: problem.md "Cryptographic contract"). Checked my formula against the problem's
SipHash checkpoints on paper before typing.
Expect: all 64 SipHash vectors and the epoch-16 known answer pass; wire packet tests fail
because TODO 3/4 are still empty.
Result: SipHash 64/64 PASS, ratchet epoch-16 PASS. 5 failures left: worked 28-byte packet,
verify acceptance, EID rotation/binding to sector/seed. The suite also has a 108/113
score for the wire area. Interestingly "tamper at byte X is rejected" all pass just
because my verify always returns false for now.
Feeling: confidence 4/5, frustration 2/5. SipHash worked first time, good. But the text says
"run check" and there is no check command; that wasted a bit of time.
Next: implement TODO 3 (EID with domain 0x45, MAC key XOR schedule) and TODO 4 (verify
header, epoch <= 1000000, constant-time compare).

BLOCK DONE

## Block 2, run 2 (~min 24, 36 typed lines)
Doing: implemented TODO 3 (v3 header, EID = SipHash with 0x45||epoch||sector, MAC key by XORing
epoch-key bytes 0, 7, 8, 15 with 0x4d, 0x41, 0x43, 0xa7, then MAC over bytes 0..19) and
TODO 4 (reject wrong company/version/flags, reject epoch > 1,000,000 before ratcheting,
compare EID and MAC bytes with an accumulated XOR diff, no early exit). Sources: problem.md
"Cryptographic contract", "Fixed 28-byte packet", and the TODO 4 comment in the starter.
Expect: the 5 wire failures go green, and if the simulation runs, the fleet survives.
Result: host suite 113/113 PASS. Renode level 1, sector 0: all 6 tags heard and rotated,
clone rejected (rogues=57), replay rejected (replays=27), energy=4/80,
GHOST_VALIDATION passed=1, `>>> GHOSTTAG FLEET SURVIVED THE APOCALYPSE <<<`.
Feeling: confidence 5/5, frustration 1/5. Very relieved; it worked on the first try.
Notes on wording for the organizers: `check` was mentioned in problem.md but not available;
MAC, CRC, EID, BLE were never expanded; the levels section says the text describes level 3
but the image is level 1, which confused me until run-twin printed `level=1`.

BLOCK DONE

