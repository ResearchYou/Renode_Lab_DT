# The plant of the Spindle spike (`plant.py`, `MotorPlant.cs`: the same arithmetic)

The motor, the half bridges, the Hall sensors, the current sensor and the load are one model. It is
this lab's model: the values are **chosen** for a small spindle, not measured and not from a
datasheet.

## Interface

Three half bridges with a built-in driver: an enable input `EN_k` (GPIO) and a PWM input `IN_k`
(TIM1 channel k, duty `d_k = CCR_k / (ARR + 1)`). `EN_k = 1`: the phase terminal is at `d_k * V`
on average (the driver switches the two transistors itself, with its own dead time, so both on is
impossible). `EN_k = 0`: both transistors off, the terminal floats. A channel not enabled in CCER,
or `MOE = 0`, is `d_k = 0`. The carrier is not simulated; only the duty is used.

## Equations (k = A, B, C; star winding)

    theta_e = p * theta                                   electrical angle
    e_k     = ke * w * f(theta_e - k * 120 deg)           back-EMF
    f(x)    = x/30 (0..30), +1 (30..150), (180-x)/30 (150..210), -1 (210..330), (x-360)/30
    L di_k/dt = v_k - v_n - R i_k - e_k                   for a phase that conducts
    v_n     = mean(v_k - e_k) over the conducting phases  (so that the currents sum to 0)
    T       = ke * sum f_k i_k                            torque
    J dw/dt = T - sign(w) (tc + T_load) - b w
    d theta/dt = w

A phase conducts if it is enabled (`v_k = d_k V`), or if it floats and still carries current
(body diode, drop `Vd`: `v_k = -Vd` for i > 0, `V + Vd` for i < 0; its current stops at zero and
never changes sign), or if its open voltage `v_n + e_k` leaves `[-Vd, V + Vd]`. With fewer than two
conducting phases every current is 0. At `w = 0` the rotor stays while `|T| <= tc + T_load`. A jam
holds `w = 0`. The diode is kept because without it the current of a phase switched off would vanish
at once and a commutation would cost nothing.

Hall signals: `HA = (theta_e - 30) mod 360 < 180`, `HB` the same with 150, `HC` with 270;
code = `HA + 2 HB + 4 HC`. Forward the codes run 5, 1, 3, 2, 6, 4. **0 and 7 are invalid** (a
broken sensor or cable).

## Six-step table (phase driven with PWM / phase held low, the third floats)

| Hall code | theta_e | forward | reverse |
|---|---|---|---|
| 5 | 30..90 | A / B | B / A |
| 1 | 90..150 | A / C | C / A |
| 3 | 150..210 | B / C | C / B |
| 2 | 210..270 | B / A | A / B |
| 6 | 270..330 | C / A | A / C |
| 4 | 330..30 | C / B | B / C |
| 0, 7 | invalid | all off | all off |

## Constants

| Name | Value | Unit | Draw per seed |
|---|---|---|---|
| V supply | 24 | V | fixed |
| Vd diode drop | 0.7 | V | fixed |
| R phase | 1.0 | ohm | +-10 % |
| L phase | 1.0e-3 | H | +-10 % |
| ke per phase (= Nm/A) | 0.010 | V s/rad | +-5 % |
| p pole pairs | 2 | - | fixed |
| J inertia | 2.0e-5 | kg m2 | +-15 % |
| b viscous friction | 5.0e-6 | N m s/rad | +-20 % |
| tc Coulomb friction | 0.005 | N m | +-20 % |
| T_load | 0.005..0.05 | N m | plan |
| rated phase current | 5.0 | A | fixed |

From them: electrical time constant L/R = 1.0 ms; no-load speed about V / (2 ke) = 1200 rad/s
(11 460 rpm); locked-rotor current at duty 1 = V / (2 R) = 12 A; mechanical time constant
J 2R / (2 ke)^2 = 0.1 s.

## Integration and stability

Explicit Euler, fixed step `h`, currents first, then speed, then angle. The current equation
`i' = i + h/L (v - R i)` is stable for `h < 2 L/R` = 2 ms (1.8 ms at the worst draw). Steps flown:
10, 50 and 200 us, factors 200, 40 and 10 below the limit (`plant.py`: 20 us). The mechanical side
(0.1 s) is no constraint. A Hall edge is raised at the end of the step in which the angle crosses, so
it is late by up to `h`: at 10 000 rpm a sixth of a turn is 500 us, so `h` = 200 us is stable and
still too coarse for the edges.

## Hand speed

Ideal six-step at duty D: `D V = 2 ke w + 2 R I + (3 p w L / pi) I`, with
`I = (tc + T_load + b w) / (2 ke)`. The last term is the voltage lost while the current moves from
one phase to the next (about 12 % of the speed here; without it the hand value is wrong by that).

## Five cases on 20 drawn motors (`plant.py`, host; ideal commutation every step, 20 us)

```
case1 correct table, speed error against hand value: n=20 min=-1.557 median=-1.231 max=-0.885 %
case2 one wrong entry, speed / hand value: n=20 min=0.583 median=0.599 max=0.621 
case3 reversed table, speed / hand value: n=20 min=-0.991 median=-0.988 max=-0.984 
case4 no current limit at duty 0.6, peak |i|: n=20 min=6.409 median=7.067 max=7.555 A (limit 5.0 A)
case4b with a 200 us limiter set at 4 A, peak |i|: n=20 min=4.527 median=4.661 max=4.751 A
case5 jam, peak |i| in 100 ms: n=20 min=5.489 median=6.058 max=6.512 A
case5 jam, speed after 100 ms: n=20 min=0.000 median=0.000 max=0.000 rad/s
```

A wrong table entry does not stall this motor: it runs at 60 % of the speed. A reversed table runs
backwards at nearly full speed (the Hall sign tells the firmware, and the plant log shows it). A jam
without a limit holds 6 A at duty 0.5: heat, which this model does not have.

## What this model leaves out

The PWM carrier and the current ripple; dead time; transistor resistance and switching loss; supply
sag, regeneration into the supply and its capacitor; mutual inductance between phases; saturation;
cogging; the true shape of the back-EMF; sensor placement error and Hall bounce; analog noise,
amplifier offset and the sampling instant of a current converter; temperature (so the harm of an
over-current is not simulated, only the current); play and torsion between motor and tool.
