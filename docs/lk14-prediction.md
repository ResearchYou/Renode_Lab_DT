# lk14 prediction (MeterLink level 1 reference, patches, EXPECTED)

Written at 13:41 local on 30 Dec while the build-only pod `lk14-build` was running and before
its log was read. No firmware row flew in this task (no matrix; the old image cannot fly the
level 1 plan with R14/R15).

## Level 1 reference and starter (D1, D2)

`reference/firmware-l1/src/meterlink.c` adds only R15's idle timer in the level 2 form:
`T_IDLE_US`, `idle_deadline`/`idle_active`, `arm_idle()`, `arm_idle()` on connect and on every
good frame while connected, the deadline checked before waiting, the receive wait cut to it,
and `connected = false; req_len = 0` when it runs out. R14 is the already present branch that
answers `ready` when `N(S)` is not `V(R)`:

```
	if (ns != (uint8_t)(vr & 7)) {
		out(ctrl_s(ML_RR, vr), NULL, 0);
		return;
	}
```

Measured with `trusted/tools/typed_lines.py`:

| Tree | ml_frame.c | meterlink.c | total |
|---|---:|---:|---:|
| level 1 (`firmware/src` -> `reference/firmware-l1/src`) before | 68 | 116 | 184 |
| level 1 after | 68 | 145 | 213 |
| level 2 (`levels/2/firmware/src` -> `reference/firmware-l2/src`) after | 13 | 146 | 159 |

The level 2 starter is the new level 1 reference plus `TODO(level 2)` lines. The inactivity and
repeated-request marks are gone (both solved); the frame-offset mark gains the sentence that an
answer can be longer than 255 bytes. The remaining TODO lines are the window/max field, the
frames sent/offsets/retransmission timer, the 255-byte offset warning, the two S-frame
acknowledgement/not-ready marks, the N(R) mark, the two answer-cut/window marks, the per-frame
retransmission timer mark, and the send-again-on-timer mark (10 lines).

## Patches (D3)

All 29 level 1 patches (23 mutants, 6 alternatives) apply to the new reference with
`patch -p1 -F0 --dry-run`. Old patches changed only context/hunk lines; the 17 old mutants keep
the same mistake and changed-line count. New patches changed lines:

| New design | File | Changed lines |
|---|---|---:|
| `dup_accepted` | `src/meterlink.c` | 6 |
| `no_idle` | `src/meterlink.c` | 3 |
| `idle_500ms` | `src/meterlink.c` | 2 |
| `idle_from_connect` | `src/meterlink.c` | 1 |
| `idle_keeps_numbers` | `src/meterlink.c` | 10 |
| `dup_advances` | `src/meterlink.c` | 1 |
| `idle_poll_100ms` (alternative) | `src/meterlink.c` | 15 |

`idle_keeps_numbers` skips resetting `vs`/`vr` only on the connect that follows an idle expiry;
`dup_advances` increments `V(R)` before the ready reply to the repeated frame; `idle_poll_100ms`
polls every 100 ms against `heard` and ends only after `T_IDLE_US`.

## EXPECTED level 1 before the build pod (D4)

From `link.evaluate(link.fly(link.draw(1, seed), name), plan)` at seeds 1 and 2 with
`link.T1 = 10**9` (no repetition timer), plus `host-tests` for the six host-suite codec mutants
and the lk10 `TWIN_ONLY` seed-1 `sequence` correction for `fcs_unchecked` and
`arm_fcs_unchecked`:

