"""R3 content: age a repeated last value only up to the report chain, and count a mismatched value
from the first report that differs after its last equal report."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "trusted/native"))

import check_run  # noqa: E402
import flight  # noqa: E402

LAST_COUNTER = 5


def hk_bytes(soc, rate, switches, sun, counter=LAST_COUNTER):
    """One 17-byte housekeeping packet: CCSDS header, service 2, mode 2, fields."""
    return (bytes([0x00, 0x2A, 0xC0, 0x00, 0x00, 0x0A, 0x02, 0x02, soc,
                   rate >> 8, rate & 0xFF, switches, sun])
            + counter.to_bytes(4, "big"))


def r3_result(out, eps, rates, hks):
    out.mkdir(parents=True, exist_ok=True)
    plan = {"seed": 1, "level": 1, "end_ms": 1000, "commands": [],
            "draw": {"last_counter": LAST_COUNTER, "last_seq": 1}}
    (out / "plan.json").write_text(json.dumps(plan) + "\n")
    bus = []
    for t, soc, sun in eps:
        bus.append(f"{t} EPS id=0x100 soc_mp=0 rep_u8={soc} sun={sun} adcs=0 heater=0 "
                   "payload=0 pay_w=0 arr_w=0 load_mw=0")
    for t, rate in rates:
        bus.append(f"{t} RATE id=0x110 rate_x100={rate} cnt=0")
    (out / "bus.log").write_text("\n".join(bus) + "\n")
    radio = [f"{t} TELEM len=17 data={hk_bytes(*fields).hex()}" for t, fields in hks]
    (out / "radio.log").write_text("\n".join(radio) + "\n")
    return check_run.r3_content(check_run.Run(out))


def test_a_silent_unit_repeating_its_last_value_is_not_judged_after_the_chain(tmp_path):
    # EPS reports stay fresh (last at 300); the ADCS last reported at 100 and is repeated at 390,
    # 290 ms later. The old check measured 290 ms; the chain is 202 ms, so the repeat is not judged.
    eps = [(100, 120, 1), (200, 120, 1), (300, 120, 1)]
    result = r3_result(tmp_path, eps, [(100, 48)], [(390, (120, 48, 0, 1))])
    assert result.ok
    assert result.worst is not None and result.worst <= 202


def test_a_packet_carrying_the_value_before_the_newest_fails_after_350_ms(tmp_path):
    eps = [(100, 120, 1)] + [(t, 121, 1) for t in (200, 300, 400, 500)]
    result = r3_result(tmp_path, eps, [(500, 48)], [(550, (120, 48, 0, 1))])
    assert not result.ok
    assert result.worst == 350
    assert result.at == 550


def test_the_statement_example_ages_a_changed_value_from_the_first_differing_report(tmp_path):
    # Statement R3 example: the ADCS reports 48 at 100 ms, sends nothing at 200 ms and reports 50 at
    # 300 ms; an HK packet at 450 ms carrying 48 is aged 150 ms (from the 300 ms report that differs
    # from 48), while one at 550 ms repeating 50 is past the 202 ms chain and is not aged.
    eps = [(t, 120, 1) for t in (100, 200, 300, 400, 500)]
    result = r3_result(tmp_path, eps, [(100, 48), (300, 50)],
                       [(450, (120, 48, 0, 1)), (550, (120, 50, 0, 1))])
    assert result.ok
    assert result.worst == 150


def test_a_value_never_sent_fails(tmp_path):
    eps = [(t, 120, 1) for t in (100, 200, 300, 400, 500)]
    result = r3_result(tmp_path, eps, [(500, 48)], [(550, (200, 48, 0, 1))])
    assert not result.ok
    assert "soc=200 never sent by the unit, packet at 550" in result.reason


def test_hk_stale_fails_r3_at_seed_1(tmp_path):
    lib = flight.build(tmp_path / "build", ROOT / "trusted/mutations/hk_stale.patch")
    flight.fly(1, lib, tmp_path / "out")
    problems, results = check_run.judge(tmp_path / "out")
    assert not problems
    assert not results["R3"].ok