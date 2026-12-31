# Journal of Cristian Neagu

## Block 1, start (~min 0)
Sat down, skimmed the statement and headers. Four short C files, straightforward bit packing. I know how to do bit shifts and byte orders from Go. Writing all four straight from the layout tables.

## Block 1, run 1 (~min 10)
Doing: filled ccsds.c, telecommand.c, modes.c, housekeeping.c from the spec.
Expect: build and maybe most checks green, maybe telecommand order or mode debounce off by one.
Result: build failed on a stray parenthesis in telecommand.c. Also hit the typing limit and reverted modes.c to the starter to fit; kept ccsds, telecommand, housekeeping.
Feeling: confidence 3/5, frustration 3/5. Annoying typing budget, lost modes.

## Block 1, run 2 (~min 25)
Doing: fixed the parenthesis.
Expect: build green, host suite fails only on modes/switches since modes.c is still starter.
Result: build green; 49/66 host cases right; modes 11/19 and switches 6/7 fail as expected. ccsds, telecommand and housekeeping host cases look fine.
Feeling: confidence 4/5. Easy fix next block.

BLOCK DONE

## Block 2, start (~min 34)
Doing: retyped modes.c with the SAFE trip, leave_safe, calm/fast debounce and switch table.
Expect: host suite all green, bench checks run; maybe switch/rate nuances.
Result: everything passed 24/24 on the first full bench run. Nice.
Feeling: confidence 5/5, happy. The typing budget caught me off guard in block 1, but otherwise quick.

BLOCK DONE