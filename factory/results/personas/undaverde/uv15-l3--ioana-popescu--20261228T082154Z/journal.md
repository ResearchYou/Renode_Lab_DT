# Journal of Ioana Popescu

## Block 1, start (~min 0)
Am citit problem.md o data de la inceput la sfarsit. Stiu ce e un frame din laboratorul trecut, dar nu am mai scris CRC sau PLAN pana acum. Task-ul nou e `plan_decode`: verifica type PLAN, len 12, main < cycle, calculeaza cross = cycle - main - 2*300 - 2*100. Am copiat `be16` din fisierul existent.
Next: rulez `check` sa vad testele host.
Result (check): 10 cases, 0 failed. Good, plan_decode merge.
Now: rulez `run-twin` pe starter ca sa vad ce pica la level 3. Ma astept sa pice `plan-change` si `preemption` (in control.c inca nu e nimic pentru ele).
Result (run 1): 21/39 points. Pica plan-change si preemption, si inca vreo 5 check-uri de cycle/grid/wave/silence care par sa fie judecate dupa noul PLAN de la 44.482 s. Deci planul nou nu e aplicat deloc, iar preempt nu exista. Build-ul si testele pure trec.
Feeling: confidence 3/5, frustration 2/5. Nu inteleg exact de ce "corrections are gradual" zice 0 runs; probabil pentru ca dupa schimbarea de plan nu urmeaza grila noua.
Next: citesc din nou control.c si scriu inceputul pentru PREEMPT/PLAN (stocarea planului nou si a preempt-ului, abia apoi logica de faza).
## Block 2, before run 2 (~min 21)
Doing: in control.c am adaugat `pending_plan` si `have_pending`. Cand vine un frame PLAN il decodez cu `plan_decode` si il tin minte. Il aplic doar cand sequinta ajunge la urmatorul inceput de ciclu (dupa AR_CROSS -> G_MAIN), unde trec in PH_WAIT_ALIGN ca sa astept grila noului plan; daca vine PLAN in WAIT_ALIGN il aplic direct si recalculez grid_at. RESET curata pending.
Expect: plan-change sa treaca; check-urile de cycle/grid/wave/silence sa se imbunatateasca, preemption inca sa pice.
Result (check 2): 10/10 pure tests.
Feeling: confidence 3/5, putin tensionata ca nu am rulat inca pe twin.
Next: run-twin.
Result (run 2): 36/39! plan-change trece, toate cele 6 check-uri de plan/grid/wave/silence trec. Doar `preemption` mai pica (controller 0: commanded green off 244 ms inainte de RELEASE; controller 3: commanded green a venit in 3182 ms, limita 2500). Normal, inca nu am scris logica de preempt.
Feeling: confidence 4/5, usor incantata ca plan-change a mers din prima. Ma concentrez acum pe preempt.
Next block: implementez PH_PREEMPT_G in control.c.

## Block 3, before run 3 (~min 40)
Doing: am adaugat in control.c preempt_active/preempt_group/align_after. La PREEMPT retin grupa; daca grupa comandata e deja verde trec in PH_PREEMPT_G si o tin pana la RELEASE. Daca e cealalta grupa astept minimul de verde (CUT_GREEN_MS) si pedana, apoi galben 300, rosu 100, PH_PREEMPT_G. La RELEASE ies din verde cu galben; daca a fost CROSS ma aliniez la grila prin WAIT_ALIGN la urmatorul AR_CROSS. Am pus si preempt_group la seq_aspects.
Expect: preemption sa treaca sau sa fie mai aproape.
Result (check 3): 10/10 pure tests.
Feeling: confidence 3/5, 47 de linii tastate in blocul asta, destul de mult; sper sa fie bine.
Next: run-twin.
Result (run 3): 39/39! Toate cele 19 check-uri trec. Emergency preemption: commanded green dupa 1753 ms (limita 2500), back on grid in 0.550 of two cycles. Am terminat înainte de cele 100 de minute.
Feeling: confidence 5/5, foarte bine; cel mai mult m-a ajutat sa despart plan-change de preempt si sa rulez dupa fiecare parte.

BLOCK DONE