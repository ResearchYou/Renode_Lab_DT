# Journal of Darius Stan

## Block 4, run 3 (~min 68)
Doing: added blanks_total(), gc() (erases dead sectors, else collects fewest-live victim when blank pages below 16), new allocator picking any blank page in good sectors, updated cl_write.
Expect: compile, get past write 433, hopefully answers and double green. Maybe cuts/collections cause new red.
Feeling: confidence 3/5, frustration 3/5. Honestly not sure C is right, submit-and-see.
Next: run-twin.
Result: harness said block had 76 typed lines, over 40 allowance. Had to compact everything into few lines (36 now) before it let me run.
Feeling: confidence 2/5, frustration 4/5. The line counter is strict, C code got ugly.
Next: run the compact version and see verdict.
Result: builds and runs to 7.1s but request 434 never answered; all later checks not reached. Likely infinite loop in my gc/collect around when collection starts. I think it picks a victim whose only free space is inside itself, so copy_page finds no destination and loops.
Feeling: confidence 2/5, frustration 5/5. At least it compiled first try, but I broke 10 checks.
Next: prefer victim with no blank pages so it has somewhere else to copy to, rerun.
Result: 33/33 pass! All green including answers, double, retire, erases, answer-time. Seed 2075543630.
Feeling: confidence 5/5, frustration 1/5. Kind of surprised it worked; the simulator is cool but the statement is way too long.
Next: done, write feedback.
BLOCK DONE

## Block 3, no run (~min 60)
Doing: wrote pick_blank(), copy_page() and collect(): copies live pages of victim to blank pages with fresh sequence numbers, then erases victim.
Expect: compile only after gc/allocator wired next block.
Feeling: confidence 2/5, frustration 3/5. Still guessing about cuts and error cleanup.
Next: add gc trigger, allocator and update cl_write.
BLOCK DONE

## Block 2, no run (~min 40)
Doing: rewrote the map arrays, retire() and mount() to track which physical pages are blank (bitmap) and read all sectors including marked ones, picking the newest sequence per logical page. Kept async writes out for now.
Expect: not compiled yet until allocation/collection updated next block.
Feeling: confidence 2/5, frustration 3/5. C arrays are annoying, lots of bookkeeping.
Next: write the collection function that copies live pages of the fewest-live victim into blank space, erases it, keeps spare room.
BLOCK DONE

## Block 1, run 1 (~min 2)
Sat down, skimmed the problem. It wants some flash layer, starter is level 1 and supposedly gets 28/33, only `answers` and `double` red. There are TODO comments in cl_ftl.c about collection/erase. Running the starter first to see the verdict.
Expect: answers and double red like it says.
Feeling: confidence 2/5, frustration 1/5. Mostly tired, lots of text.
Next: read the report.
Result: 28/33 as advertised. Only answers (write 420 answered full) and double (just consequence of full) are red.
Feeling: confidence 2/5, frustration 2/5. It says fix collection to make room, rest green.
Next: the TODO in cl_ftl.c says a sector with no live page can be erased and used again. I'll allow is_free on stale sectors and erase them in take().

## Block 1, run 2 (~min 8)
Doing: changed is_free to accept stale sectors with no live page and take() to erase them (retire if erase fails).
Expect: writes stop hitting full; answers and double maybe green. Cuts/copies still might break stuff.
Feeling: confidence 3/5, frustration 2/5. Like patching a Python bug, hope the OJ says AC.
Next: run-twin and read verdict.
Result: still full, now write 433 instead of 420. Got 13 more writes, no new green. double still red from full.
Feeling: confidence 2/5, frustration 3/5. Small progress but same failure.
Took hint 2: collect in cl_write before you need room, take good sector with fewest live pages, count spare sectors and keep more than one (four enough).
Next block: implement collection that copies live pages to another sector then erases victim, keeping spare room.
BLOCK DONE

