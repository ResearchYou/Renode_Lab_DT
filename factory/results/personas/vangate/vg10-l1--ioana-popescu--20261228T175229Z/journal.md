# Journal of Ioana Popescu

## Block 1, run 1 (~min 0)
Am citit problema o data de sus pana jos. Am inceput cu gw_e2e.c, cum scrie la "Level 1" (source: problem.md "Level 1").
Doing: am scris gw_e2e_validate cu verificarea DLC, CRC (vg_e2e_crc8) si contorul alive cu d = (counter - ref) & 0xF, acceptand 1 sau 2 si actualizand referinta (source: problem.md regula 1). La drop numar in drop_dlc/drop_crc/drop_counter.
Expect: build trece; native-tests poate nu inca toate (clusterele sunt goale), dar vreau sa vad ca nu am gresit la CRC/contor.
Result: build PASS, trusted-inputs PASS. Host tests 86/151. E2E chiar trece (n-am vazut niciun FAIL e2e). Restul sunt speed/soc/batt/power/cluster/doors/uds, care sunt inca goale. Am deschis host_tests.log.
Feeling: confidence 3/5, usurare ca e2e e bun; ma cam sperie ca sunt 151 de cazuri.
Next: implementez gw_cluster.c (conversiile, timeout-ul si build), apoi doors si UDS.

BLOCK DONE

## Block 2, run 2 (~min 35)
Doing: am completat gw_cluster.c: tick cu timeout la >30 ms, on_101 cu doua cadre bune la rand, on_101_invalid reseteaza numaratoarea, conversiile speed/soc/batt_low si pack_power cu rotunjire si saturare, plus build (source: problem.md regulile 2 si 3).
Expect: testele de speed/soc/batt/power/cluster sa treaca; doors si uds inca vor pica.
Feeling: confidence 3/5. Am depasit putin ritmul si a trebuit sa rescriu mai compact ca sa intru in limita de typing (48/50). Ma simt cam presata de timp.
Result: 125/151 acum. Toate testele de speed/soc/batt/power/cluster trec! Mai pica doar doors si cele 3 uds (25 de cazuri).
Feeling: confidence 4/5, chiar merge. Dar block-ul asta a costat 38 de minute, trebuie sa fiu mai atenta la cat scriu.
Next: gw_doors.c si on_body, apoi gw_uds.c.

BLOCK DONE

## Block 3, run 3 (~min 70)
Doing: am completat gw_doors.c (set returneaza true la schimbare, next_frame incrementeaza contorul si packuieste 0x210), on_body (doar 0x310 cu DLC 8, trimite 0x210 imediat la schimbare; restul ignarate) si gw_uds.c (sesiune, F195 = VG03, DID necunoscut NRC 0x31). (source: problem.md regulile 4, 5 si "Level 1")
Expect: native-tests 151/151, deci sa inceapa si simularea.
Feeling: confidence 4/5, dar mi-e frica de partea de simulare (timeout, firewall) pe care n-am vazut-o inca.
Result: native-tests 151/151 si toate cele 12 verificari din simulare PASS! 23/23 puncte. Am terminat pe bune, chiar daca ma temeam de simulare.
Feeling: confidence 5/5, foarte bucuroasa si usurata. Mi-a placut ca erorile de compiler/test erau clare si ca am putut rula repede dupa fiecare modificare.
Next: scriu feedback.json.

BLOCK DONE

