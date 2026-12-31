# Journal of Darius Stan

## Block 1 (~min 5)
Doing: read problem, skimmed the packet layout, wrote ccsds.c (header bytes + length field = n, 14-bit seq wrap). Started telecommand.c too but hit the 40-line typing limit, so reverted it to the stub for now.
Expect: ccsds host tests green, the other modules fail because they're still empty.
Result: submitting to see the verdict.
Feeling: confidence 2/5, frustration 2/5. C is weird but the comments in the files basically tell me what to do. Too much text in the problem though.
Next: read the host failures and write telecommand.c + modes.c next block.

After run: build is green and ccsds seems fine; tc/modes/switches still stubs, as expected. The host line shows mode 1, soc 78431 etc. Lots of cases. Waiting 5 min for the verdict is annoying.
BLOCK DONE

## Block 2, run 2 (~min 37)
Doing: wrote telecommand.c (length, APID, MAC compare, counter window 1..64, opcode, set-mode state) and hk_fill with the big-endian fields. Squeezed lines to stay under the 40-line limit.
Expect: tc and hk host cases go green; modes/switches still fail because modes.c is empty.
Result: submitting.
Feeling: confidence 3/5, frustration 2/5. Big-endian byte shifts look like the Python bit ops I know.
Next: check verdict, then do modes.c.

After run: tc 24/26 and hk all green. Two tc-bad-opcode cases fail: last accepted counter stayed old, expected the command counter. So code 5 must also update the counter — my return happens before the assignment. modes/switches mostly failing as expected (empty).
Feeling: confidence 3/5, frustration 2/5. Getting closer. Too bad I'm at the 40-line cap already.
Next block: move counter assignment before the opcode check, write modes.c.
BLOCK DONE

## Block 3, run 3 (~min 70)
Doing: moved s->last_counter update before the opcode check (so code 5 spends the counter). Wrote modes_step (SAFE trip at soc<80 on eps report, leave SAFE only on leave_safe, calm count 10 at rate<200 -> NOMINAL, fast count 3 at rate>500 -> DETUMBLE, reset counts on mode entry) and modes_switches table.
Expect: all 66 host cases green and the bench runs now.
Feeling: confidence 4/5, frustration 2/5. The booleans and ifs are like Python, just noisy with semicolons.
Next: read the bench checks.

After run: 66/66 host, 24/24, 11/11 checks pass! Everything green in 3 runs. Seed 380203338.
Feeling: confidence 5/5, frustration 1/5. Honestly the comments in the stub files did 90% of the work. The problem statement is way too long (mostly story and glossary), but the code comments were clear.
BLOCK DONE