"""What is drawn, and what the Renode script does at a power cut."""
import re
from pathlib import Path

import gen_resc


def test_draws_repeat_and_differ() -> None:
    draws = [gen_resc.draw(seed) for seed in range(300)]
    assert draws[7] == gen_resc.draw(7)
    assert {(d.a, d.b, d.c) for d in draws} == {(a, b, 6 - a - b) for a in (1, 2, 3) for b in (1, 2, 3) if a != b}
    for d in draws:
        assert len({*d.wire, d.id_downgrade, d.id_truncated, d.id_minus_one}) == 8
        assert 35 <= d.cut_a_pct <= 85 and 0 <= d.cut_b_ms <= 500 and 2 <= d.cut_c_ms < 50


def test_lost_answer_comes_before_the_cut_of_station_a() -> None:
    """The gateway sends 464 bytes a block, so the lost GET always lies in the first download of A."""
    assert all((gen_resc.draw(s).lost_get - 1) * 464 < 0.35 * gen_resc.IMAGE_SIZE for s in range(300))


def test_plan_fits_the_gateway_table() -> None:
    assert len(gen_resc.plan_words(gen_resc.draw(1))) == 1 + 3 * (gen_resc.OFFERS + 2)
    assert gen_resc.OFFERS + 2 <= 32  # SP_PLAN_TABLE_MAX


def make_script(tmp_path: Path) -> str:
    images = tmp_path / "images"
    images.mkdir()
    for i, name in enumerate(("v0-a", "v1-a", "v1-b", "v2-a", "v2-b", "v2-bad", "forged", "truncated")):
        (images / f"{name}.bin").write_bytes(bytes([i]) * 0x500)
    witness = Path(gen_resc.__file__).with_name("sp_witness.py")
    script = gen_resc.build_script(gen_resc.draw(1), tmp_path, images, tmp_path, witness, {"a": 0x08020400, "b": 0x08040400, "bad": 0x08020404})
    return script.write(tmp_path / "winter.resc").read_text()


def test_a_reset_fills_every_byte_of_ram_and_the_external_bank_is_gone(tmp_path: Path) -> None:
    text = make_script(tmp_path)
    resets = [line for line in text.splitlines() if line.startswith("macro reset")]
    assert len(resets) == 3
    filled = 0
    for file in {part.split("@")[1].split()[0] for part in resets[0].split(";") if "LoadBinary @" in part}:
        filled += Path(file).stat().st_size * resets[0].count(f"@{file} ")
    assert filled == (256 + 64) * 1024
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert text.count(f"sysbus Unregister sysbus.{name}") == 3


def test_the_clock_is_stopped_ten_times_a_winter_and_between_two_quanta(tmp_path: Path) -> None:
    """A RunFor that ends can shift one machine's clock; a thousand of them made every other run of a seed another run."""
    lines = make_script(tmp_path).splitlines()
    slices = [re.fullmatch(r'emulation RunFor "(\d+):(\d+):(\d+)\.(\d{6})\d*"', line) for line in lines if "RunFor" in line]
    assert len(slices) == gen_resc.MARKS == 10
    lengths = [int(m[1]) * 3_600_000_000 + int(m[2]) * 60_000_000 + int(m[3]) * 1_000_000 + int(m[4]) for m in slices if m]
    assert sum(lengths) == gen_resc.TOTAL_S * 1e6
    assert all(length % round(gen_resc.QUANTUM_S * 1e6) == 0 for length in lengths)
    last = max(i for i, line in enumerate(lines) if "RunFor" in line)
    assert lines[last + 1] == 'python "sp_witness.finish()"'
    assert "RunFor" not in Path(gen_resc.__file__).with_name("sp_witness.py").read_text().split('"""')[2]


def test_the_nine_marks_are_13_5_s_apart_and_count_the_three_stations(tmp_path: Path) -> None:
    lines = make_script(tmp_path).splitlines()
    marks = [line for line in lines if "LABKIT-AT " in line]
    assert len(marks) == 9
    for mark in marks:
        assert "'n0:'" in mark and "'n1:'" in mark and "'n2:'" in mark
        assert "'n3:'" not in mark and "'n4:'" not in mark
    runs = [line.split('"')[1] for line in lines if line.startswith("emulation RunFor")]
    assert runs[:9] == ['00:00:13.500000'] * 9 and runs[9] == '00:00:13.500000'
