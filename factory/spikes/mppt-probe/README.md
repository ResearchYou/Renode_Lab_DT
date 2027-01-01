# HelioCharge mppt-probe (helio1, candidate C7): can the twin judge a solar tracker by LOST?

**Verdict: NO GO** for a fair limit at every draw. One number: in level 1, the fixed duty
chosen in hindsight (duty 0.520) passes LOST <= 0.08 on **1000/1000 draws of each seed base**,
while the reference's worst LOST is 0.0684 (a 25 % margin needs limit >= 0.091). No limit can
keep the right designs with 25 % margin and fail fixed duty, no-averaging, small-step or
no-turn-around at every draw. Level 2 is better (sweeps separate median, not worst): the best
median periodic sweep is 0.087 at T=5 s, but the worst is 0.204 (limit >= 0.27); triggered
sweeps reach median 0.036 and worst 0.224-0.244. Predictions: PREDICTION.md (08:12, before the
first run). Runs are in `~/lab-runs/helio1/`.

**Reading of the review (1 Jan).** The "no" holds for the question as it was asked, and the question was poor in two points.
(1) One panel at one temperature: its best voltage moves only with the logarithm of the light, so a fixed duty is nearly right
at every sky (by hand: 9.14 V a string at full sun, 8.73 V at half). Two panels of different length, one run each, take that
away. (2) Energy lost over a whole run hides the moments that matter: with the sweep the worst draw (0.24) overlaps the best draw
of a tracker without one (0.02), because in some skies the shadow costs little. A judge that looks at windows after each change
has not been tried. The cost (206 to 235 s for 60 s) asks for runs of 30 s. A second, native probe answers these (`helio2`).

## Constants (one table; `python3 check_constants.py` compares it with plant.c and MpptPlant.cs)

| name | value |
|---|---|
| NSTR | 3 |
| NCELL | 18 |
| VT_CELL | 1.3*0.0257 |
| IPH_SUN | 1.5 |
| V_OC_SUN | 10.8 |
| V_BYPASS | 0.5 |
| C_IN | 1000e-6 |
| L_BUCK | 100e-6 |
| R_L | 0.05 |
| R_BAT | 0.06 |
| V_LIMIT | 14.4 |
| I_LIMIT | 2.5 |
| SLOW_RISE | 1.5 |
| DT | 20e-6 |

Sensing: 12 bits, ranges 40 V / 2 A / 20 V, noise 2 counts rms. LOST is
1 - E_tracker/E_ideal over the 1 ms ticks where the ideal unconstrained battery has
terminal voltage <14.4 V and current <2.5 A (cut from the ideal's drawn trajectory only, so a
firmware cannot widen it); counted time is typically 45-60 s of 60 s.

## Answers (command/run gives the numbers)

