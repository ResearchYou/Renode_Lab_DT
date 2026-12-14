# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md from top to bottom, then the header, main.c and the samples in tests/.
OK so this is much bigger than a normal lab. For once the contract is written out almost like
pseudocode, which is good for someone like me, but SipHash I have never seen. The tests have 8
known vectors for lengths 0..7, that is only the first 8 of the 64, so I have to get the
algorithm exactly right, not just these.
Feeling: confidence 2/5, anxiety 4/5. My partner is not here and the TA's hint says start
from TODO 1 only. Let me at least get SipHash in and see the vectors pass before touching
the journal.
From what I know of hashing examples, SipHash keeps v0..v3 = 64-bit constants XORed with the
key words, mixes per 8-byte word (2 rounds), then does a final mix with the length (that is
where the last byte goes). The little-endian head is:
## Block 1, run 1 (~min 38)
Doing: wrote TODO 1-6 after the SipHash vectors passed (source: the referinte pseudocode).
Changed the rollover: a torn body is now retried once (first 36 bytes, then commit anyway) and
the append slot skips garbage instead of writing over it.
Expect: rollover area green, fleet still rejects clone/replay.
Result: twin already good on rotation/replay/recovery; only page rollover fails 4/5.
Feeling: confidence 3/5, surprise. The dump shows page 1 slot 0 as torn garbage that the
next boot reads as magic=bad, commit=missing — so a later boot sees uncertainty there.
## Block 1, run 2-3 (~min 40)
Doing: compile fix (`slot_erased` used before declared, moved it up), then tried right after
a torn write again (source: hint 6 says body + CRC in ONE write, commit in a second FINAL
write).
Result: run 2 did not compile at all (my ordering bug). Run 3 compiled but torn writes dropped
to 4/6 — the retry made the fixture see record 2 as committed.
Feeling: frustration 3/5, dar acum inteleg: "final" inseamna ca dupa un corp rupt nu mai vine
niciun commit. Scos retry, pastrat doar cautarea de slot liber.

## Block 1, run 4 (~min 50)
Doing: single body write, commit only on success; append after the newest record but skip torn
garbage to the first erased slot.
Result: ALL green. 139/139 contract checks, page rollover 5/5, torn writes 6/6, fleet validation
passed=1, replay rejected, tag 1 recovered at epoch 16, energy 35/80, "FLEET SURVIVED".
Feeling: confidence 5/5, relief. I was scared the rollover fix broke the torn tests; it was
only my retry.
Next: nothing to fix. I go back over the contract table to make sure the lease rules match
before I trust it.
BLOCK DONE