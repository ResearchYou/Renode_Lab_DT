# Journal of Darius Stan

## Block 1, start (~min 0)
Citit repede problema; m-am uitat mai ales la exemple si la tabelul cu stari. Totul e despre `pg_stroke_step()` in `stroke.c`, ca la Codeforces: o functie mare cu multe cazuri. Nu stiu exact ce e un "latch" sau de ce sunt atatea campuri `_prev`, dar incerc sa scriu starea simpla: BOOT -> IDLE -> CLOSING -> MUTED -> DWELL -> RETURN, plus opriri si erori.
Feeling: confidence 1/5, frustration 2/5. Prea mult text in engleza.
Next: scriu functia si dau check la testul sample.

## Block 1, check 1 (~min 3)
Doing: am scris toata masina de stari intr-o singura functie, cam inghesuit (37 linii). Am folosit helperii dati si cam tot ce stiu din tabelul cu stari.
Expect: testele sample sa treaca, poate vreo eroare de compilare.
Result: check exit 0, SUMMARY pass=24 fail=0. Surprins placut, nu ma asteptam din prima.
Feeling: confidence 3/5, frustration 1/5. Testele sample nu spun totusi nimic de twin-ul adevarat.
Next: dau run-twin sa vad verdictul real.

## Block 1, run 1 (~min 40)
Doing: dupa primul run-twin am vazut ca la boot state=6 STOPPED, pentru ca la primul scan inca nu sosit INPUT si raw=0 (E-stop arata deschis). Am schimbat conditia de e-stop ca in BOOT sa astepte `permit`.
Result: inainte 50/100, 9/17; pare ca boot-ul a blocat toate evenimentele din P si E.
Expect: boot-ready sa treaca si poate multe alte checks care depindeau de starea initiala.
Feeling: confidence 2/5, frustration 3/5. Mult text, putine verde.
Next: rulez din nou.

## Block 1, run 2 (~min 43)
Doing: am vazut ca ram-ul se oprea la p=394.29 mm, exact la intrarea in mute zone. Cred ca operatorul da drumul la butoane fix in jurul zonei mute, iar eu verificam `twohand_held` inainte de `mute_zone_ok`, asa ca state-ul intra in STOPPED in loc de MUTED. Am pus mute_zone_ok primul.
Expect: O3 si productia sa mearga, poate si restul in lant.
Feeling: confidence 3/5, frustration 2/5. Acum inteleg de ce zice "leaving MUTED earlier stops the ram short of BDC".
Next: run-twin.

## Block 1, run 3 (~min 46)
Result: 100/100, toate 17 checks PASS. V1, X1, XL, F1-F10, E1-E3, D1/D2, O2/O3/O4/O5/O6/O7/O8/O9, productie 7 strokes. Mi-a luat 3 run-uri si un check.
Feeling: confidence 5/5, frustration 1/5. Cool sim, dar mult prea mult text in problema; daca nu ghiceam ordinea mute_zone vs twohand_held pierdeam tot.
Next: nimic, am terminat. BLOCK DONE