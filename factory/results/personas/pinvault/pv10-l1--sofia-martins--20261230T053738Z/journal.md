# Journal of Sofia Martins

## Block 1 (~min 0-20)
Read problem.md and renode/README.md. I wrote the lock-out rule as maths first:
- after 5 wrong in a row, locked while t < t_fifth + 30000 ms; at t = t_fifth + 30000 it is open again.
- during lock-out entries answer LOCKED and do not change the wrong count.
- after lock-out one more wrong (count 6) starts another 30 s.
- on power-up if stored wrong >= 5, locked_until = boot_time + 30000.
Words I looked up / found unclear: "CRC" is not defined (I only see journal.c uses crc32), "nRF52840", "Zephyr", "vault hub", "nibble", "interrupt" are not explained in problem.md. For seven-segment? No, irrelevant. I know nibble = 4 bits from the phrase "one digit in each nibble" maybe not formally defined. I used the hint? Not yet.

Changed pin_check.c: loop over all 6 digits, diff = diff OR (a[i] XOR b[i]), return diff == 0. No early exit, so same instruction count for every PIN (my guess about "One time for every PIN").
Changed policy.c: policy_boot sets wrong and locks 30000 ms if wrong>=5; policy_locked returns now < locked_until; policy_wrong increments and sets locked_until = now+30000 when wrong>=5; policy_right resets wrong=0 and locked_until=0.
Ran check: all samples passed. I expected that, the equations are simple. Confidence 4/5 on the maths, 2/5 on how hub registers/PIN nibbles map in C.
Next: write lock_boot, lock_entry, lock_next_ms, lock_tick, but I still need to understand pin format 0x00123456 -> digits, and what journal record to write before answering.
## Block 2, before run 1 (~min 35)
I wrote lock.c from the problem text. My reading of the PIN format: HUB_PIN(slot) = 0x00123456 means digit 0 is in bits 23..20, so digit i = (pin >> (20 - 4*i)) & 0xF. Empty slot = 0xFFFFFFFF gives digits 15, never equal to 0..9.
Ordering from "Battery": write the journal record BEFORE writing HUB_RESULT, so if the battery is pulled at the shown answer the record is already safe. REC_TRY stores pol.wrong, REC_OPEN stores wrong=0. During lock-out I answer LOCKED, do not journal, do not count.
Bolt: on OPEN write HUB_BOLT=1 and close at now+5000; lock_next_ms returns that time; lock_tick writes HUB_BOLT=0 at or after it. lock_boot writes HUB_BOLT=0 and reads journal_open -> policy_boot.
Typed 45 lines this block (30 min). Expect answers and bolt maybe green; not sure about constant-time because I am not sure what "instructions" the emulator counts (does it count Zephyr library code too?).
Feeling: confidence 3/5, some doubt about boot timing 500 ms phrase and instruction counting.

## Block 2, after run 1 (~min 40)
Result: PASS all 9 checks, 17/17. Constant-time difference 0.00 instructions over 36 cycles. The PIN nibble order and the journal-before-answer order were accepted. Bolt closed 5.000 to 5.000 s after last OPEN. Lock-out and battery-pull checks passed.
Feeling: relief 5/5, confidence 5/5. Still think the statement should define "CRC", "nibble", "Zephyr", "hub", "interrupt" and explain the 500 ms power-on sentence; I guessed and it happened to work.
Next: session passed, write feedback.json.
BLOCK DONE

