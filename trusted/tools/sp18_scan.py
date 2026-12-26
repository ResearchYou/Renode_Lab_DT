"""Scan seeds with the repaired sp_airtime predictor and record the two level-1 quantities.

Usage: python3 trusted/tools/sp18_scan.py START END OUT [WORKERS]
Writes one JSON object per seed: {seed, data_a, radio_max, station, ratio}.
"""
import json
import multiprocessing
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sp_airtime


def one(seed):
    p = sp_airtime.predict(seed)
    a = next(v for v in p.values() if v["role"] == "A")
    # airtime ratio per station: B carries two images (65536 B), A and C one (32768 B).
    def size_of(v):
        return 65536.0 if v["role"] == "B" else 32768.0

    worst_sid, worst = max(p.items(), key=lambda kv: kv[1]["radio"] / size_of(kv[1]))
    return {
        "seed": seed,
        "data_a": a["data"],
        "data_lo": a["data_interval"][0],
        "data_hi": a["data_interval"][1],
        "radio_worst": worst["radio"],
        "radio_lo": worst["radio_interval"][0],
        "radio_hi": worst["radio_interval"][1],
        "worst_sid": worst_sid,
        "worst_role": worst["role"],
        "ratio": worst["radio"] / size_of(worst),
        "stations": {
            str(sid): {"role": v["role"], "data": v["data"], "radio": v["radio"],
                       "data_interval": list(v["data_interval"]),
                       "radio_interval": list(v["radio_interval"])}
            for sid, v in p.items()
        },
    }


def main():
    start = int(sys.argv[1])
    end = int(sys.argv[2])
    out = sys.argv[3]
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 2
    with open(out, "w") as f, multiprocessing.Pool(workers) as pool:
        for i, rec in enumerate(pool.imap(one, range(start, end + 1), chunksize=16)):
            f.write(json.dumps(rec) + "\n")
            if i % 1000 == 0:
                f.flush()
                print("scanned", start + i, flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
