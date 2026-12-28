# Journal of Darius Stan

## Block 1, start (~min 0)
Skimmed problem.md, mostly looked at the examples table. It's a CAN gateway with 5 rules, C files full of TODO. First time doing C firmware, but the validation function looks like a Python if-chain. Did gw_e2e.c: check DLC 8, check CRC with vg_e2e_crc8, then counter difference mod 16, accept 1 or 2, count drops. Didn't know `uint8_t` etc but copied types from the header.
Expect: validation native test green maybe, rest still red since other TODOs.
Result: build PASS, host tests 86/151, fails are speed-5, speed-14... returned 0. That's gw_disp_speed_raw which I left as stub. So my validation is probably fine.
Feeling: confidence 3/5, frustration 2/5. C is weird but the compiler didn't complain. Twin took a while.
Next: fill gw_cluster conversions and timeout, then doors, main and UDS.
BLOCK DONE

## Block 2 (~min 29)
Doing: gw_cluster timeout (tick/on_101/on_101_invalid: 30 ms, two good frames) and rounding helpers speed/soc/batt_low.
Expect: host tests about timeout and conversions go green, still failing power and build.
Result: 106/151 now, timeout and rounding cases pass. Still failing: power (returns 0), plus gw_cluster_build and doors/UDS.
Feeling: confidence 4/5. This mod-16 and rounding stuff is just integer math from Python, easy.
Next: pack_power_kw and gw_cluster_build, then doors and on_body.
BLOCK DONE

## Block 3 (~min 63)
Doing: gw_pack_power_kw (multiply raw values, divide by 100000, round half away from zero, clamp -127..127) and gw_cluster_build (fill all fields, timeout returns true).
Expect: cluster native tests go green.
Result: 125/151. All cluster stuff passes. Remaining fails are doors and UDS.
Feeling: confidence 4/5, a bit tired but close.
Next: gw_doors.c then the UDS level 1 answers, then on_body in main.c.
BLOCK DONE

## Block 4 (~min 87)
Doing: gw_doors_set/next_frame (counter+pack via vg_pack_210), UDS 10 session, 22 F195 VG03, unknown DID 0x31, and on_body handling 0x310 only.
Expect: host suite fully green, then simulation runs.
Result: 21/23! host 151/151 and all sim checks pass except timeout: at t=9.023 expected speed_valid 1 got 0. Looked at the inputs: a bad 0x101 at 9.010 came after two good frames; I was clearing speed_valid on every invalid frame. Rule says invalid only resets the pending count, speed_valid only drops on timeout.
Fix: removed speed_valid=false from gw_cluster_on_101_invalid.
Feeling: confidence 4/5, tired, one check left.
Next: run again.
Result: 23/23 PASS! All 14 checks green, host 151/151.
Feeling: confidence 5/5, tired but happy. The twin is cool, though the problem text was way too long. Take that.
BLOCK DONE

