# Journal of Darius Stan

## Block 1 (~min 0-20)
Skimmed problem.md for the examples at the bottom. It's a meter logger; I need two files, `src/meter_pure.c` and `src/app.c`. The examples are literally the test cases, so I'll do the CRC-8 and request parser first. I haven't written C since summer camp, pointers look weird (`const uint8_t *p`), but I'll copy the style of the function signatures and let the compiler tell me.

Wrote `meter_crc8` with the polynomial loop from the table, and `meter_parse_request` checking `0x7E`, cmd 1/2, CRC, and little-endian reading of arg and nonce.

Running `check` to see if it compiles and passes the host tests.

Result: first check gave a linker error saying `meter_grid_next` and `meter_build_answer` were undefined. Kind of obvious — I hadn't written them yet. Added the answer builder (little-endian bytes, like the examples), grid_next, and a guess for grid_change. Second check: 20 of 20 pass. Nice.

Feeling: confidence 4/5, the pure part was easy. Next block: `app.c` with the interrupts and sleeping. I still need to figure out what wakes the firmware; the problem says list that before coding.

## Block 2, before run 1 (~min 28)
What can wake me: (1) pulse interrupt -> take pulses with `meter_pulses_take()` and add to a counter; (2) received byte interrupt -> collect 7 bytes and on the last one parse, build and send the answer right there; (3) timer sleep until the next grid instant -> read temperature once. Between them sleep with `k_sleep`. I put the answer send directly in the byte interrupt so the deadline can't be missed. Wrote that in app.c.

Expect: compiles, maybe some check fails and I'll read the report. Nervous about C syntax with volatile and pointers.

## Block 2, after run 1 (~min 34)
Result: build/pure/grid/idle pass, but request 0 got no answer. Read peer.log: the request's nonce has byte `7e` in the middle (k=5), and my byte handler reset `req_pos = 0` every time it saw `0x7E`. So it cut the frame in half and never parsed it. Dumb bug. Changed it to only look for the start byte when `req_pos` is 0.

Expect: now the request parses and gets an answer. Feeling: confidence 3/5, frustration 2/5 — wasted a run on a silly framing bug, but at least the pulses and temperature grid already look fine in the log.

## Block 2, after run 2 (~min 34)
Result: all checks green, 21/21, verdict pass. The framing fix was all it needed. Feeling: confidence 5/5, happy it's done quickly. Cool sim tho.