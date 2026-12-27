# uv06 prediction (written before any uv06 pod and before the plan-file code)

Read for it: `corridor.py`, the uv03 and uv05 documents, the sa01 probe (spike-quantum) and
the DRV stamps of its `sa01-bpair` pins logs (a model timer fires on time on every machine;
only the delivery of interrupts to a CPU waits for the quantum boundary).

## b. Host proof (item 6)

Verdict, failed set, void set and metrics equal for 20 of 20 seeds at each level; 70 of 70
mutant and alternative rows equal. Times are integer microseconds in both paths. The only
possible source of a difference is the merge of same-microsecond lamp edges into one mask;
it should not occur. The twin's logs do not carry: the fault group (`io<i>.log`), the decoded
plan object and the SYNC time as a number (both are in the frame bytes), which injected frame
is which (bad CRC or foreign address is read from the bytes), and the press list (from the
draw: the judge needs seed and level).

## c. Void

16 of 16 cases exit 3.

## d. Twin (items 3, 4, 7)

- Frames: about 95 a level 2 seed (SYNC about 83, PLAN, PREEMPT, RELEASE, RESET, 8 poisoned),
  about 1900 over 20 seeds. All at exactly the host model's microsecond and bytes. The centre
  model sits on c3 and models' timers are on time, so no difference is expected. A
  difference, if any, would be at most 400 us (a model callback held to the quantum).
- Button and fault edges: all at exactly the drawn microsecond, on c0..c3; largest difference 0 us.
- Widths and ids: 96 of 96.
- Checks, 20 level 2 twins: fail `startup-sequence`, `pedestrian`, `no-dark`, `bus-filter`,
  `plan-change`, `preemption`, `holdover-silence`, `fail-safe-flash` (20 each); pass
  `conflict-free` (no vehicle green or yellow exists to conflict); void `phase-order`,
  `min-green`, `cycle-split`, `corridor-offset`, `slew-limit`, `green-wave`. `bus-filter` and
  `holdover-silence` fail only because all lamps off reads as a flash phase.
- 4 level 1 twins: fail `startup-sequence`, `pedestrian`, `no-dark`; pass `conflict-free`;
  void `phase-order`, `min-green`, `cycle-split`.

## e. SysTick reload (item 5)

83999 at 2000 Hz and 16799 at 10 000 Hz on every controller: the firmware computes it from
the compile-time 168 MHz, so it does **not** follow `nvic_hz / rate - 1` (that would be
84010 to 84025 for a +150 to +300 ppm controller at 2000 Hz).

## f. Repeat, clock error, cost

- `cmp`: all 10 logs of the repeated level 2 seed equal.
- Measured clock error = drawn + about 11.9 ppm (uv03 shows +9 to +11): Renode's SysTick
  seems to count 83999 cycles a tick where the hardware counts 84000. Measured from the
  first and last edge of the 1 s `PED_R` lamp over about 88 s: resolution 400 us / 88 s =
  4.5 ppm on c0..c2 (edges wait for the quantum), about 0.02 ppm on c3.
- 90 s run at 400 us: 130 to 170 s wall (median 140; uv05 130 to 141), peak 2.4 to 2.7 GiB
  (uv05 2.5 to 2.6).
