fix(validator): compare every filter line on a second random stream

Why: the validator only counted "SAMPLE seq=" lines and grepped four fixed decision
lines, so a firmware that prints the expected UART without reading the sensor or
running the filters passed (docs/audits/rp2040-sensor-filter-tinyml.md).

How:
- VirtualSensorStream gets a SampleList property (1..64 int16 values, bad lists are
  logged and ignored) so a run can feed its own stream.
- docker/scripts/filters_ref.py mirrors the reference firmware and reads its constants
  from reference/firmware/main.c and model_weights.h at run time; gen draws a stream
  with a range outlier, a threshold-keep/model-drop jump and four samples both keep.
- run_test.sh keeps the named checks, counts matches with grep -oF and compares every
  SAMPLE/THRESHOLD/MODEL/DISAGREE/SUMMARY line of stream 1 and of a fresh seeded
  stream 2 (LAB_STREAM_SEED) with the expected lines; a missing UART file fails.
- build_firmware.sh finds main.c when a run mounts the whole checkout; problem.md and
  the instructor notes explain the two streams and the model's center term.

Runs (image renode-lab/tinyml:f11): lf1-ref 0, lf1-ref-seed/lf1-ref-seed2 0 with the
same stream 2, lf1-starter 1, lf1-hardcode 1 (stream 2 line 1), lf1-halfhard 1
(stream 2 line 2), lf1-wrong1 1, lf1-wrong2 1, lf1-pytest pass.