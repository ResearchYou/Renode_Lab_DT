# Journal of Ioana Popescu

## Block 1, run 1 (~min 0)
Doing: read problem.md top to bottom, the header, the starter and the test file. Plan is
TODOs 1-3 first because the schedule says SipHash, ratchet, packet in the first two and a
half hours. For now I want one baseline run to see the report format.
Expect: everything red, maybe it doesn't even build.
Feeling: anxious 3/5, confidence 2/5. Eight hours of work squeezed into two hours, and my
partner is sick, so alone.
Result (run 1, ~min 4): of, 94 failures. The runner has way more tests than the copy in
firmware/tests (ratchet "changes the complete key schedule", "re-signed" packets, torn
commits, 2000 epochs). Most of the PASS lines are header bytes that the starter already
fills. Firmware build is skipped while the native suite fails.
Feeling: confidence 2/5, frustration 3/5. The starter TODO comments are my only spec for
the algorithms, and I have never implemented SipHash.
Next: SipHash from the canonical algorithm, using the rotate_left helper that is already
here.

## Block 1, run 2 (~min 12)
Doing: wrote ghost_siphash24: v0..v3 from the four constants XORed with k0/k1 (source:
algorithm, I did not write the constants anywhere else), 8-byte loop in little-endian,
the length<<56 partial block, then the 4 final rounds returning v0^v1^v2^v3. The two s
rounds are typed out twice because I did not want to write the macro yet, 94 lines changed
in total.
Expect: the 64 vector tests pass; ratchet and payload still fail.
Feeling: uneasy 4/5, it is the first time I write a hash.
Next: run, then look at the vectors.

## Block 1, run 3 (~min 18)
Result of run 2: identical, still vectors 5..63 failing. Same failures as before, so it
looks like the build did not pick up my change at all. My worry: if the test binary were
built from another copy, my edits would never matter. But the failures are byte-for-byte
the same list and the starter returned 0 for every length, so a stale build is the most
likely explanation, not a different file. I also cannot rule out that all 64 vectors are
just a style thing since the first plain "SipHash-2-4 vector length=0..4" lines never show
as a separate FAIL/PASS here.
Feeling: frustration 4/5, confidence 1/5. 15 minutes in and nothing moved.
Next: one more run to check whether this is flaky, maybe it compiles stale the first time.

## Block 1, run 4 (~min 24)
Result of run 3: exact same 94 failures. Third identical report, so it is not flaky and it is
not the vectors line count. Since my SipHash was written and the status is frozen, either
my file is not what gets compiled, or something else. I cannot cat anything from the
terminal, but I can see the test list is much bigger than tests/test_protocol.c, so the
graded suite is not this file at all.
Feeling: frustration 5/5, confidence 1/5. Almost 25 minutes and there is nothing that moved.
Next: finish this block's journal, look at output/report.html for hints about which file the
runner compiles.
BLOCK DONE

## Block 2, run 5 (~min 57)
Doing: opened output/report.html. It only shows the check list and the failed first line
"protocol, persistence, and endurance suite exit=1", no compiler output, no file names.
So no evidence that the graded suite is a different file; it is just a bigger suite than the
copy in firmware/tests.
Feeling: still uneasy 4/5. Three unchanged reports in a row is the worrying part.
Next: first real debugging move, run a hint before burning more runs. If the hint does not
mention the vectors, the build is probably stale.

## Block 2, run 5b (~min 60)
Result of hint 1: the gates run in a fixed order and only firmware/ghost_protocol.c is mine.
The hint says gates run in order, first gate is the native suite, so a stale build still
fits. It does not tell me why my file's change has no effect.
Feeling: a bit better just because the hint confirms I edit the right file.
Next: my file is the right one, so the problem is in my SipHash itself, not a stale build.
Re-read my function and find what is wrong.

## Block 2, run 6 (~min 72)
Doing: re-read my function and left a temporary printk("DEBUG siphash entered len=..") at the
top plus an include of zephyr/kernel.h (3 lines).
Expect: the console shows how many times SipHash is really called. If it says nothing, the
suite is not running my function at all.
Feeling: confidence 2/5, frustration 3/5. It is a diagnostic run, not a fix.
Next: run and look for the DEBUG line.

## Block 2, run 6 result (~min 76)
Result: Zephyr headers are not available in the native suite, so zephyr/kernel.h breaks the
build. That at least proves the runner compiles /workspace/build/participant-source/
ghost_protocol.c from my file, so nothing is stale.
Feeling: relieved 2/5 but stupid, one include cost a whole run last block plus this one.
## Block 2, run 7 (~min 80)
Doing: removed the zephyr include, added <stdio.h> and the printk is still in.
Expect: with a working build the vectors finally show whether my function runs or is wrong.
Feeling: confidence 2/5, still holding my breath.
Next: run and count the DEBUG lines.

