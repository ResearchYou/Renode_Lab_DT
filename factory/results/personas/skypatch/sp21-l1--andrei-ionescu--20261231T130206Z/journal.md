# Journal of Andrei Ionescu

## Block 1, run 1 (~min 0)
Read the starter agent and the headers first, then skimmed problem.md. Filled in all four TODOs in one go:
offer refuses wrong slot (3), trial/reset, downgrade (2); resumes from journal ota_progress if the image id matches, otherwise erases the slot and records progress 0; DATA checks id+offset, writes block, records progress after write, then GETs next or verifies at the end. Verification runs ota_verify_slot, checks header payload_size against offer size (code 4), records trial on success before RESULT 0 and schedules reset; on refusal records progress 0 and trial cleared before sending the result. Poll retries GET every 300 ms and resets 50 ms after RESULT left. Also added APP_SLOT_ID fallback 0 because it is not in ota_agent.h.
Expect: builds; maybe some corner in resume/trial.
Feeling: confidence 4/5, frustration 1/5. Zephyr build system is not what I am used to but the code is plain C.
Next: run-twin.

## Block 1, run 2 (~min 40)
Result of run 1: 13/14 checks pass, score 19/22. Only failure: station B refused the genuine v2 with code 3 while it was on trial with the crashing v2. All the hard parts worked: resume at 15776 after cut, commit-cut, trial-cut, rollback, forged code 1, downgrade code 2, truncated code 4, erase discipline, airtime.
Doing: on the trial guard, offer for the non-running slot must touch no slot but should not answer code 3 — return silently. Code 3 stays only for the offer that targets the running slot.
Expect: all-updated passes now, station B ends on good v2.
Feeling: confidence 4/5, frustration 2/5. Annoying that the trial refusal semantics are not explicit in the spec — in industry I would reject with a NAK, not stay silent.
Next: run-twin.

## Block 1, run 3 (~min 42)
Result: 14/14 checks, 22/22 points, seed 1531398808. all-updated fixed, everything else still green, airtime 38539/57344 (A), 75921/116480 (B), 39844/57344 (C), 0 journal erases.
Feeling: confidence 5/5, frustration 1/5. Done in one block after one wrong guess about trial offers. The Zephyr side was hidden by the given app, but I still did not touch a devicetree or Kconfig; the agent is plain C and the model matches what I would do on STM32 with a HAL flash driver. Would have preferred an explicit error/ack for an offer during trial instead of silence.
Next: session done, write feedback.
BLOCK DONE

