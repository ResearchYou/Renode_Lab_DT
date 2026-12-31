# Journal of Ioana Popescu

## Block 1, start (~min 0)
Am citit tot enuntul o data, pe sectiuni. Level 2 cere 3 fisiere: planner.c, record.c, fault.c. Am inceput cu planner si record (copiez tiparele din starter). La planner folosesc predictia incarcarii la eclipsa cu payload-ul oprit si rezerva 20 (prag 80.4%, cu histerezis 4 puncte). La record scriu ambele copii cu aceeasi generatie si CRC, si load alege copia valida cu generatia mai mare. Inca n-am scris fault.c (raman pentru blockul 2). Nu am rulat inca.

## Block 1, run 1 (~min 31)
Ran run-twin. Build and host tests pass (104/104). 12/16 checks pass; power-cut passes! Failed:
- R3 hk-truth: "rate=0 never sent by the unit" at t=103455 (source: report) — cred ca e din cauza ca ADCS-ul ramane silentios si fault.c inca nu il opreste/repornește.
- R12 payload-yield: only 5.4 s of payload, best 35.8 s (15.1%). My planner turned payload off at ~31.6 s and never back on (source: bus.log). Fixed threshold with hysteresis would be better.
- R14 latch-up: 12437 ms over limit (source: report) — fault.c is still empty.
- R15 adcs-recovery: silent ADCS not switched off (source: report) — same, fault.c.
Feeling: confidence 2/5, frustration 3/5. Mi-a luat 39 de linii scrise si blockul a costat 31.2 min. Nu inteleg de ce plannerul cu predictie a oprit payload-ul asa repede; o sa incerc prag fix cu rezerva mica si histerezis.
Next: block 2 scriu fault.c si schimb plannerul pe prag fix.
BLOCK DONE

## Block 2, run 2 (~min 31)
Doing: schimbat plannerul pe prag fix cu rezerva 6 (66.5% pornire, 64.5% mentinere, histerezis 2 puncte) dupa ce am vazut in bus.log ca predictia scadea in timp ce payload-ul era pornit. Scris fault.c: numar 3 rapoarte EPS > 4.0 W pentru latch-up (payload off 2000 ms), si opresc ADCS 1000 ms dupa 500 ms fara raport de viteza. (source: enunt sectiunea Faults + report)
Expect: R12 sa creasca peste 30%, R14 si R15 verzi, R3 poate reparat de ADCS.
Result: ALL 16 checks PASS, 34/34! R12 payload 84.8% of best, R11 worst 52.185%, R14 latch-up clears in ~5 ms (payload off 2 s), R15 ADCS off after 525 ms and comes back, R3 also passes now.
Feeling: confidence 5/5, relief 5/5. Mi-a luat 34 de linii si 27.2 min in blockul asta, dar a meritat. Plannerul cu prag fix si histerezis a mers mult mai bine decat predictia.
BLOCK DONE

