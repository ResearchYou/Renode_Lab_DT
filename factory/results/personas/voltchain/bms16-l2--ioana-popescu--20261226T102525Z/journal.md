# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem.md and the starter files. Ran the untouched starter: 3/18 checks pass, lots of "not reached". The chain framing in chain.c is empty stubs and bms_startup/bms_step are empty too. proto.c already looks filled in, so I focus on chain.c and bms.c.
Did: implemented crc16_ccitt (poly 0x1021, init 0xFFFF, loop over bits) and frame_build (sync, len=cmd+addr+payload, CRC over len..payload high byte first). Source: problem.md "The chain protocol" and chain.h comments. Also remembered the worked SNAPSHOT CRC example 0xC49E.
Expect: host tests for CRC vectors should pass, but I cannot run make here, so I'll check with the twin after the chain master is written.
Feeling: confidence 3/5, anxiety 2/5. Nimic nu se intampla inca in raport, dar macar stiu unde e de lucru.
Next: frame_parse, frame_build_error, chain_rec_decode, then chain_transact/auto_address.
BLOCK DONE

## Block 3 (~min 41)
Did: chain_rec_decode reads the 15-byte record and the 19-byte module 1 record with shunt current and pack voltage, all big-endian. chain_transact builds/sends the frame, calls chain_wait_answer once per attempt with retries extra attempts, keeps error answers, returns the timeout error. Source: chain.h record layout and chain.c timeout comments.
Expect: record decode tests pass; ping counter and bad-CRC drop tests pass; retries count matches 3 attempts for retries=2.
Feeling: confidence 3/5, frustration 2/5. Am scris cam multe linii in blocul asta, trebuie sa fiu mai compacta.
Next: chain_auto_address, then bms_startup and bms_step.
BLOCK DONE

## Block 4 (~min 66)
Did: chain_auto_address sends AUTO_ADDRESS to addr 0 with next address 1, retries up to 2 extra times, returns the last CMU's count byte (0 on error/timeout). bms_startup waits 300 ms, auto-addresses, prints the count, runs PING localization, and arms BMS_PC_IDLE. Source: chain.h AUTO_ADDRESS and bms.c startup comments.
Expect: after building the twin, auto-address should pass, and SNAPSHOT/READ_ALL should start at 1.0 s once bms_step also works.
Feeling: confidence 3/5, 3/5. Sper ca 300 ms e destul pentru CMU-uri.
Next: bms_step precharge state machine, then a twin run.
BLOCK DONE

## Block 5, run 2 (~min 86)
Doing: implemented bms_step: CONTACTORS 1 at 0.6 s, wait for bus >=90% or 400 ms timeout; on first timeout open all, set F6 flag, wait 200 ms and retry once; after bus ready request RUN (2), then after 200 ms RUN with precharge open (3). Source: problem.md F6 and bms.h state comments.
Expect: chain master and framing work now, auto-address passes, precharge either works on the healthy bus or exercises F6 correctly; measurement and limits should start at 1.0 s.
Feeling: confidence 3/5, nervous 3/5. Primul run cu cod adevarat.
Result: 18/18 checks PASS, 34/34 points, passed=1. F6 detected at 412 ms and retried 195 ms later; all 15 checks that failed on the starter are green.
Feeling: confidence 5/5, relief 5/5. Nu-mi vine sa cred ca a trecut din primul run cu cod adevarat; imi tremura putin mainile.
Next: session passes, write feedback.
BLOCK DONE

## Block 2 (~min 20)
Did: wrote frame_parse with checks in the requested order (sync -> short -> len range -> CRC/length mismatch) and frame_build_error (0xC0|cmd plus one byte payload). Source: problem.md "The chain protocol" and the error-order comments in chain.h.
Expect: all parse error tests should match; trailing byte gives CHAIN_ERR_CRC as required.
Feeling: confidence 3/5, 4/5. E usor sa inversezi ordinea len/CRC; am citit comentariul de doua ori.
Next: chain_rec_decode (big-endian 15/19 bytes) and chain_transact/auto_address.
BLOCK DONE

