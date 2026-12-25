# GaraVoce: the announcement filter of a railway station (design spec)

Branch: `stm32f4/q15-audio-filter`. Image tags: `stm32f4-q15-audio-filter-l1` (course lab) and
`stm32f4-q15-audio-filter` (level 2, the full task). Status: build (level 1 complete on the cluster, matrix at two seeds). Replaces roadmap row 11.
One Renode machine, one trusted C# model, about 11 s of wall time for the simulation.

> **Corrections from the build (25 Dec, lane B2; the tree is branch `garavoce/scenario`, image
> `gv03-l1`).** Where a line below disagrees with this list, the list and the tree win.
> 1. **"How the codec works":** the codec moves on before it fetches, so a half has 8 ms.
> 2. **R10 (line 96) and `clock-loss` (line 160):** the flag must come at the loss. At the return
>    it is too late: the first burst played 16 old samples. New sound begins 240 samples after
>    the first burst, not 256.
> 3. **Line 145:** level 1 needs no 320 ms of settling; 64 samples after a change of passage
>    are enough.
> 4. **Line 167, baseline:** `build` and `trusted-inputs`; the checks `trusted-inputs` and
>    `run-completes` were added.
> 5. **Line 181:** 30 typed lines at level 1, not 92.
> 6. **Line 287:** numpy is not needed.
> 7. Only the participant's `src/` is built; `CMakeLists.txt` and `prj.conf` are given.
>
> Source: `~/lab-reports/20261225/B2.md`.

What is already measured (`probe/`, `sim.py` in this directory; logs in `~/lab-runs/s2/probe-1` and
`probe-5`):

- `s2-probe-1`, `s2-probe-5` (base image, 16 MIPS): a C# codec that reads and writes the
  firmware's buffers in SRAM as its own bus master and raises IRQ 62 works. A 63-tap q15 FIR over
  128 samples takes 44,749 to 44,890 instructions (2.81 ms of the 8 ms available), FIR plus three
  Q30 notches plus gain 59,497 (3.72 ms). The same FIR in software floating point finishes 281
  of 2,000 half buffers.
- `sim.py 200`: three correct arithmetic variants and ten numeric mutants on 200 seeds. The
  dBFS figures below come from it unless they say otherwise. 0 dBFS is an rms of 32768.

## 1. Story

Gara de Nord in Bucharest replaces the cabinets that drive its platform loudspeakers. (The
refit, the cabinet and its figures are invented for this lab.) The audio reaches a cabinet
over a kilometre of old copper beside the 25 kV, 50 Hz traction supply. It arrives with mains
hum at 50, 150 and 250 Hz and with a whine between 5 and 7 kHz from the converters of modern
locomotives. The same loudspeakers carry the evacuation messages, so words must stay
intelligible, and a cabinet that switches to battery must not repeat a scrap of an old message.

The cabinet has a microcontroller without a floating-point unit, slowed to 16 MHz to run for
hours on battery. The participant writes the audio path: samples in, filters, samples out,
every 8 ms, for ever.

Learning goals:
1. Own half of a double buffer while the hardware uses the other half.
2. Finish a block of work before a hard deadline, and measure how long it took.
3. Do q15 arithmetic: where to round, how wide the accumulator must be, when to saturate.
4. Keep filter state across block boundaries.
5. (Level 2) See why a low-frequency IIR filter needs more precise coefficients and state than
   its 16-bit input, and choose a format by calculation.
6. (Level 2) Remove a limit cycle in silence.
7. (Level 2) Change a gain without a click.
8. (Level 2) Recover from a loss of the audio clock.

The student writes `q15.c`, `fir.c`, `engine.c` at level 1, and also `notch.c`, `gain.c`,
`recover.c` at level 2. Nothing existing teaches this: QuakeNet filters in floating point at
100 Hz, with no block deadline.

## 2. Topology and models

```
 capture.s16 --> [ codec: GaraCodec.cs, trusted ] --IRQ 62--> [ STM32F4, participant fw.elf ]
 (made from       |  its own bus master:                         rx[256], tx[256] in SRAM
  the seed)       |  writes rx[], reads tx[]
 dac.s16  <-------+  timing.csv: one line per half buffer
```

