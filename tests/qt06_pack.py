#!/usr/bin/env python3
"""Packs for qt06's flights on the trial image quiettick:qt06-l2.

    python3 -B tests/qt06_pack.py --part ref|variants --out PACK

ref: the reference at seeds 1..10 and 50001..50010 (full output).
variants: the three accepted alternatives at seeds 1 and 2, the poll and pad-0 variants
at seeds 1 and 2, and the level 2 starter at seeds 1 and 2.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIVEN = ROOT / "levels/2/firmware"
REF = ROOT / "reference/firmware-l2"
SEEDS = (*range(1, 11), *range(50001, 50011))
POLL = "defer_poll_1ms"
PAD0 = "defer_no_tick_pad"


def compose(out: Path, *overlays: Path) -> Path:
    shutil.copytree(GIVEN, out, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    for over in overlays:
        shutil.copytree(over, out, dirs_exist_ok=True)
    return out


def poll_app(text: str) -> str:
    old = """static void arm_timer(void)
{
	int64_t at = next_read;

	if (pending_n > 0 && pending[0].due < at) {
		at = pending[0].due;
	}
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(at), K_NO_WAIT);
}"""
    new = """static void arm_timer(void)
{
	k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(next_read), K_NO_WAIT);
}"""
    assert old in text
    text = text.replace(old, new)
    old = """	for (;;) {
		k_poll(ev, 2, K_FOREVER);
		ev[0].state = K_POLL_STATE_NOT_READY;
		ev[1].state = K_POLL_STATE_NOT_READY;
		int64_t now = k_uptime_ticks();

		if (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
			if (now >= next_read) {
				temperature = meter_temp_read();
				next_read = meter_grid_next(&grid, now);
			}
			uint16_t nonce;

			while (meter_defer_take(pending, &pending_n, now, &nonce)) {
				struct meter_request rq = {
					.cmd = METER_CMD_DEFER,
					.arg = 0,
					.nonce = nonce,
				};

				send_answer(&rq);
			}
			arm_timer();
		}
		while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
			answer(frame);
		}
	}"""
    new = """	for (;;) {
		if (pending_n > 0) {
			k_msleep(1);
		} else {
			k_poll(ev, 2, K_FOREVER);
			ev[0].state = K_POLL_STATE_NOT_READY;
			ev[1].state = K_POLL_STATE_NOT_READY;
		}
		int64_t now = k_uptime_ticks();

		if (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
			if (now >= next_read) {
				temperature = meter_temp_read();
				next_read = meter_grid_next(&grid, now);
			}
			arm_timer();
		}
		uint16_t nonce;

		while (meter_defer_take(pending, &pending_n, now, &nonce)) {
			struct meter_request rq = {
				.cmd = METER_CMD_DEFER,
				.arg = 0,
				.nonce = nonce,
			};

			send_answer(&rq);
		}
		while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
			answer(frame);
		}
	}"""
    assert old in text
    return text.replace(old, new)


def pad0_app(text: str) -> str:
    old = "int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS + 2;"
    new = "int64_t due = k_uptime_ticks() + rq.arg * METER_TICKS_PER_MS;"
    assert old in text
    return text.replace(old, new)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", required=True, choices=("ref", "variants"))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    pack = a.out.resolve()
    if pack.exists():
        raise SystemExit(f"{pack} exists")
    pack.mkdir(parents=True)
    if a.part == "ref":
        compose(pack / "reference", REF)
        rows = [f"reference@s{s}\treference\tQT_SEED={s}" for s in SEEDS]
    else:
        rows = []
        for name in ("defer_relative_work", "defer_one_tick_pad", "one_thread_k_event_abs_sleep"):
            compose(pack / name, REF, ROOT / f"reference/alternatives-l2/{name}")
            rows += [f"{name}@s{s}\t{name}\tQT_SEED={s}" for s in (1, 2)]
        text = (REF / "src/app.c").read_text()
        for name, changed, env in ((POLL, poll_app(text), " QT_RUN_ANYWAY=1"),
                                   (PAD0, pad0_app(text), "")):
            tree = compose(pack / name, REF)
            (tree / "src/app.c").write_text(changed)
            rows += [f"{name}@s{s}\t{name}\tQT_SEED={s}{env}" for s in (1, 2)]
        compose(pack / "starter")
        rows += [f"starter@s{s}\tstarter\tQT_SEED={s} QT_RUN_ANYWAY=1" for s in (1, 2)]
    (pack / "ROWS.tsv").write_text("".join(r + "\n" for r in rows), encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
