# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md top to bottom and opened ghost_protocol.c with the header beside it.
The starter only has TODOs 1 to 4 and the state functions are already written (RAM only),
so I think this is level 1 and the journal flash part is not for us. There is no `check`
command here, the message says to use run-twin. I'll start with TODO 1 (SipHash) and TODO 2
(ratchet) since the packet EID/MAC depend on them.
Source for SipHash constants/rotations: problem.md "Cryptographic contract" + my memory of
the SipHash algorithm; I have never implemented SipHash before so I may get it wrong.

## Block 1, run 1 (~min 12)
Doing: wrote SipHash-2-4 (rotate/xor state, block loop, padding with length<<56, 4 final rounds)
and the two-lane ratchet with 0x52 || epoch || lane. Compacted lines to fit the block allowance.
Expect: SipHash 64 vectors and the epoch-16 ratchet known answer pass; wire packet checks still fail
because TODO 3/4 are not done yet.
Result: SipHash all 64 vectors PASS and ratchet known answer PASS! Wire packet vector FAIL, verify
valid payload FAIL, EID rotation/binding FAIL. Expected, because TODO 3 (EID+MAC) and TODO 4
(verify) are still empty. Journal suite was not run at all, so it really is level 1.
Feeling: confidence 4/5, a bit tired because this block cost 40 minutes (I typed 50 lines),
but happy SipHash worked first try. Tab-uri ok.
Next: implement TODO 3 build_with_epoch_key (domain 0x45 EID and MAC key xor bytes 0,7,8,15).
BLOCK DONE

## Block 2, run 1 (~min 50)
Doing: TODO 3 computes EID over 0x45||epoch||sector and MAC over bytes 0..19 with the
xored key (0x4d,0x41,0x43,0xa7). TODO 4 checks company bytes 0x0d 0xf0, version 3,
epoch <= 1000000, then compares 16 EID/MAC bytes accumulating XOR without early exit.
Source: problem.md "Fixed 28-byte packet" and "Cryptographic contract".
Expect: all 113 host checks pass and then the Renode swarm runs.
Result: host suite 113/113 PASS, then Renode ran to 8 s and all 8 checks passed:
all 6 tags seen, identities rotated, clone rejected, replay rejected, no fatal errors,
energy=4/80. GHOSTTAG FLEET SURVIVED THE APOCALYPSE.
Feeling: confidence 5/5, relieved. The journal/flash part in problem.md was scary but at
level 1 the RAM state was already written, so only the crypto packet part was ours.
Next: write feedback.json, lab done.
BLOCK DONE