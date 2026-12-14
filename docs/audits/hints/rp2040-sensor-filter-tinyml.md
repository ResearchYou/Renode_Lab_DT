# Hint ladder: rp2040/sensor-filter-tinyml

## Hint 1: where to start
Run once. The starter boots, reads all ten samples from the virtual sensor and keeps every one, so the summary ends `threshold_keep=10 threshold_drop=0 model_keep=10 model_drop=0 disagreements=0`. Two functions in `firmware/main.c` make the decisions: `threshold_filter_should_keep` still returns `true` and `model_filter_score` still returns `0`, both marked TODO. The model's decision function is there and calls the score. The main loop only updates `previous` when a filter *keeps* a sample, so a dropped sample never becomes the reference for the next one.

## Hint 2: the threshold filter
`threshold_filter_should_keep` gets `value` and `previous_kept`. Two independent rejections: `value` below `THRESHOLD_MIN_VALUE` or above `THRESHOLD_MAX_VALUE`, and `abs_i32(value - previous_kept)` larger than `THRESHOLD_MAX_JUMP`. Return `false` on either, `true` otherwise. Both tests are cheap; the order does not matter.

## Hint 3: the model score
`model_filter_score` is the formula written in the comment of `firmware/model_weights.h`: the bias plus each weight times its feature, where the features are `abs_i32(value - MODEL_CENTER_VALUE)` and `abs_i32(value - previous_kept)`. Compute both distances into `int32_t` first; the weights are negative, so the score falls the further a sample is from the centre or from the last kept value.

## Hint 4: the decision
`model_filter_should_keep` stores the score and currently keeps everything. Replace its `return true` with the threshold from the header: keep exactly when the score is greater than or equal to `MODEL_KEEP_THRESHOLD_Q0`, which is 0 here. Being one off (`>` instead of `>=`) costs the two samples that land exactly on 0, so the summary drops to 5 model keeps.

## Hint 5: what the jump limit really decides
The samples are 500, 506, 612, 520, 785, 532, 340, 650, 545, 498. The jump limit of 220 does not fire once on this stream; the 612 and the 650 are both under it from the last kept value, and the two outliers 785 and 340 are caught by the range alone. So the threshold filter keeps exactly the two borderline samples the model rejects. Do not tighten the jump by guessing: run and compare the per-sample `THRESHOLD` and `MODEL` lines.

## Hint 6: near the solution
Eight threshold keeps and two drops, six model keeps and four drops: the summary must read `threshold_keep=8 threshold_drop=2 model_keep=6 model_drop=4 disagreements=2`. The two disagreements are samples 2 and 7 (106 and 118 jumps): threshold keeps them, the model scores both below 0. The sample 8 after the outlier 340 is a 245 jump and survives only because the threshold measures from the last kept value, not from the last sample. Do not touch the `printf` formats in `main()`; the harness greps them.
