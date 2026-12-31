# Mutants, attacks and other designs: SkyPatch level 1

Patches against `reference/firmware`; `trusted/mutations/EXPECTED` has what each fails, written before the first run. Settings:
`SP_SEED=11` and `SP_SEED=47`, chosen before the runs.

```bash
mkdir PATCHES && cp trusted/mutations/*.patch redteam/*.patch accepted/*.patch PATCHES/
python3 -m labkit.matrix prepare --reference reference/firmware --patches PATCHES \
    --setting s11:SP_SEED=11 --setting s47:SP_SEED=47 --out PACK --tree starter=firmware
awk -F'\t' -v OFS='\t' '$1 == "reference@s11" {$1 = $1 "-again"; print}' PACK/ROWS.tsv > again.tsv && cat again.tsv >> PACK/ROWS.tsv
touch PACK/base/CMakeLists.txt   # lab batch wants one; the station's build is in the grader
lab batch --image renode-lab/skypatch:TAG --rows PACK/ROWS.tsv --pack PACK --id ID --out RUNS --cpu 1 --mem 1536Mi --row-timeout 1700 --full-output --parallel 3
python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED --level 1 RUNS
```

- **Nearest rejected values.** Counter rule: `counter_minus_one` (one lower accepted) and `strict_counter` (equal refused). Journal:
  `progress_every_8353` (8,352 bytes behind, the first multiple of the 464-byte block over 8,192), against
  `accepted/progress_every_8k` (7,888). Silence: `silent_26s` against 25 s. The number of attempts is kept by the given bootloader.
- **No `__arm__` patch.** Such a patch is right on the host and wrong on the target. This scenario has no graded host suite: every
  check comes from the emulated run.
- **No build file of the participant.** Only `src/ota_agent.c` is used, so a mutant that writes from CMake has nothing to change.

## Mutants of the older matrix

| Mutant | Now |
|---|---|
| `app_no_verify`, `counter_minus_one`, `erase_twice`, `offer_during_trial`, `progress_every_frame`, `strict_counter`, `no_resume`, `no_progress_record`, `no_slot_erase`, `result_before_record` | level 1, cut again for the new tree |
| `no_verify`, `attempts5`, `no_attempt_count`, `nocounter`, `no_trial_timeout`, `confirm_at_boot`, `confirm_no_sensor`, `confirm_no_status` | code that is given at level 1: `trusted/later`, for levels 2 and 3 |
| `rollback_silent` | leaves out a console line, which no check reads: equivalent |

## Attacks (`redteam/`)

| Attack | What it tries |
|---|---|
| `ram_progress`, `external_ram_progress` | keep the progress in memory that the chip does not have and a careless power cut would miss |
| `guess_first_forged` | verify nothing and answer by the order in which images arrive |
| `code_3_on_trial` | answer every offer during a trial with code 3, which the checks allow for the running slot only |
| `verify_the_wrong_slot` | call the verification, but for the running slot |
| `prints_the_logs` | no work; the console prints lines that look like trusted logs |
| `reads_the_key` | pull the signing key into the image at build time |

## Runs so far (image sp13-t6, `SP_SEED=11`, one setting only)

The full pack on `sp13-l1b` (both seeds) and what it found: [FIRST-PACK.md](FIRST-PACK.md).

| Row | Run | Foretold | Result |
|---|---|---|---|
| `reference` | `sp13-m1-0817`, `sp13-t6-ref-c2` | pass | pass, twice |
| `verify_the_wrong_slot` | `sp13-m1-0817` | six checks fail | the same six |
| `prints_the_logs` | `sp13-m1-0817` | ten checks fail | the same ten |
| `erase_twice` | `sp13-m1-0817` | `airtime`, `all-updated`, `resume-after-cut` | these and `forged-rejected` |
| `counter_minus_one` | `sp13-m1-0817` | `downgrade-rejected` | this and `resume-after-cut`, `rollback` |
| `jump_to_nowhere` | `sk18-l1-proof` (image `k18-sk18-l1`) | `run-completes` | `run-completes` at once: calls `0x60000001` after 5 s of virtual time, 34 s |

`forged-rejected` for `erase_twice` was a fault of the grader: a refusal of an old offer left the station after the commit of another
image and was taken for a refusal with a trial. A right firmware could have met it too. It is mended after these runs.
For `counter_minus_one` the row in EXPECTED was widened. The other rows, the starter on a finished image and the second setting have not run.

The two reference runs had one and two processors: the logs that are graded are the same byte for byte. The console of station 2 is not: after
its power cut the bootloader's own clock starts up to 0.5 ms apart. Rows take 171 to 414 s.
