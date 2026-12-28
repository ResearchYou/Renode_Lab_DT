#!/usr/bin/env python3
"""Q4: logged speed and peak current of two or more runs of one plan: compare.py LOG LOG..."""
import sys

from judge import read_log


def main():
    base = None
    for path in sys.argv[1:]:
        s = {t // 1000: (float(a[1]) * 9.549297, float(a[7])) for t, k, a in read_log(path) if k == "S"}
        base = base or s
        steady = [t for t in s if t in base and (1000 <= t < 5000 or 6000 <= t < 10000)]
        diff = max(abs(s[t][0] - base[t][0]) / base[t][0] for t in steady)
        mean = sum(s[t][0] for t in steady) / len(steady)
        peak = max(v[1] for v in s.values())
        steady_peak = max(s[t][1] for t in steady)
        print(f"{path.split('/')[-1]}: mean_rpm={mean:.2f} worst_rpm_diff_from_first={100 * diff:.3f}% "
              f"peak={peak:.3f} A steady_peak={steady_peak:.3f} A")


if __name__ == "__main__":
    main()
