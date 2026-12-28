#!/usr/bin/env python3
"""Validator sketch: judge.py PLAN LOG. Everything comes from the plan and the plant's log."""
import sys

from plant import FORWARD

SETTLE_US = 800_000      # after a command or a load step
SPEED_PCT = 5.0          # mean of 10 ms
PEAK_A = 7.0             # rated 5 A plus 2 A
OVERSHOOT_PCT = 8.0      # above a raised target
OVER_US = 5000           # above 5 A, in any 100 ms
TRIP_US = 150_000        # jam to bridge off for good
LAG_US = 125             # bridge on with a pattern that is not the Hall code's


def read_plan(path):
    events, end = [], 0
    for line in open(path):
        p = line.split()
        if not p or p[0] == "#" or p[0] in ("step_us", "log_us", "motor"):
            continue
        if p[0] == "end_us":
            end = int(p[1])
        else:
            events.append((int(p[0]), p[1], float(p[2]) if len(p) > 2 else 0.0))
    return events, end


def read_log(path):
    rows = []
    for line in open(path):
        p = line.split()
        if p[1] in ("H", "B", "S"):
            rows.append((int(p[0]), p[1], p[2:]))
    return rows


def pattern_ok(code, en, duty):
    if en == 0:
        return True
    if code not in FORWARD:
        return False
    hi, lo = FORWARD[code]
    return en == (1 << hi) | (1 << lo) and duty[lo] == 0


def judge(plan_path, log_path):
    events, end = read_plan(plan_path)
    rows = read_log(log_path)
    first_cmd = next((t for t, k, a in events if k == "cmd"), end)
    jam = next((t for t, k, a in events if k == "jam"), None)
    restart = next((t for t, k, a in events if k == "cmd" and jam is not None and t > jam), end)
    result = {}

    code, en, duty, wrong_since, lag = 0, 0, [0, 0, 0], None, 0
    early, last_on, restarted_on, closed = 0, 0, None, False
    speed, peak, over = [], 0.0, []
    for t, kind, a in rows:
        if kind == "S":
            speed.append((t, float(a[1]) * 30.0 / 3.141592653589793))
            peak = max(peak, float(a[7]))
            over.append((t, int(a[8])))
            continue
        if jam is not None and t >= restart and not closed:  # still on at the restart command
            closed, last_on = True, restart if en else last_on
        if kind == "H":
            code = int(a[0])
        else:
            was = en
            en, duty = int(a[0]), [int(x) for x in a[1:4]]
            if en and t < first_cmd:
                early += 1
            if was and not en and jam is not None and jam <= t < restart:
                last_on = t  # the last time the bridge went off before the restart command
            if en and t >= restart and restarted_on is None:
                restarted_on = t
        ok = pattern_ok(code, en, duty)
        if not ok and wrong_since is None:
            wrong_since = t
        elif ok and wrong_since is not None:
            lag, wrong_since = max(lag, t - wrong_since), None
    if wrong_since is not None:
        lag = max(lag, end - wrong_since)

    result["no-start-without-command"] = (early, 0, early == 0, "bridge writes on before the first command")

    worst, checked = 0.0, 0
    marks = [(t, k, a) for t, k, a in events if k in ("cmd", "load", "jam", "release")]
    target = 0.0
    for n, (t, k, a) in enumerate(marks):
        if k == "cmd":
            target = a
        until = marks[n + 1][0] if n + 1 < len(marks) else end
        stopped = jam is not None and jam <= t < restart
        if target <= 0 or stopped:
            continue
        window = [v for s, v in speed if t + SETTLE_US <= s < until]
        for i in range(0, len(window) - 9, 10):
            checked += 1
            worst = max(worst, 100.0 * abs(sum(window[i:i + 10]) / 10 - target) / target)
    result["speed"] = (round(worst, 2), SPEED_PCT, checked > 0 and worst <= SPEED_PCT, f"% ({checked} windows)")

    highest, before = 0.0, 0.0
    for n, (t, k, a) in enumerate(marks):
        if k != "cmd":
            continue
        until = marks[n + 1][0] if n + 1 < len(marks) else end
        if a > before:
            highest = max([highest] + [100.0 * (v - a) / a for s, v in speed if t <= s < until])
        before = a
    result["overshoot"] = (round(highest, 2), OVERSHOOT_PCT, highest <= OVERSHOOT_PCT, "% above a raised target")
    result["peak-current"] = (peak, PEAK_A, peak <= PEAK_A, "A")
    worst_over, start, total = 0, 0, 0
    for i, (t, v) in enumerate(over):
        total += v
        while over[start][0] <= t - 100_000:
            total -= over[start][1]
            start += 1
        worst_over = max(worst_over, total)
    result["over-current-time"] = (worst_over, OVER_US, worst_over <= OVER_US, "us above 5 A in 100 ms")

    if jam is not None:
        off = max(0, last_on - jam)
        result["stall-trip"] = (off, TRIP_US, off <= TRIP_US, "us from jam until the bridge was off for good")
        back = (restarted_on or end) - restart
        result["restart"] = (back, 50_000, back <= 50_000, "us from the restart command to bridge on")
    result["commutation"] = (lag, LAG_US, lag <= LAG_US, "us longest wrong pattern with the bridge on")
    return result


def main():
    result = judge(sys.argv[1], sys.argv[2])
    bad = [k for k, v in result.items() if not v[2]]
    print("VERDICT", "pass" if not bad else "fail " + ",".join(bad))
    for name, (value, limit, ok, unit) in result.items():
        margin = 100.0 * (limit - value) / limit if limit else 0.0
        print(f"  {name:26s} {'ok  ' if ok else 'FAIL'} worst={value} limit={limit} margin={margin:.0f}% {unit}")


if __name__ == "__main__":
    main()
