# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, skimming the hardware notes. Level 2 adds BMCA, asymmetric-delay correction, robust filtering, and holdover. Starting with bmca + masters table so a master can be chosen at all, then the asymmetry sign from section 2, then a min-window filter for queued messages (waiting only adds positive delay), then servo_hold = integral term (not the noisy proportional output) and quality_lost = HOLDOVER if locked.

Feels like a clean embedded timing problem; gains and a 4-sample min window should be enough given "at most two of eight". Will run the native sample tests first via check.

## Block 1, run 1 (~min 24)
Typing: 95 lines in this block, 23.8 min charged, inside the 160 allowance.
`check` is not available in this lab (it told me to use run-twin). Ran `run-twin` instead.
Changes: BMCA compare over priority1/class/accuracy/variance/priority2/identity, 16-entry announce table with 1.5 s timeout (handles the 1.0 s single-lost-announce gap, meets the 2.5 s HOLDOVER deadline, ignores non-domain-0), 4-sample per-direction min filter for queue waits, offset = (min_ms-min_sm)/2 - asymmetry (asymmetry sign verified against section 2 and the host sample: got 1200 ns), servo_hold returns integral_ppb (not the last proportional-contaminated rate), quality_lost returns HOLDOVER iff locked.
Result: PASS on all 15 checks, 31/31 points, 115/115 host cases. LOCKED at 5.2 s, thermal/congestion max error 0.20 us, holdover max 1.0 us, recovery 3.0 s, 6-9 Delay_Req/s.
Feeling: confidence 5/5, satisfaction 4/5. Clean problem, one-shot pass with margin.

Mentor notes / realism:
- The starter lives up to the "finished level 1" claim; the five TODOs map one-to-one to the five new failure modes. The asymmetry sign is easy to get backwards unless you derive it (ms - sm = 2*(offset + asym)), so that is the first thing to explain to students.
- Servo gain comment says SAMPLES_PER_S 8; with real Sync rates that constant would need to match the observed rate, but the twin's fixed exchange cadence hides it. Worth mentioning as a simplification.
- The 1.5 s Announce timeout sits comfortably between the 1.0 s lost-announce gap and the 2.5 s HOLDOVER limit; students will likely pick either too short (lose the master on a lost Announce) or too long (miss the HOLDOVER deadline).
- `bmca.c` starter comment points to "problem.md, section 5" for ordered comparison, but the comparison rules are section 3 (section 5 is which messages count). Minor documentation bug.
- problem.md mentions `docs/hints.md`; it is not present in the workspace. Minor.
- `check` said "This lab has no quick check" although the brief mentions it conditionally; fine, but the error message arriving via exit code 3 looked slightly like a harness issue before reading it.
- Hardware-side realism: no obvious API misuse in the given code, and gc_now_ns stepping by ~1 ms is documented well enough. Renode run took only ~58 s wall, so timing budget is not a problem for an expert.

BLOCK DONE

