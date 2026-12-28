# Journal of Ana Georgescu

## Block 1 (~min 10)
Doing: read problem.md completely and the starter header/source/tests once. Implemented TODO 3 (`build_with_epoch_key`) and TODO 4 (`ghost_verify_payload`) using the wire layout and cryptographic contract (source: problem.md "Fixed 28-byte packet" and "Cryptographic contract"): EID domain 0x45 over epoch_le32||sector_le32, MAC over bytes 0..19 with the masked MAC key, and constant-time (accumulated XOR) comparison of all EID+MAC bytes. Header checks compare the 16-bit company ID bytewise and reject flags other than 0 or GHOST_FLAG_DISTRESS.
Expect: crypto/wire area green; journal areas red because TODOs 5/6 are still stubs.
Result: `check` compiles clean with -Wall -Wextra -Werror; SipHash and wire contract 70/70 pass including the exact epoch-41 packet; all journal areas fail as expected.
Feeling: confidence 4/5, friction 2/5. The spec is unusually detailed, but the harness typed-line counter caught me: my first edit including the whole journal was 207 typed lines, over the 160 hard allowance, so I reverted the journal part to the stub to keep this block legal. Note to self: implement the journal in smaller pieces.
Next block: read the journal pseudocode carefully and implement TODO 5 (scan, uncertain-slot skip, reserve lease) plus TODO 6, then run `check`.
Realism notes so far: the "flash" callback in the tests correctly enforces 1-to-0 bit writes, which is realistic for NOR flash; however the starter comments say `check` compiles with gcc -Werror and zero `printk`, which is a simplified native harness rather than Zephyr. Also the header says "No stable tag ID may appear in the packet" — fine. I have not seen Renode yet beyond the README.

BLOCK DONE

## Block 2, check (~min 30)
Doing: implemented TODO 5/6 per the pseudocode in problem.md "Persistent journal contract": scan both pages stopping at the first erased slot, keep highest-generation valid record, detect uncertain non-erased invalid slots (after newest on its page, or slot 0 of the other page when newest is slot 101; if no valid record, any non-erased slot is uncertain), advance 32 ratchet steps if uncertain, reserve the next lease before returning. Records are encoded with bytes 0..35 then a separate 4-byte commit write; next erased slot after newest, or erase the other page and bump erase_count.
Expect: all sample areas green, including torn body, corrupted record, rollover and 2000-epoch endurance.
Result: first `check` failed endurance at call #1649 because I validated `offset % 40 == 0` globally, but page 1 starts at 4096 (not a multiple of 40). Fixed the check to apply modulo within the page; all sample areas now pass, failures=0, object inspection accepted.
Feeling: confidence 5/5, friction 2/5. That page-base alignment slip was a classic off-by-architecture bug; the journal dump made it obvious. Also note: the harness counted 151 typed lines this block (limit 160), so this block costs 37.8 minutes — I need to type more compactly.
Next: run the twin and inspect tag-sample.log / report.html, especially tag 1's power-cut journal and the energy budget.
Realism note: flash writes append 40-byte slots inside 4096-byte pages with no wear-levelling beyond ping-pong pages; plausible for a toy journal, and the two-write commit protocol (body then 4-byte commit word) matches real NOR "write data then commit flag" patterns. Not realistic: calling a 4-byte write a separate atomic commit on the same flash page is fine for the model, but real flash could tear anywhere within that 4-byte word too — the model only cuts whole writes at half length.

## Block 2, run 1 (~min 68)
Doing: ran the twin after all sample checks passed.
Expect: all 11 checks pass; tag 1 energy around 75/80.
Result: 11/11 pass, valid=525 rogues=57 replays=28 recovered=1 energy=75/80, journal cuts at bytes=40 and end bytes=4176; tag 1 boot 1 epoch 1680, boot 2 epoch 1728; tag 2 resumed 3504; clone epoch 0. Fleet survived.
Feeling: confidence 5/5, satisfaction 5/5. The scenario is coherent and the journal dump is informative.
Mentor notes (what students will struggle with):
- Understanding the uncertain-slot skip (two leases, 32 epochs) and exactly which slots count (after newest on its page; slot 0 of the other page when newest is slot 101). This is where I expect most bugs.
- Page base 4096 is not a multiple of 40, so mixing byte offset and slot arithmetic bit me once.
- Distinguishing "recovered" true for clean reboot vs blank fresh journal; easy to get wrong.
- The two-write body-then-commit sequence and skipping torn slots instead of rewriting them.
- Typed-line budget in the harness is easy to blow past on the first big edit; real students in an IDE don't have that, but it forced me to split work.
Realism issues:
- The power cut in the validator says "newest committed record page 0 slot 101 ... followed by invalid slot page 1 slot 0"; the flash callback enforces 1-to-0 bits, fine. But cutting a body write at exactly length/2 is deterministic; real hardware cutoff can be a partial byte or word and the CRC/commit logic still handles it.
- The simulator treats a 4-byte commit word as a separate write; real NOR flash writes usually happen per word/line, so a 4-byte commit is plausible, but the model allows the cut only at half the 36-byte body write, not mid-commit.
- Using sys_write8 loops instead of a real flash driver/NVMC API in main.c is a simplification; students won't see sectors/erase timing or write endurance errors.
- The problem statement is extremely explicit (pseudocode and worked examples); realistic for a guided hackathon but reduces the design challenge.

BLOCK DONE