| Mutant | always | sometimes |
|---|---|---|
| `address_ignored` | ignores,reads,sequence,split | - |
| `cached_value` | idle-end,ignores,reads,split | - |
| `crc_init_zero` | connect,framing,host-tests,idle-end,ignores,once,reads,sequence,split | - |
| `disc_ignored` | connect,sequence | - |
| `dup_accepted` | ignores,once,reads,sequence,split | - |
| `dup_advances` | ignores,reads,sequence,split | - |
| `fcs_high_first` | connect,framing,host-tests,idle-end,ignores,once,reads,sequence,split | - |
| `fcs_unchecked` | host-tests,ignores,reads,sequence | split |
| `flag_not_reused` | host-tests,ignores,reads,sequence,split | - |
| `idle_500ms` | idle-end,ignores,reads,split | - |
| `idle_from_connect` | idle-end,ignores,reads,split | - |
| `idle_keeps_numbers` | idle-end,reads,sequence | - |
| `no_idle` | idle-end,sequence | - |
| `no_partial_rr` | split | - |
| `no_reassembly` | reads,split | - |
| `no_refuse` | connect,idle-end,sequence | - |
| `no_stuff` | framing,host-tests,ignores,once,reads,sequence,split | idle-end |
| `no_unstuff` | host-tests,ignores,once,reads,sequence,split | - |
| `nr_stuck` | ignores,once,reads,sequence,split | - |
| `ns_zero` | ignores,reads,sequence,split | - |
| `seq_not_reset` | idle-end,reads,sequence,split | - |
| `arm_no_unstuff` | ignores,once,reads,sequence,split | - |
| `arm_fcs_unchecked` | ignores,reads,sequence | split |

Reference and all six alternatives (`poll_10ms`, `slow_15ms`, `rr_always`, `extra_flags`,
`idle_poll_100ms`, `other_codec`) pass at both seeds; `starter` is `host-tests`.

## Agreement with `docs/lk13-prediction.md`

The nine old rows that move match its list (`crc_init_zero`, `fcs_high_first` add
idle-end,once; `no_unstuff`, `nr_stuck`, `arm_no_unstuff` add once; `no_stuff` adds once and
sometimes idle-end; `seq_not_reset`, `cached_value`, `no_refuse` add idle-end); the six other
named old rows keep their old row (with `fcs_unchecked`/`arm_fcs_unchecked` carrying the lk10
TWIN_ONLY sequence seed-1 correction). Six new mutant rows and the new alternative are as in
its section 6 table.

Differences from `docs/lk13-prediction.md`'s model table, all from its table being at the model
default `T1 = 200000` while the C level 1 reference has no timer (the `no_resend` fixture):
`address_ignored` adds split; `arm_fcs_unchecked` adds split to sometimes; `dup_accepted` adds
ignores; `fcs_unchecked` adds split to sometimes; `no_stuff` adds ignores; `ns_zero` adds
ignores,reads,split. The prose's "`dup_accepted` loses split" and "`no_stuff` loses its seed-1
`idle-end`" do not match the measured no-resend seeds 1 and 2: `dup_accepted` keeps split and
adds ignores, and `no_stuff` keeps idle-end at seed 1 and adds ignores.

Notes: the old lk10 notes on `address_ignored`, `cached_value`, `no_stuff` and `ns_zero` are
removed because the no-resend model now predicts their whole rows; `fcs_unchecked` keeps its
lk10 note because its seed-1 `sequence` is still TWIN_ONLY; `arm_fcs_unchecked` keeps its
split-mutant note and names the same seed-1 `sequence` TWIN_ONLY.

## Build pod (D6)

`lk14-build` builds 31 trees on `renode-lab/meterlink:lk12-l1`: the new level 1 reference, the
new level 2 starter over `levels/2` files, all 23 level 1 mutants and all 6 level 1
alternatives. Expected: every tree rc 0 with 0 warnings.

## Host proof of R15 (D7)

`tests/` has no native stand-in for the harness functions (`ml_byte_get`, `ml_send`,
`ml_now_us`, `ml_reg_read`, `ml_address`): `trusted/native/driver.c` exercises only the codec
(`ml_fcs`, `ml_build`, `ml_rx_byte`, `ml_may_send`, `ml_acked`) and `tests/data/codecs` holds
codec designs. Therefore no new native stand-in was written; the R15 timing and frame
behaviour of the reference (idle expiry at 2 s, re-arm on each good frame, refusal probe,
state reset, new connect arming) can be shown only on the twin.