| Part | Model | Status |
|---|---|---|
| STM32F407, `stm32f4_discovery-kit.repl`, board `stm32f4_disco` | in the image | confirmed: `s2-probe-1` |
| CPU at 16 MIPS: `sysbus.cpu PerformanceInMips 16` | property of `CPU.CortexM` | confirmed: 44,888 instructions took 2,805.5 us (`s2-probe-1`) |
| `GaraCodec.cs` at 0x50000000, IRQ to `nvic@62`: 1 kHz burst clock, SRAM access as bus master | to write; `probe/ProbeCodec.cs` is the working core | confirmed: `s2-probe-1`, 624 of 624 halves; the same IRQ pattern in UnderDeck's `QuadPlant.cs` |
| Exact time at a register write: `cpu.SyncTime()`, then `machine.ElapsedVirtualTime`; `cpu.ExecutedInstructions` | in Renode | confirmed: the two agree to 1 instruction (`s2-probe-1`) |
| Playing a file into the codec, capturing to a file | ordinary C# file access | RISK, small: `capture.s16` was not tried; task gv-01 |
| Clock loss (the codec stops, then restarts at half 0) | to write in `GaraCodec.cs` | RISK, small: gv-01 |
| Soft-float build (`CONFIG_FPU=n`) | Zephyr option | confirmed: `s2-probe-1` |
| `DMA.STM32DMA`, STM32 I2S | the first is in `stm32f4.repl`; there is no STM32 I2S model (`s2-probe-1` list) | not used, and that is why the codec moves its own data |

The build forces the trusted `prj.conf` and `CMakeLists.txt` (`CONFIG_FPU=n`, tick 1 kHz).
`emulation SetGlobalAdvanceImmediately true` belongs in the `.resc`: without it Renode holds
virtual time to real time (16 virtual s cost 21.5 s against 10.2 s, same evidence, `s2-probe-5`).

### How the codec works (this text goes into the statement)

Sample rate 16,000 Hz, mono, signed 16 bit. `rx` and `tx` hold 256 samples each: half 0 is
samples 0 to 127, half 1 is 128 to 255. Every 1 ms the codec makes one burst: it reads the 16
samples at its position in `tx` to play them during the next millisecond, writes the 16 samples
it has just captured to the same position in `rx`, and moves on 16 samples. When it has filled a
half of `rx` it sets `HALF0` or `HALF1` in `STATUS` and raises the interrupt. The firmware then
has until the codec comes back to that half, 8 ms later, to put the result in the same half
of `tx`.

## 3. Requirements

Every signal level is an rms relative to 32768. "Ideal" is the validator's double-precision
model of the documented chain, computed from the same input.

