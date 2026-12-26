# Hints for CarpatSat level 1

(docs/hints.md of carpatsat/scenario c05c3fd6.)


Read one hint at a time and try again before the next.

Read one hint at a time and try again before the next.

## Hint 1: where to start
Read `firmware/include/obc_modules.h` and the "Packet layouts" section of the statement. Start with `src/ccsds.c`: every telemetry packet (ACK and HK) goes through `ccsds_build`, and the host suite names each failing case with what it expected and what your function returned.

## Hint 2: the primary header
The header is 6 bytes big-endian. Version 0, type 0 for telemetry, APID 0x02A, sequence flags 3. The length field is the number of data field bytes minus one, so it is 5 for an ACK and 10 for HK. `ccsds_parse` accepts only when `length + 7` equals the number of bytes given.

## Hint 3: the sequence count
There is one sequence count for all telemetry packets, ACK and HK together. The first packet after the first boot carries the configured count plus one (`mram_config()->last_seq` is the last count already sent). Advance the count only after packing, modulo 16384, so 16383 goes to 0 and the run sees the wrap.

## Hint 4: length and APID before the MAC
In `tc_check`, check the length first: exactly 20 bytes and the header length field 13; then APID 0x02A. Only after both are right compute HMAC-SHA-256 over bytes 0 to 11 with the 16-byte key and compare all 8 MAC bytes. A bad MAC and a bad counter must answer 3, not 4.

## Hint 5: the counter window
The counter is valid from last accepted + 1 to last accepted + 64, both ends included, in wrapping 32-bit arithmetic. A replay of last or last + 65 answers 4. Before any check returns, when at least 12 bytes arrived, fill `out->counter`, `out->opcode` and `out->arg`, because the ACK carries the counter even for a refused command.

## Hint 6: the counter is spent by 5 and 6
Codes 0, 5 and 6 all use the command's fresh counter: update `s->last_counter` before returning any of them. Codes 1 to 4 leave it alone, so a forged command cannot move the counter. `hk_fill` reports the last accepted counter, and code 6 means an authentic SET_MODE that the current state or reported charge refuses.

## Hint 7: SET_MODE and the opcodes
Opcode 0 and opcode 2 answer 0 (opcode 2 does nothing). Opcode 1 SET_MODE is accepted only with arg 1, in SAFE, at reported state of charge 55.0 % or more (u8 110); every other SET_MODE answers 6. Any opcode above 2 with a good MAC and fresh counter answers 5.

## Hint 8: the mode machine
In `modes_step`, only an EPS report (`in->eps_new`) can trip SAFE, and only when `in->soc` is below 80 (40.0 %): 80 stays, 79 trips. Leave SAFE only when `in->leave_safe` is true. Count rate reports (`in->rate_new`) separately: ten consecutive strictly below 200 make DETUMBLE go NOMINAL; three consecutive strictly above 500 make NOMINAL go DETUMBLE. A report at exactly 200 or 500 resets the opposite count, and entering any mode clears both counts.

## Hint 9: switches and housekeeping
`modes_switches` is the mode table: ADCS off only in SAFE; heater on in eclipse (sun false); payload on only in NOMINAL, in sun, and when `payload_ok` is true. `hk_fill` packs the latest reports of each unit, not old ones, with mode, charge, rate (big-endian), the switches byte of the last EPS report (`in->switches`, not the mode table or your own 0x200 request), sun and last accepted counter. The given `bench_switches` already sends the keepalive every 500 ms.

## Hint 10: the last obstacles
Check the first ACK's sequence count, the counter after a code 5 or 6 answer, and an HK packet's values just after a unit changes (the 300 ms truth limit). Print your values on the debug UART or read `output/host_tests.log`; a failing host case names the call, what it expected and what it received.
