# Journal of Ioana Popescu

## Block 1 (~min 0)
Read the problem statement top to bottom. It's long. The starter already has the replay logic and flash driver; only persist_state and restore_state are TODO. I'll do persist_state first like the "How to work" section says, then run.
Wrote persist_state: build record, find first blank slot, write it, else erase sector 1 and write slot 0. Same structure as the helper comments.
Expect: builds, log shows records being written after each accepted AUTH, but the three power-cut checks still fail because restore_state does nothing.

## Block 1, run 1 (~min 4)
Result: built with only unused-function warnings (record_read, record_valid, record_to_state not used yet, which is because restore_state is still empty). 25/28 checks pass. Only LOW_NONCE_NOT_FULL, REPLAY_DISTANCE_2, REPLAY_SAME_SEQ fail, exactly the three power-cut checks the problem mentions. The flash_controller "Unhandled write ... PSIZE/PG" warnings are expected per the problem. I can see the records being written (warnings on each accepted AUTH). After reset, counter restarts at 1 instead of 4.
Feeling: confidence 4/5, frustration 1/5. Good, the hard part is next: restore_state.
Next: implement restore_state to find newest valid record, load it, then compact to slot 0.

## Block 2, run 1 (~min 20)
Doing: implemented restore_state. Loop over all slots, keep the valid record with the highest counter (copy to stack), load it with record_to_state, then erase sector 1 and write the saved record back to slot 0. If no record is valid, just erase sector 1. Print restored counter with uart_uint. Based on the restore_state comment block in main.c.
Expect: boot prints restored counter=4 after the reset, and all 28 checks pass.
Result: tried run-twin four times, every time "The twin could not start (platform problem, not your code). This run was not counted." logs/run-02..04.log confirm nothing was built or run. So the code change is not tested yet, not because of my code (the message says so).
Feeling: confidence 2/5, frustration 4/5, of. The lab itself is not working.
Next: when run-twin works again, run and see whether all 28 checks pass.

## Block 3, run 6 (~min 40)
Result: run-twin started after a few more platform failures. Boot printed restored counter=0, then after the reset printed restored counter=4. Counter continued at 5 for LOW_NONCE_NOT_FULL, and REPLAY_DISTANCE_2 / REPLAY_SAME_SEQ were both ERR_REPLAY. All 28 checks passed, LAB_RESULT passed=1 score=28/28.
Feeling: confidence 5/5, frustration 1/5. Very relieved, and satisfied that the flash record/compaction idea worked on the first real run.
Next: write feedback.json.

BLOCK DONE