## Block 2, run 7 result (~min 84)
Result: -Werror=implicit-function-declaration, printk is a Zephyr thing; in the host suite I
have to use printf. The compiler tells me exactly that.
Feeling: tired 3/5, two dead runs from one debug line.
Next: replace printk with printf.

## Block 2, run 8 (~min 88)
Doing: printk -> printf (1 line).
Expect: build goes through and I finally see whether the function is entered per test.
Feeling: confidence 3/5 that it builds, 2/5 that my algorithm is fine.
Next: run, count DEBUG lines.

## Block 2, run 8 result (~min 92)
Result: the function runs for every length, so the build is fine and my SipHash itself is
wrong. The output also scrolls away from the start (buffer cut), so I see only lengths 36..63,
and only "FAIL", the report has no expected values either, so I have nothing to compare with.
Feeling: frustration 5/5, confidence 1/5. It builds, yes, but I am debugging a hash blindly.
Next: stop guessing, take a hint about SipHash.
BLOCK DONE

## Block 3, run 9 (~min 79)
Doing: hint 2 said the last block holds the 0-7 leftover bytes with the length mod 256 in
the top byte (source: hint 2). Mine shifts the whole 64-bit length, so any length above 255
spills into the byte fields. Masked with 0xffu, renamed last to b like the reference style.
The state init, the 8-byte loop and the 4 final rounds stay as they are, the debug line too.
Expect: the vector tests turn green from length 0 up to 63.
Feeling: confidence 4/5 on the vectors, 2/5 that the rest of the contract is done today.
Next: run and count FAILs on the vector lines.

## Block 3, run 9 result (~min 84)
Result: still length=36,37,...=63 listing and still 94 failures. Masking did not fix it. But:
the length=36 is just the first value my debug prints, the buffer scrolls the earlier calls
off the top, so that print is useless.
Feeling: frustration 5/5, confidence 1/5. Hours into SipHash and the vectors stay red.
Next: hint 3, SipHash is a brick wall for me.
BLOCK DONE

## Block 4, run 10 (~min 99)
Doing: hint 3 is about the ratchet, not SipHash, so the whiteboard clearly has other things
planned for me. Fine, done guessing at SipHash, on to TODO 2 while it is in front of me.
Adapting the contract (source: problem.md "Cryptographic contract"): 6-byte input
0x52 || next_epoch little-endian || lane, lane 0 for key bytes 0..7, lane 1 for 8..15, both
outputs computed before the key is replaced, 12 lines.
Expect: the two ratchet checks go green, and if my SipHash is fine after all, also more
payload checks.
Feeling: confidence 2/5, mostly that the ratchet itself is easy and SipHash is the blocker.
Next: write it and run.

## Block 4, run 10 result (~min 103)
Result: failures went from 94 to 93 but the console is full of my own len=6 lines, and most
of the vector lines are scrolled away again, so I cannot see which ratchet check flipped.
One new pass for sure, everything else keeps the old status.
Feeling: confidence 2/5, a little lifted by "93", mostly impatient.
Next: fill in TODO 3 and TODO 4 from the contract myself before the time is over.
BLOCK DONE

## Block 5, run 11 (~min 117)
Doing: TODO 3, build_with_epoch_key (source: problem.md "Cryptographic contract" and the
"Fixed 28-byte packet" table): EID = SipHash over 0x45 || epoch_le32 || sector_le32, MAC key
= epoch key with bytes 0, 7, 8, 15 XORed with 0x4d, 0x41, 0x43, 0xa7, then the tag over bytes
0..19 into 20..27. About 12 lines.
Expect: only the payload vector test can go green, and only if my SipHash is really right.
Feeling: anxious 4/5, the clock is loud now.
Next: write it, then the verifier in TODO 4, then run.

## Block 5, run 11 result (~min 142)
Result: no run any more. The 31 lines of TODO 3 and TODO 4 cost 25 minutes, so my 120
minutes are spent on typing and I end with TODO 5 (journal boot) and TODO 6 (lease and
payload advance) still untouched. The twin refuses the run for lack of time.
Feeling: frustration 5/5, confidence 1/5.
Next: if there were a next block, run once to see whether SipHash and the packet are finally
right, then the journal.
BLOCK DONE