| Q | Answer | Run / line |
|---|---|---|
| A1 level 1 | no every-draw limit: ref worst 0.0684/0.0606 (b1/b2), inc 0.0640/0.0564, pnov 0.1555/0.1313; fixed duty 0.520 worst 0.0688/0.0757 (passes 100 % at limit 0.08); vocfrac passes 0.81/0.84 (limit 0.08), noavg/smallstep/nowrap 100 %; fastpo 0.402-0.989 fails always, bigstep 0.125-0.248 fails always. Hard edge (0.5 s, 0.3->1.0) tried once on 100 draws: ref median 0.0112->0.0029, smallstep 0.0060->0.0019, fixed still overlaps. | `study.py study --level 1 --draws 1000 --out ~/lab-runs/helio1/A1.json` (11m03s); A1_passfrac.txt; A1_wrong_raw.json |
| A2 level 2 | ref no-sweep median 0.1619 worst 0.4628; ref_sweep T=10 s median 0.1024 worst 0.3721; ref_trig median 0.0366 worst 0.2436; sweep_start 0.1658/0.4631; sweep_1s 0.1601/0.2183. One sweep costs 0.37-0.38 % of the run's ideal energy (0.34 s, 48 points of 5 %, 5 ms settle, 2 readings). Periodic T=0.5..60 s: best median 0.087 at T=5 s (worst 0.307); best worst 0.204 at T=1-2 s; no T keeps worst under 0.10; T>=30 s tends to no sweep. | `study.py study --level 2 --draws 1000 --out ~/lab-runs/helio1/A2.json` (18m59s); `study.py a2t --draws 200` (1m18s), A2T.txt |
| A3 battery limits | cloud 0.2->1.0 in 0.3 s at 14.4 V (voc 12.9, q0 90 As, q_init 87.5 As; 100 noise seeds): reference CV/CC peak 14.453 V (overshoot 0.053 V; max battery current 1.58 A); naive stop-at-14.4 peak 14.557 V (overshoot 0.157 V; max current 2.61 A >2.5 A). Distance to 14.7 V: reference 0.247 V (margin over 0.3 V headroom 82 %), naive 0.143 V (52 %). | `study.py a3`, A3.json |
| A4 settings | reference grid step 0.2/0.5/1/2 % x period 5/10/20/50/100/200 ms x average 1..32 (valid avg<=period), 120 settings x 100 draws: all 120/120 pass worst <=0.10; median range 0.0009-0.0240, worst 0.0029-0.0893; at limit 0.08, 118/120 pass worst (both step 2 %, period 200 ms). The area that passes is the whole valid grid, not a point. | `study.py a4 --draws 100 --out ~/lab-runs/helio1/A4.json` (4m27s), A4.csv |
| B1 ADC | single channel works (`T1 t=0 rc=0 v=1234 took_us=106`); 3 channels in one adc_read works (`T2 rc=0 buf=1111,2222,3333 took_us=306`, driver iterates the channel mask adc_stm32.c:1041-1073); EOC interrupt/async works (`T8 async rc=0 signaled=1 result=0 sample=1700`; driver enables EOCS/EOS adc_stm32.c:1272-1276); continuous+DMA does not work as wired (direct CONT crashed STM32_ADC.OnConversionFinished DivideByZero, helio1-diag; Zephyr DMA path needs dmas + CONFIG_ADC_STM32_DMA, adc_stm32.c:223/2220); timer/external trigger does not start a conversion (`T5 extreq sr=00000000 dr=0`; driver forces software trigger adc_stm32.c:1996 and SWStart :487). A C# model gives a value only beforehand in a per-channel FIFO, FeedSample(value, channelIdx, repeat): timer feeding every 50 us made 10 ms reads lag (`v=0,1,1,2,2`); hooking CR2 SWSTART and feeding there gives the value at conversion start (`CR2START fed=103 -> v=103`). | helio1-b12c, helio1-b3c, helio1-diag, Probe.cs |
| B2 PWM | pwm_set_cycles on TIM4 CH1 works; the C# hook sees ARR=999 and CCR1=100/250/500/750/900/... with duty = request (probe_pwm1.log: `T4 off=34 val=800 arr=999 duty=0.8000`, `FINISH ticks=1500 changes=38`); 1 ms read loop of 1500 ticks: wall 12.18 s vs 12.29 s disabled (helio1-b12a; b12c 12.35 vs 12.33), no cost that shows. | helio1-b12a, helio1-b12c |
| B3 twin | reference firmware with Zephyr 3-channel ADC sequence + PWM, C# plant (20 us inside a 1 ms callback), 60 v s: LOST d1 0.017218 vs native 0.016945, d2 0.005582 vs 0.005531, d3 0.003693 vs 0.004171; two runs of d1 byte-equal (`md5 2c74379e21148010` both); processor s (user+sys) 214.4/222.2/234.6/206.5 for d1a/d1b/d2/d3, wall 214.5/222.3/234.8/206.5 s, peak RSS 2.05 GB at --mem 2Gi. Bound 150 processor s: **not met** (1.4-1.6x). | helio1-b3f |

## A1/A2 tables (LOST; 1000 draws each base; median / worst / best)

