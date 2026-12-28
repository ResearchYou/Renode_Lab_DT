# Journal

## Block 1 (~min 0-20)
Did: first ran the starter to see what the twin says. Build passed, host tests 7/78, all the CRC ones returned 0. Be citit problem.md pe sarite, mai ales exemplele din section 2: MBAP header 7 bytes, RTU CRC low byte first, start 0xFFFF, 1.75 ms silence. Am scris mbap_parse, mbap_build, crc16_modbus, rtu_build si struct rtu_rx. (source: problem.md "The wire")
Result: `check` now shows 9 pass, 2 fail: rtu-check-good and rx-paused still fail because rtu_check, rtu_rx_byte, rtu_rx_done are still stubs. So CRC/mbap/rtu_build look right on sample tests.
Feeling: confidence 3/5, frustration 2/5. C stuff is weird (uint8_t, size_t) but the examples are clear. Am lovit limita de 37/40 linii tiparite in bloc, deci ma opresc aici ca sa nu pierd blocul.
Next: implement rtu_check, rtu_rx_byte, rtu_rx_done, then run check again and run-twin.
BLOCK DONE

## Block 2 (~min 37-67)
Did: wrote rtu_rx_byte (gap >= 1750 us resets len), rtu_rx_done (len>0 and 1750 us since last byte), rtu_check (length >=4, unit match, CRC over n-2, function or function|0x80 with exactly 2-byte exception PDU), and filled in transact: wait 3 ms, flush, build/send RTU, read bytes with rs485_get, stop on 1.75 ms silence, 300000 us timeout, check reply and copy PDU out. (source: problem.md section 2/3, gw_bus.h, rtu.h)
Result: `check` prints all 11 sample PASS. `run-twin` (run 2): build PASS, host suite 78/78 PASS, trusted PASS. Simulation still fails because gateway_run is the one-client blocking starter that never calls transact. Report hints say poll listener and both clients in one loop with per-client buffers.
Feeling: confidence 3/5, frustration 3/5. Mi-e clar ca logica RTU e buna, dar C-ul cu socketi si pollu suna greu. 30/40 linii folosite.
Next: rewrite gateway_run with zsock_poll for listener + 2 clients, per-client buffer, parse complete ADU, call transact and mbap_build or answer_exception.
BLOCK DONE

## Block 3 (~min 67-94)
Did: rewrote gateway_run cu zsock_poll pe server + 2 clienti, buffer separat pe fiecare client (520 bytes), mbap_parse pe buffer ca sa astept request-uri split, si cand am un ADU complet il scot din buffer, chem transact, si daca reply-ul e bun trimit mbap_build, altfel answer_exception 0x0B. (source: report hint dupa run 2, problem.md R1-R14)
Result: `run-twin` (run 3): TOATE cele 12 checks PASS, score 31/31, 78/78 host tests. `own-answer`, `no-answer`, `broken-reply`, `bus-timing` toate verzi.
Feeling: confidence 5/5, frustration 1/5. Mi-a luat 3 blocuri dar a mers din prima dupa ce am pus poll-ul. Cool sim.
Next: gata, am terminat.
BLOCK DONE