| # | Level | Requirement | Where the number comes from | Failure rate of a correct solution |
|---|---|---|---|---|
| R1 | 1 | Output sample n is the processed input sample n - 256 | Double buffer: 128 samples to capture a half, 128 until it is played | 0. The delay is a property of the codec's clock; any solution that meets R2 has it |
| R2 | 1 | `DONE` for a half comes less than 8 ms after its interrupt, and the half does not change after `DONE` | 128 / 16,000 Hz. After 8 ms the codec reads the first burst | 0. Run time does not depend on the data by more than 141 instructions (44,749 to 44,890). Used: 35 % at level 1, 46 % at level 2, so 54 % margin for the plain C loop |
| R3 | 1 | Error against the ideal at most -80 dBFS (3.3 LSB rms) in speech, loud and quiet passages | The cabinet's codec has a signal-to-noise-and-distortion ratio of 80 dB (its figure in the story, usual for a voice codec); the filter must not be the worse of the two | 0. Level 1: one rounding has an error of at most 0.5 LSB, so rms is at most -96.3 dBFS; truncation at most 1 LSB, -90.3 dBFS. Level 2: worst of 200 seeds -91.1 dBFS for the reference, -90.9 for the plainest correct variant |
| R4 | 1 | Whine left in the output at most -45 dBFS | IEC 60268-16 (speech transmission index) counts no benefit above a signal-to-noise ratio of 15 dB. The quietest announcement is -30 dBFS, so noise at -45 dBFS costs no intelligibility | 0. The given coefficients attenuate 5 to 7 kHz by at least 70.2 dB; the whine enters at -20 dBFS, so about -90 dBFS is left (worst of 200 seeds -89.1) |
| R5 | 1 | Where the ideal exceeds the 16-bit range the output is the limit, 32767 or -32768 | Range of the codec. A wrapped sample is a full-scale click | 0. Exact integer rule. Judged through R3 in the loud passage |
| R6 | 2 | Hum left in the output (50, 150, 250 Hz together) at most -45 dBFS | Same rule as R4. The grid frequency is drawn within 50 +- 0.2 Hz, the ENTSO-E maximum steady-state deviation for Continental Europe | 0 of 200 seeds; worst -50.0 dBFS. At the edge of the draw the ideal notches leave -54, -54 and -56 dBFS (attenuation 2 x offset / width: 0.4/20, 1.2/30, 2/40 Hz), together -50 dBFS: 5 dB, 44 % of the limit in amplitude |
| R7 | 2 | In digital silence the output is at most -80 dBFS | Same source as R3. An IIR filter that rounds its state can hold a constant or a tone for ever (limit cycle) | 0. The state stops moving within 0.5 / (2 pi 50 / 16,000)^2 = 1,297 units of its last bit. With g guard bits that is 1,297 / 2^g LSB: 5.1 at g = 8 (fails), 1.3 at g = 10 (-88 dBFS, passes). 200 seeds agree: -78.3 to -74.7 against -90.3 dBFS |
| R8 | 2 | A new gain is reached linearly over the 128 samples of the block that brings it. In each such block the error is at most -55 dBFS | 25 dB under the quietest announcement: the 15 dB of R4 plus 10 dB, chosen, because a click is wide-band and can fall between words | 0 of 200 seeds; worst -89.7 dBFS. A ramp that is one sample late is accepted (at most -61.5 dBFS in 200 seeds) |
| R9 | 2 | The signal is limited once, after the gain | A loud passage turned down by the operator must come out clean. The FIR can reach 1.952 times full scale (sum of its coefficients' magnitudes) | 0. A 32-bit intermediate holds 1.952 x 32768 with 15 bits to spare. Judged through R3 in the loud passage |
| R10 | 2 | After a clock loss the first 256 samples played are zero | 256 samples is the whole double buffer: anything else is a scrap of an old message | 0. The codec stands still for at least 30 ms; clearing 256 samples takes under 0.1 ms at 16 MIPS, and work in progress ends within 3.8 ms |
| R11 | 2 | From 250 ms after the restart R3 holds again | The slowest filter, the 20 Hz wide notch, forgets with a time constant of 1 / (pi 20) = 15.9 ms | 0. A full-scale leftover decays by 136 dB in 250 ms; 80 dB are needed (147 ms). Both policies, clearing the filter state and keeping it, pass |

Not required, and said so in the statement: where the work runs (interrupt or thread), the
rounding rule, clearing or keeping the state in R11, power use.

One boundary to state openly: a 32-bit accumulator is just enough for the FIR, because
1.952 x 2^30 is below 2^31. The statement gives the sum of magnitudes; the student does the sum.

## 4. Stimulus

`make_audio.py SEED LEVEL` writes `capture.s16`, `gains.csv` and `losses.csv` before Renode
starts. Nothing in the run reacts to the firmware. Announcements are a synthetic speech
stand-in: noise from 300 to 3,400 Hz with a 4 Hz syllable envelope.

| t (s) | Level 1 | Level 2 adds |
|---|---|---|
| 0 - 1 | digital silence | |
| 1 - 4 | announcement at -20 dBFS, whine at -20 dBFS | hum at -20, -26, -30 dBFS (50, 150, 250 Hz) |
| 4 - 6 | digital silence | R7 is judged here |
| 6 - 8 | clipped announcement: a full-scale square wave | gain changes at 7 s |
| 8 - 12 | announcement at -30 dBFS, whine at -20 dBFS | hum; gain changes every second |
| 12 - 16 | (run ends at 12) | announcement at -20 dBFS; two clock losses |

Drawn per run from the seed: the grid frequency 49.8 to 50.2 Hz, the whine 5,000 to 7,000 Hz,
the square wave 700 to 1,100 Hz, the speech noise and its phase, a common offset of 0 to 127
samples for all passage starts (no passage begins on a block edge), each gain from
{0.25, 0.5, 1, 2} and never the same twice (at 9 and 10 s always one extreme and then the other:
with free draws a 64-sample ramp passed at some seeds), and for each clock loss its burst and its length
(30 to 60 ms, the changeover of a relay from mains to battery). The first loss falls while
half 0 is being filled, the second while half 1 is, so that a firmware that counts halves
itself goes wrong at one of them for every seed.

| Accept or reject rule | Nearest rejected value on offer |
|---|---|
| Limit at 32767 (R5) | in the run, about half of the samples of the clipped passage lie above the limit, by up to 19 to 24 % at gain 1; the host suite offers 32767, 32768, -32768 and -32769 exactly |
| Guard bits (R7) | 8 bits, -78.3 to -74.7 dBFS, against the limit of -80 |
| Notch frequency (R6) | Q14 coefficients move the 50 Hz notch by up to 2 Hz |
| Ramp length (R8) | a ramp of 64 samples |
| Which half (R1, R10) | a loss one burst before the end of a half (burst 1 to 6 of 8 is drawn; 6 leaves one burst) |

## 5. Checks

All evidence is written by `GaraCodec.cs` outside the simulated machine: `dac.s16` (what the
codec read from `tx` at each burst) and `timing.csv` (time of interrupt, time of `DONE`, and
whether the half was still equal at each burst to the copy taken at `DONE`). The firmware can
only change `dac.s16` by producing audio, and the audio is what is judged. It never sees the
seed, and UART output is shown in the report but never graded.

The first 320 ms of every passage are not judged by the error checks (settling, see R11), and
blocks with a moving gain are judged by `gain-ramp` only.

| Id | Level | Group | W | Judges | Pass condition |
|---|---|---|---|---|---|
| `build` | 1 | build | 1 | | `fw.elf` builds with the trusted configuration |
| `native-tests` | 1 | build | 1 | R3, R5 on the host | the trusted host suite passes |
| `stream-order` | 1 | functional | 2 | R1 | over every 0.5 s of announcement the output fits the ideal best at a delay of 256, not at 0, 128, 384 or 512, and the error is at least 10 dB below the ideal |
| `block-deadline` | 1 | timing | 3 | R2 | every half from 0.1 s on has one `DONE` in time and no change after it. No half may be missing |
| `filter-accuracy` | 1 | functional | 3 | R3 | error in the announcements at most -80 dBFS |
| `whine-rejection` | 1 | functional | 2 | R4 | least-squares fit of the whine at most -45 dBFS **and** the 300 to 3,400 Hz level within 1 dB of the ideal (silence does not pass) |
| `loud-passage` | 1 | robustness | 2 | R5, R9 | error in the clipped passage at most -80 dBFS |
| `hum-rejection` | 2 | functional | 3 | R6 | fit of the three hum tones at most -45 dBFS and the speech band within 1 dB |
| `idle-noise` | 2 | functional | 2 | R7 | rms in silence at most -80 dBFS, and the announcement before it was played |
| `gain-ramp` | 2 | functional | 2 | R8 | each block with a moving gain: error at most -55 dBFS |
| `clock-loss` | 2 | robustness | 3 | R10, R11 | both losses: 256 zero samples, then R3 from 250 ms on |

Weights: level 1 has 14 points, level 2 has 24. Void run (labkit `infrastructure_error`): the codec log has
no end line, `dac.s16` has not the length the virtual time gives, or the ideal model fails its
own self-test. A firmware that crashes is not void: the codec keeps running and plays what is in
`tx`.

**Starter baseline.** The starter configures the codec, takes the interrupt, reads `STATUS` and
does nothing else. Expected: `build` passes and nothing else does, at both levels (measure it
in gv-04).

### Size (changed lines, starter to reference; estimates)

| File | Level 1 | Level 2 |
|---|---|---|
| `q15.c` saturate, round | 12 | 12 |
| `fir.c` history, 63 taps (level 2: 32-bit output) | 35 | 38 |
| `engine.c` ISR, which half, process, `DONE` | 45 | 60 |
| `notch.c` coefficient format, state, three sections | | 55 |
| `gain.c` ramp, final limit | | 25 |
| `recover.c` clock loss | | 35 |
| Total | **92** | **225** |

The probe firmware's FIR and notch loops are 13 and 16 lines, which supports the estimates.
Level 1 is an entry level (difficulty 2 of 5) and may be passed by every persona. It keeps some
bite as long as the statement never prints the FIR loop. If four of four pass at the first
run, move `idle-noise` and one 50 Hz notch down to level 1.

## 6. Mutants

Written as patches of the reference; EXPECTED before the runs. "Kill" names the run check that
must fail at every seed. Figures: worst and best of 200 seeds in `sim.py`.

| # | Mutant | Kill |
|---|---|---|
| 1 | `trunc_products`: shift each product, not the sum | `filter-accuracy` (-60 dBFS) |
| 2 | `wrap`: cast without saturation | `loud-passage` (+1.9 to +3.4) |
| 3 | `history_lost`: FIR history zero at each block | `filter-accuracy` (-26) |
| 4 | `history_shifted`: the 62 old samples are taken one sample too early | `filter-accuracy` (-28 dBFS) |
| 5 | `wrong_half`: processes the half the codec is filling | `stream-order` |
| 6 | `toggle_half` (level 2): own counter in place of `STATUS` | `clock-loss` |
| 7 | `done_early`: `DONE` first, then the work | `block-deadline` (change after `DONE`) |
| 8 | `float_fir`: software floating point | `block-deadline` (281 of 2,000 halves, `s2-probe-5`) |
| 9 | `skip_every_100th`: one half in 100 not processed | `block-deadline` |
| 10 | `no_fir_l2`: notches only | `whine-rejection` |
| 11 | `taps_31`: only the middle 31 taps | `filter-accuracy` (-56 dBFS; the whine is at -61 and passes R4) |
| 12 | `q14_coeff` | `hum-rejection` (-40 to -37) |
| 13 | `q15_state`: 0 guard bits | `idle-noise` (-30 to -27) |
| 14 | `guard_8`: 8 guard bits, the nearest wrong value | `idle-noise` (-78 to -75) |
| 15 | `two_notches`: 250 Hz missing | `hum-rejection`: the tone stays at -30 dBFS |
| 16 | `clip_between`: 16-bit limit after the FIR | `loud-passage` (-34 to -25) |
| 17 | `gain_step`: no ramp | `gain-ramp` (-42 to -24) |
| 18 | `ramp_64` | `gain-ramp` (-47 to -29) |
| 19 | `gain_ignored` | `filter-accuracy`, `gain-ramp` |
| 20 | `stale_tx`: no clearing after a clock loss | `clock-loss` |
| 21 | `mute_forever`: no output after the first loss | `clock-loss` |
| 22 | `rx_not_restarted`: works on a stale half after the restart | `clock-loss` |
| 23 | `reset_on_zero`: notch state cleared whenever an input sample is 0, meant as a cure for the limit cycle | `filter-accuracy` (about 4 zero samples in 3 s of announcement; over the 9 s judged, a seed with none has a probability below 1e-5) |

Not a run-check mutant: `history_61`, one old sample too few. The outermost coefficient is 4 of
32768, so the error stays at -101 dBFS and no requirement is broken. The host suite catches it
with a full-scale impulse across a block edge; EXPECTED lists it as "host suite only, not
required". Figures for rows 4 and 11 and for this one: seed 1, computed with `sim.py`'s stimulus.

Host and target split, one per area of the host suite (right on the host, wrong under
`__arm__`): 24 `arch_sat` (wraps) -> `loud-passage`; 25 `arch_fir` (truncates products) ->
`filter-accuracy`; 26 `arch_notch` (0 guard bits) -> `idle-noise`; 27 `arch_gain` (step) ->
`gain-ramp`; 28 `arch_recover` (no clearing) -> `clock-loss`.

Starter shortcuts: 29 `l1_passthrough` (copy `rx` to `tx`, `DONE`) -> `whine-rejection`,
`filter-accuracy`; 30 `l2_is_l1` (the level 1 solution at level 2) -> `hum-rejection`,
`gain-ramp`, `clock-loss`.

## 7. Interface headers (contract files, compared byte for byte)

`include/gara_codec.h`:

```c
#define CODEC_ID       /* 0x00 R  0x47564F43                                            */
#define CODEC_STATUS   /* 0x04 R  HALF0 | HALF1 | CLOCK_LOST; reading clears the flags   */
#define CODEC_RX_ADDR  /* 0x08 W  address of int16_t rx[256], 4-byte aligned, in SRAM    */
#define CODEC_TX_ADDR  /* 0x0C W  address of int16_t tx[256]                             */
#define CODEC_CTRL     /* 0x10 W  1 = run                                                */
#define CODEC_DONE     /* 0x14 W  0 or 1: this half of tx is final                       */
#define CODEC_GAIN     /* 0x18 R  gain at the end of the block just captured, Q12        */
```

`include/gara_audio.h` (the host suite compiles against it):

```c
int16_t q15_sat(int32_t v);                       /* limit to the 16-bit range                */
void fir_reset(struct fir *f);                    /* history to zero                           */
void fir_block(struct fir *f, const int16_t *in, int16_t *out);   /* 128 samples, level 1      */
void fir_block_wide(struct fir *f, const int16_t *in, int32_t *out);  /* same, not limited, level 2 */
void notch_reset(struct notch *s);                /* state to zero                             */
void notch_block(struct notch *s, int32_t *io);   /* 50, 150 and 250 Hz in place               */
void gain_block(struct gain *g, const int32_t *in, int16_t *out, uint16_t target_q12); /* ramp, limit */
```

`include/gara_coeffs.h`: the 63 FIR coefficients in q15 with their sum of magnitudes, and the
three notches as decimal numbers with 9 digits. The student chooses their fixed-point format.
`struct notch` is defined in the participant's `notch_state.h`, since its width is the lesson.

The host suite checks properties (error against a double model, limits, state across blocks)
and never compares bits with the reference.

## 8. Cost and build order

| Quantity | Expected | From |
|---|---|---|
| Machines | 1 | |
| Renode, 16 virtual s | 11 s including start | `s2-probe-5`: 10.7 s for the level 2 arithmetic |
| Whole evaluation | 60 to 75 s | UnderDeck `qd05-rv-ref13`: 67.7 s, of which 50 s simulate; here about 11 s simulate, the Zephyr build and host suite remain, plus the ideal model (2 to 3 s for 16 s of audio) |
| Memory peak | 1.1 to 1.6 GiB, request 2 GiB | `s2-probe-5` 1,053 MB with builds; UnderDeck 1.45 to 1.58 GB |

A matrix of 30 mutants at three seeds is about 20 minutes of simulation in one batch pod.

| Task | Content | Goal check |
|---|---|---|
| gv-01 | `GaraCodec.cs` from `probe/ProbeCodec.cs`: file in, file out, `timing.csv`, clock loss, gain; `gen_resc.py` | a trusted pass-through firmware returns `capture.s16` delayed by exactly 256 samples; the snapshot flag trips for a firmware that writes after `DONE`; two runs are byte-identical |
| gv-02 | `make_audio.py` and `ideal.py` from `sim.py`, clock losses added | pytest: `ideal.py` equals `sim.py`'s ideal; each drawn value stays in its range over 1,000 seeds; no gain change within 0.4 s of a loss |
| gv-03 | reference, both levels; trusted host suite | reference meets R1 to R11 on 20 seeds; margins printed per requirement, each at least 25 % |
| gv-04 | validator (labkit), entrypoint, image with the level as a build argument, starter | reference passes everything, starter passes `build` only; a truncated `dac.s16` gives a void run |
| gv-05 | mutant patches, EXPECTED first, matrix at three seeds | every row as expected on every seed |
| gv-06 | statement, hints, instructor notes, `scenario.yaml`, a report with spectra and with before and after audio | statement lists every term used in a check message; measured line counts |
| gv-07 | persona round 1, four personas per level | pass rates, times, SUS; decision on the level 1 ceiling |

numpy is not in the base image as far as checked (`requirements-base.txt` only); the scenario's
Dockerfile installs it for the validator.

## 9. Risks and the first spike

| Risk | Effect | Settled by |
|---|---|---|
| The codec's file input or clock loss behaves differently from the probe's generated tone | gv-01 slips | gv-01's goal check |
| A participant passes a bad buffer address | exception in the C# model, void run in place of a fail | the model accepts only aligned addresses in SRAM, logs a refusal and plays zeros: test in gv-01 |
| Writing `tx` with `DONE` from an interrupt while a burst reads it | a half is judged changed | bursts happen between instructions; the snapshot is taken at `DONE` |
| A participant enables the FPU with assembler | floating point meets the deadline | not a hole: every requirement is still met. Mentioned in the instructor notes |
| Level 1 is too easy | measures nothing | gv-07, see section 5 |

The feasibility spike is done (`s2-probe-1`, `s2-probe-5`). What is left to prove fits into
gv-01, one worker task: extend `probe/ProbeCodec.cs` with `InPath`, `DacPath` and a list of
clock losses, run the probe firmware as a pass-through for 5 virtual s, and compare the files.
Stop and report if the delay is not exactly 256 samples or two runs differ.
