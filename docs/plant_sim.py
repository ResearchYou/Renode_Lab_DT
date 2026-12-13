"""Quick check of the AquaLine plant numbers with an ideal controller (spec section 4)."""
dt = 0.01
level, flow, C = 1500.0, 0.0, 0.70
run, speed, valve, dose = 0, 70, 1, 190.0
integ = 0.0
delay = [C] * 150
turb_hist = []
starts = 0; maxl = 0; minl = 9999; cl_min = 9; cl_max = 0; inband = n = 0
closed_since = None; low_since = None
def demand(t): return 300 if t < 8 else 600 if t < 16 else 420
def turb(t):
    if 18.0 <= t < 18.3: return 0.8 + (6.5 - 0.8) * (t - 18.0) / 0.3
    if 18.3 <= t < 23.0: return 6.5
    if 23.0 <= t < 24.0: return 6.5 - (6.5 - 0.8) * (t - 23.0)
    return 0.8
for i in range(int(30 / dt)):
    t = i * dt
    # controller every 200 ms on measured values
    if i % 20 == 0:
        meas_c = delay[0]
        tb = turb(t)
        if tb > 4.0: valve = 0; low_since = None
        elif valve == 0:
            if tb < 2.0:
                low_since = low_since if low_since is not None else t
                if t - low_since >= 2.0: valve = 1
        if level < 1200 and not run: run = 1; starts += 1
        if level > 1800 and run: run = 0
        err = 0.80 - meas_c
        integ = max(-400, min(400, integ + err * 0.2 * 60))
        dose = max(0, min(400, 190 + 300 * err + integ))
    target = (speed * 8.0) if run else 0.0
    flow += (target - flow) * dt / 0.5
    out = demand(t) if valve else 0.0
    level += (flow - out) / 6.0 * dt  # 1 virtual s = 1 plant minute, 1 mm = 6 L
    V = level * 6.0
    C += ((dose * 2.0 - C * out) / V - 0.02 * C) * dt
    delay.append(C); delay.pop(0)
    maxl = max(maxl, level); minl = min(minl, level)
    if t >= 8: n += 1; inband += 0.5 <= C <= 1.0
    cl_min = min(cl_min, C); cl_max = max(cl_max, C)
    if i % 100 == 0: print(f"t={t:5.1f} level={level:7.1f} flow={flow:6.1f} run={run} valve={valve} C={C:5.3f} dose={dose:6.1f}")
print(f"starts={starts} level[{minl:.0f},{maxl:.0f}] C[{cl_min:.2f},{cl_max:.2f}] inband={inband/n:.2%}")
