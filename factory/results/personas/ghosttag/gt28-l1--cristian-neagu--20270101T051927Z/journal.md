# Journal of Cristian Neagu

## Block 1, start (~min 0)
Doing: skimmed problem.md and ghost_protocol.c. Four TODOs: SipHash, ratchet, build payload, verify. SipHash-2-4 I can write from the usual algorithm (source: problem.md "Cryptographic contract"/checkpoints). Ratchet input 0x52 || next_epoch_le32 || lane (source: problem.md). EID domain 0x45, MAC key masks given (source: problem.md). Going to write all four now and run check.
Feeling: confident 4/5, tired 2/5, just want green checks.
Next: edit ghost_protocol.c.

## Block 1, check (~min 31)
Doing: wrote SipHash-2-4, ratchet_step, build_with_epoch_key (0x45 EID, MAC key masks), and ghost_verify_payload (header/flags/epoch checks + constant-time compare bytes 12..27).
Expect: SipHash vectors green, maybe wire vector off somewhere.
Result: check passed 70/70 on first try, object inspection OK. Typing 77 lines, block cost 30.8 min.
Feeling: happy 5/5, slightly surprised, tired but awake. Sample suite is only the sample; twin still unrun.
Next: run-twin on the full swarm next block.

## Block 2, run 1 (~min 33)
Doing: ran run-twin on the full Renode swarm with the first implementation.
Expect: maybe some swarm check fails; wire suite already green.
Result: 113/113 host suite, 8/8 twin checks, GHOSTTAG FLEET SURVIVED THE APOCALYPSE, energy=4/80, valid=523 rogues=57 replays=27. Passed on first run.
Feeling: great 5/5. The loop was fast enough; waiting ~4 min for Renode is boring but fine. Done.

BLOCK DONE