| design | L1 b1 | L1 b2 | L2 b1 | L2 b2 |
|---|---|---|---|---|
| ref | 0.0118/0.0684/0.0019 | 0.0105/0.0606/0.0019 | 0.1619/0.4628/0.0282 | 0.1606/0.4103/0.0221 |
| inc | 0.0115/0.0640/0.0019 | 0.0101/0.0564/0.0019 | 0.1617/0.4628/0.0259 | 0.1592/0.4103/0.0201 |
| pnov | 0.0069/0.1555/0.0051 | 0.0069/0.1313/0.0050 | 0.1780/0.4668/0.0196 | 0.1764/0.4169/0.0226 |
| fixed 0.520 | 0.0120/0.0688/0.0011 | 0.0120/0.0757/0.0004 | 0.2035/0.4913/0.0601 | 0.2015/0.4546/0.0345 |
| vocfrac | 0.0519/0.1256/0.0154 | 0.0528/0.1193/0.0183 | 0.2427/0.5177/0.0956 | 0.2419/0.4752/0.0868 |
| fastpo | 0.5596/0.9800/0.4023 | 0.5562/0.9892/0.4021 | 0.4996/0.9914/0.1539 | 0.5200/0.9968/0.1532 |
| noavg | 0.0081/0.0670/0.0022 | 0.0069/0.0520/0.0021 | 0.1676/0.4631/0.0281 | 0.1717/0.4106/0.0199 |
| bigstep | 0.2218/0.2476/0.1381 | 0.2216/0.2478/0.1246 | 0.3652/0.6135/0.2447 | 0.3653/0.5554/0.2554 |
| smallstep | 0.0066/0.0350/0.0002 | 0.0062/0.0314/0.0003 | 0.1839/0.4613/0.0538 | 0.1839/0.4093/0.0379 |
| nowrap | 0.0125/0.0760/0.0020 | 0.0101/0.0812/0.0019 | 0.1610/0.4629/0.0299 | 0.1608/0.4102/0.0161 |
| ref_sweep T=10 s | - | - | 0.1024/0.3721/0.0239 | 0.1009/0.3296/0.0230 |
| inc_sweep T=10 s | - | - | 0.1014/0.3705/0.0239 | 0.1004/0.3846/0.0221 |
| pnov_sweep T=10 s | - | - | 0.1036/0.2601/0.0262 | 0.1031/0.2791/0.0310 |
| ref_trig | - | - | 0.0366/0.2436/0.0124 | 0.0363/0.2095/0.0079 |
| inc_trig | - | - | 0.0362/0.2246/0.0121 | 0.0354/0.2281/0.0076 |
| pnov_trig | - | - | 0.0466/0.2215/0.0212 | 0.0456/0.2206/0.0153 |
| sweep_start | - | - | 0.1658/0.4631/0.0261 | 0.1636/0.4104/0.0189 |
| sweep_1s | - | - | 0.1601/0.2183/0.1353 | 0.1592/0.2100/0.1380 |

## Reproduce (from a clean checkout of dev/mppt-probe)

```bash
export TMPDIR=$HOME/lab-scratch/helio1/tmp PYTHONDONTWRITEBYTECODE=1
cd factory/spikes/mppt-probe
~/lab-sessions/venv/bin/python study.py check      # plant + ref vs fine sweep, 15 s
~/lab-sessions/venv/bin/python study.py study --level 1 --draws 1000 --out ~/lab-runs/helio1/A1.json  # 11 min
~/lab-sessions/venv/bin/python study.py study --level 2 --draws 1000 --out ~/lab-runs/helio1/A2.json  # 19 min
~/lab-sessions/venv/bin/python study.py b3plans   # plans and native LOST for 3 draws
bash part_b/fly_b3.sh helio1-b3a                  # B3 cluster run
```

## What a scenario can build on this (at most 15 lines)

- Level 1 can ask for P&O with settling and averaging and test LOST on clouds, but a fixed
  duty tuned in hindsight is indistinguishable at every draw (2000/2000 pass at limit 0.08):
  do not use fixed duty as the wrong-design mutant; use fast 1 ms P&O or a 10x step (fail all
  draws), or add a battery-voltage swing (Voc 12.2->14.4) so the optimal duty moves.
- Level 2 can use the two-peak mast: no-sweep and one-sweep-at-start fail almost all draws;
  triggered sweep works when a cloud or shadow changes power, but misses the shadow end
  (median 0.036, worst 0.224). Periodic sweep T=5 s has median 0.087, worst 0.307: a limit at
  every draw needs >=0.40; a median/judged-draw limit at 0.15 works for T=3-10 s.
- The twin cannot tell from fixed duty (level 1), no-averaging, 0.1 % step or no-turn-around
  (they pass 100 % at limit 0.10); it can tell fast 1 ms P&O, 10 % step, Voc-fraction (94-100 %
  fail at 0.10), no sweep, one sweep and sweep every 1 s.
 - B1: use Zephyr adc_read with a channel mask (sequence works); feed ADC at the CR2 SWSTART hook or the per-channel FIFO lags; software trigger only; DMA path unproven. B2: hook TIM4 CCR1/ARR; a 1 ms read costs nothing visible. B3: 60 v s is repeatable and LOST matches native to 0.0002-0.0005, but costs 206-235 processor s against the 150 s bound (and 2 GB RAM at 1 kHz plant+1 ms loop); a later scenario needs a slower plant tick timer or a cheaper firmware wake-up.
- A2 arc: periodic sweep T=5 s median 0.087, worst 0.307; triggered sweep median 0.036, worst 0.224; one sweep costs 0.37-0.38 % of run ideal energy. Use triggered sweep plus a periodic fallback if a scenario wants the shadow end.
- The constants of plant.c, MpptPlant.cs and this table are checked by check_constants.py.
