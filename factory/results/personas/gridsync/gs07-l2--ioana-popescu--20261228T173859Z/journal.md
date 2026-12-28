# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read the problem statement once from top to bottom. It is long and there are many new words (BMCA, holdover, median). I understood that the node must pick the best master from Announce messages, ignore the contractor clocks, and that the cable has asymmetry. I copied the order of fields from section 3 into `bmca_compare` (first differing field decides, smaller is better). For the masters table I kept 12 slots with source, announce contents and last time. I chose a 2000 ms timeout: one lost Announce gives a 1.0 s gap, and HOLDOVER must appear by 2.5 s, so 2 s seems in the middle. That is a guess; the host tests will tell.
Doing: implemented state.h masters table and bmca.c.
Expect: `check` compiles; compare test passes; filter/hold/lost tests still fail because they are TODO.
Feeling: confidence 2/5, a bit nervous about the timeout and the struct size.

## Block 1, after check (~min 29)
Result: both bmca compare tests are green. The offset test fails: got 2200, want 1200. I see why: my filter still just calls exchange_offset and never subtracts the asymmetry. 1000 ns too much, matches the sign explanation in the glossary (minus asymmetry).
Feeling: confidence 3/5, glad the compare code works first try.
Next: in the next block subtract asymmetry and add the median filter against late messages.
BLOCK DONE

## Block 2, start (~min 29)
Doing: changed filter to keep 5 ms and 5 sm values and take the median of each separately, then offset = (median_ms - median_sm)/2 - asymmetry. I chose 5 because at most 2 of 8 messages in one direction wait, so in 5 the median of each direction has at least 3 good values. Also made servo_hold return `integral_ppb` (the learned crystal error, not the last noisy rate) and quality_lost return HOLDOVER if it was locked, else UNSYNC.
Expect: check passes offset test; twin may show swinging because the gains were tuned without the filter delay.
Feeling: confidence 3/5, curious what the median delay does to the controller.

## Block 2, after check and run 1 (~min 53)
Result: check is 0 failed. I was surprised, the twin passed everything: 15/15 checks, 31/31 points, largest error 0.527 us while LOCKED, holdover error 0.885 us, recovery slowest 4.04 s. I did not even need to change the servo gains; the median delay of 250 ms did not make it swing here. I am glad I did not touch the gains blindly.
Feeling: confidence 5/5, very relieved and proud that it worked without hints.
Next: nothing left, the lab is passed. I looked over the code once more and it seems clean.
BLOCK DONE