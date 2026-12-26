# Journal of Cristian Neagu

## Block 1, before run 1 (~min 10)
Skimmed problem, filled the TODOs in gw_e2e (DLC/CRC/counter), gw_cluster (speed/soc/power conversions, 30 ms timeout + 2 good frames), gw_doors (0x210 counter+CRC), on_body 0x310 handling, and UDS 10/22 F195. Pattern-matched the starter.
Expect: build + native-tests maybe green; shift checks uncertain.
Feeling: confidence 3/5, hope it's mostly free points.
Next: run-twin.
Result: build green, host tests 125/151. Doors functions still TODO (I reverted them to fit typing cap), plus UDS SW DID likely. E2E/cluster host tests passed apparently. Shift didn't run because host suite failed.
Feeling: confidence 3/5, annoyance at the 100-line cap costing me a run. Need doors + UDS next block.
BLOCK DONE

## Block 2, before run 2 (~min 40)
Doing: finished gw_doors_set/next_frame (0x210 counter+pack), UDS 10 echo session, 22 F195 -> 62 F1 95 "VG03", unknown DID -> 7F 22 31, and on_body handling 0x310 -> 0x210 on change.
Expect: host-tests green, then shift checks visible for the first time.
Feeling: confidence 4/5, just want the report.
Next: run-twin.
Result: 23/23, all checks green, host 151/151. Done in two runs.
Feeling: confidence 5/5, tired but happy. The typing cap was the main annoyance; the report first-red thing actually saved me time.
BLOCK DONE

