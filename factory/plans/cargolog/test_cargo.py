"""Tests of the host model of CargoLog."""
import dataclasses
import itertools
import random
import zlib

import pytest

import cargo

SEEDS = tuple(range(1, 21))


# --- pure functions: known answers worked by hand --------------------------------------------
# CRC-32 (IEEE, reflected) of the nine bytes "123456789" is the published check value.
def test_crc_known_answer():
    assert cargo.crc(b"123456789") == 0xCBF43926


# m = 248 bytes = 1984 bits. r check bits need 2^r >= m + r + 1: 2^10 = 1024 < 1995, 2^11 = 2048
# >= 1996, so r = 11 and one parity bit more: 12 bits, in two bytes whose top four bits are 1.
# The code positions are 3, 5, 6, 7, 9, ... (the powers of two belong to the check bits). The check
# bits are the XOR of the positions of the set data bits; the parity makes data + check + parity even.
#   no bit set:       check 0, parity 0                                  -> F000
#   data bit 0:       position 3 (bits 0, 1); 1 + 2 ones = odd, parity 1 -> F803
#   data bit 1:       position 5 (bits 0, 2); 3 ones, parity 1           -> F805
#   data bits 0, 1:   3 ^ 5 = 6 (bits 1, 2); 2 + 2 ones, parity 0        -> F006
#   data bit 4:       position 9 (bits 0, 3); 3 ones, parity 1           -> F809
#   data bit 1983:    position 1984 + 11 = 1995 = 7CB (8 ones); 9 ones   -> FFCB
@pytest.mark.parametrize("bits,word", [
    ((), 0xF000), ((0,), 0xF803), ((1,), 0xF805), ((0, 1), 0xF006), ((4,), 0xF809),
    ((1983,), 0xFFCB)])
def test_ecc_known_answers(bits, word):
    x = sum(1 << b for b in bits)
    assert cargo.ecc(x.to_bytes(248, "little")) == word


def test_code_positions():
    assert cargo.POS[:5] == [3, 5, 6, 7, 9] and cargo.POS[-1] == 1995 and len(cargo.POS) == 1984


# Logical page 5, sequence 0x01020304: little endian at bytes 0..1 and 2..5; 192 data bytes,
# then CRC-32 of bytes 0..197, FF up to byte 247, the code word, FF to the end.
def test_pack_layout():
    data = bytes(range(192))
    page = cargo.pack(5, 0x01020304, data)
    assert len(page) == 256
    assert page[:6] == bytes((5, 0, 4, 3, 2, 1)) and page[6:198] == data
    assert page[198:202] == zlib.crc32(page[:198]).to_bytes(4, "little")
    assert page[202:248] == b"\xff" * 46 and page[250:] == b"\xff" * 6
    assert page[248] | page[249] << 8 == cargo.ecc(page[:248])
    assert cargo.check(page) == ("good", 5, 0x01020304, data, False)


def test_program_only_clears_bits():
    assert cargo.Chip._and(bytes([0xF0]) + cargo.BLANK[1:], bytes([0x5A]) + cargo.BLANK[1:])[0] == 0x50


def test_check_blank_torn_and_foreign():
    assert cargo.check(cargo.BLANK)[0] == "blank"
    page = cargo.pack(5, 9, bytes(192))
    assert cargo.check(page[:100] + cargo.BLANK[100:])[0] == "bad"
    assert cargo.check(cargo.pack(cargo.LPNS, 9, bytes(192)))[0] == "bad"      # no such page


def _sample(seed=1):
    return cargo.pack(17, 4242, cargo.data_of(seed, 1))


def test_every_single_bit_flip_is_corrected():
    page = _sample()
    want = cargo.check(page)[1:4]
    for bit in range(cargo.PAGE * 8):
        x = int.from_bytes(page, "little") ^ (1 << bit)
        got = cargo.check(x.to_bytes(cargo.PAGE, "little"))
        assert got[0] == "good" and got[1:4] == want, bit


def test_double_flips_never_give_wrong_data():
    page = _sample()
    want = cargo.check(page)[1:4]
    rng = random.Random(7)
    for _ in range(2000):
        a, b = rng.sample(range(cargo.ECC_END * 8 - 4), 2)
        x = int.from_bytes(page, "little") ^ (1 << a) ^ (1 << b)
        got = cargo.check(x.to_bytes(cargo.PAGE, "little"))
        assert got[0] == "bad" or got[1:4] == want, (a, b)


def test_newest_takes_the_highest_sequence_number_that_decodes():
    old, new = cargo.pack(3, 5, bytes(192)), cargo.pack(3, 6, b"\x11" * 192)
    torn = cargo.pack(3, 7, b"\x22" * 192)[:100] + cargo.BLANK[100:]
    assert cargo.newest([new, old, torn])[3] == (0, 6, b"\x11" * 192)
    assert cargo.newest([cargo.BLANK]) == {}


# --- the plan --------------------------------------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_plan_guarantees(level):
    for seed in SEEDS:
        plan = cargo.draw(level, seed)
        assert plan == cargo.draw(level, seed)
        bits = [f[1] for f in plan.flips.values()]
        writes = sum(op == "W" for op, _ in plan.script)
        if level == 1:
            assert bits == [1] * 6 and len(plan.prog_cuts) == 5 and len(plan.cut_after) == 1
            assert not plan.erase_cuts and not plan.prog_fail and len(plan.factory_bad) == 2
            assert writes == 124
        else:
            assert bits.count(1) == 6 and bits.count(2) == 4 and len(plan.prog_cuts) == 6
            assert len(plan.erase_cuts) == 3 and len(plan.late_cuts) == 3
            assert plan.prog_fail and plan.erase_fail and writes >= 3 * cargo.PAGES


# --- every cut position inside one program and one collection --------------------------------
def _quiet(plan, length, **cuts):
    """The plan's first `length` requests with no flip, failure or cut but the ones given."""
    return dataclasses.replace(plan, script=plan.script[:length], flips={}, cut_after=set(),
                               prog_cuts=cuts.get("prog", []), erase_cuts=cuts.get("erase", []),
                               late_cuts=[], prog_fail=0, erase_fail=0)


def _passes(plan, pol):
    run = cargo.fly(plan, pol)
    got = cargo.failed(run, plan)
    # a shortened plan of level 2 has no fault to live through: every check can still be met
    assert not got, got
    return run


@pytest.mark.parametrize("name", ["reference"] + list(cargo.ALTERNATIVES[1]))
def test_every_cut_position_in_one_program_level_1(name):
    base = cargo.draw(1, 1)
    for n in range(cargo.PAGE + 1):
        run = _passes(_quiet(base, 45, prog=[(40, n)]), name)
        assert any("CUT during=prog" in s for s in run[0])


def _first_collection(monkeypatch, plan, name):
    """(programs before, after, erases before, after) of the first collection that copies."""
    seen = []
    real = cargo.Fw.collect

    def spy(fw, victim):
        before = (fw.c.nprog, fw.c.nerase)
        real(fw, victim)
        if not seen and fw.c.nprog > before[0]:
            seen.append((before[0], fw.c.nprog, before[1], fw.c.nerase))

    with monkeypatch.context() as m:
        m.setattr(cargo.Fw, "collect", spy)
        _passes(plan, name)
    assert seen, name
    return seen[0]


@pytest.mark.parametrize("name", ["reference"] + list(cargo.ALTERNATIVES[2]))
def test_every_cut_position_in_one_collection(monkeypatch, name):
    plan = _quiet(cargo.draw(2, 1), 330)
    p0, p1, e0, e1 = _first_collection(monkeypatch, plan, name)
    for cut in range(p0 + 1, p1 + 1):
        lengths = range(cargo.PAGE + 1) if cut == p0 + 1 else (0, 1, 100, 198, 249, 256)
        for n in lengths:
            run = _passes(_quiet(plan, 330, prog=[(cut, n)]), name)
            assert any("CUT during=prog" in s for s in run[0])
    # the erases of the collection, and the next one (a lazy design erases the victim later)
    for cut in range(e0 + 1, e1 + 2):
        run = _passes(_quiet(plan, 330, erase=[cut]), name)
        assert any("CUT during=erase" in s for s in run[0])


# --- rows ------------------------------------------------------------------------------------
# (checks that fail on every seed, checks that fail on some seeds); every other check passes.
ROWS = {
    1: {
        "no_correct": ("durable correct", ""),
        "detect_only": ("correct", "torn"),
        "header_read_uncorrected": ("durable correct", "torn"),
        "mount_no_crc": ("torn", ""),
        "mount_keeps_first_copy": ("durable correct", "torn image"),
        "seq_restarts_at_1": ("durable image", "torn"),
        "map_not_rebuilt": ("durable correct", "torn image"),
        "next_page_from_count": ("stored program-once", "durable torn image"),
        "answers_before_program_ends": ("stored durable", "image"),
        "map_in_ram_only": ("stored durable image", ""),
        "ignores_marks": ("program-once marks", "stored durable torn correct image"),
        "mark_read_at_byte_250": ("program-once marks", "stored durable torn correct image"),
        "rewrites_in_place": ("stored durable program-once image", "torn"),
        "everything_in_ram": ("stored durable image", ""),
        "data_kept_in_processor_flash": ("stored image", ""),
        "always_damaged": ("durable torn correct", ""),
        "always_full": ("answers durable", ""),
    },
    2: {
        "no_correct": ("durable correct double", "torn"),
        "mount_keeps_first_copy": ("durable torn image", "correct double"),
        "seq_restarts_at_1": ("durable image", "answers torn correct double"),
        "mount_no_crc": ("torn", "durable correct image"),
        "ignores_marks": ("stored durable program-once marks", "answers torn correct image"),
        "answers_before_program_ends": ("stored durable", "torn correct image"),
        "no_collection": ("answers", "double"),
        "erases_victim_before_copying": ("durable", "torn correct image"),
        "copies_stale_pages": ("answers durable image",
                               "torn correct double answer-time erases"),
        "junk_sector_taken_as_erased": ("stored durable program-once image", "torn correct"),
        "ignores_fail_bit": ("stored retire", "answers durable torn image"),
        "retired_in_ram_only": ("retire", ""),
        "mount_skips_marked_sectors": ("durable", "torn correct double"),
        "damaged_returns_data": ("double", ""),
        "waits_the_datasheet_maximum": ("answer-time", ""),
        "collects_after_every_write": ("erases", "retire"),
        "rewrites_sector_in_place": ("stored durable torn marks image erases", "correct"),
        "everything_in_ram": ("stored durable image", ""),
        "data_kept_in_processor_flash": ("stored image", ""),
        "always_damaged": ("durable torn correct", "answers"),
        "always_full": ("answers durable", ""),
        "erases_marked_sectors_for_space": ("stored durable marks",
                                            "answers torn correct image"),
    },
}
CASES = [(level, name) for level in ROWS for name in ROWS[level]]


def test_rows_cover_every_mutant_and_red_team():
    for level in (1, 2):
        assert set(ROWS[level]) == set(cargo.MUTANTS[level]) | set(cargo.red_team(level))
        assert all(always for always, _ in ROWS[level].values())
    assert len(cargo.MUTANTS[1]) >= 12 and len(cargo.MUTANTS[2]) >= 14
    assert len(cargo.ALTERNATIVES[1]) >= 3 and len(cargo.ALTERNATIVES[2]) >= 3


@pytest.mark.parametrize("level,name", CASES)
def test_row_fails_its_checks(level, name):
    always, sometimes = (frozenset(x.split()) for x in ROWS[level][name])
    for seed in SEEDS:
        plan = cargo.draw(level, seed)
        got = cargo.failed(cargo.fly(plan, name), plan)
        assert always <= got <= always | sometimes, (seed, name, got)


@pytest.mark.parametrize("level", (1, 2))
def test_reference_and_alternatives_pass(level):
    for seed in SEEDS:
        plan = cargo.draw(level, seed)
        for name in ["reference"] + list(cargo.ALTERNATIVES[level]):
            assert not cargo.failed(cargo.fly(plan, name), plan), (seed, name)


def test_an_early_answer_comes_before_the_cut():
    # flown (cl02-p4, seed 1): PROG page=15, ANS n=16 st=done stored=0, CUT during=prog
    lines, _ = cargo.fly(cargo.draw(1, 1), "answers_before_program_ends")
    kinds = [s.split()[1] for s in lines if s.split()[1] != "STAMP"]
    cuts = [i for i, s in enumerate(s for s in lines if s.split()[1] != "STAMP")
            if s.endswith("CUT during=prog")]
    assert len(cuts) == 5 and all(kinds[i - 2:i] == ["PROG", "ANS"] for i in cuts)


def test_a_cut_erase_keeps_the_mark():
    plan = cargo.draw(2, 1)
    plan.erase_cuts = [1]
    chip = cargo.Chip(plan)
    chip.nprog = cargo.QUIET
    with pytest.raises(cargo.Cut):
        chip.erase(plan.factory_bad[0])
    assert chip.marked(plan.factory_bad[0])
    assert all(cargo.check(p)[0] == "bad" for p in
               chip.a[plan.factory_bad[0] * cargo.SPS:(plan.factory_bad[0] + 1) * cargo.SPS])


def test_reference_of_level_2_passes_level_1():
    plan = cargo.draw(1, 5)
    assert not cargo.failed(cargo.fly(plan, cargo.Policy()), plan)


def test_slow_choices_together():
    # the statement leaves allocation, victim, the moment of collection and what moves free:
    # designs that take the slow end of several at once must pass too (R-a)
    worst = most = 0
    for alloc, victim, reserve, when, rewrite, move in itertools.product(
            ("rr", "first"), ("greedy", "oldest"), (4, 6), ("alloc", "collect"),
            (False, True), (False, True)):
        pol = cargo.Policy(alloc=alloc, victim=victim, reserve=reserve, erase_when=when,
                           rewrite_corrected=rewrite, move_out=move)
        for seed in (1, 2):
            plan = cargo.draw(2, seed)
            run = _passes(plan, pol)
            t, n = cargo.timings(run[0])
            worst, most = max(worst, t), max(most, n)
    assert worst <= 0.75 * cargo.ANSWER_LIMIT and most <= 0.75 * cargo.ERASE_LIMIT


@pytest.mark.parametrize("level", (1, 2))
def test_do_nothing_fails_every_check_but_completion(level):
    for seed in SEEDS:
        plan = cargo.draw(level, seed)
        got = cargo.failed(cargo.fly(plan, "silent"), plan)
        assert got == frozenset(cargo.CHECKS[level]) - {"run-completes"}, seed


# --- the validator ---------------------------------------------------------------------------
@pytest.mark.parametrize("drop", ("MODEL", "END", "STAMP", "REQ"))
@pytest.mark.parametrize("level", (1, 2))
def test_a_log_without_the_models_lines_is_void(level, drop):
    plan = cargo.draw(level, 1)
    lines, image = cargo.fly(plan, "reference")
    k = next(i for i, s in enumerate(lines) if s.split()[1] == drop)
    with pytest.raises(cargo.Void):
        cargo.evaluate(lines[:k] + lines[k + 1:], image, plan)


def test_a_run_without_the_image_is_void():
    plan = cargo.draw(1, 1)
    lines, _ = cargo.fly(plan, "reference")
    with pytest.raises(cargo.Void):
        cargo.evaluate(lines, b"", plan)


def test_an_answer_the_firmware_owes_is_a_failure_not_void():
    plan = cargo.draw(1, 1)
    lines, image = cargo.fly(plan, "reference")
    k = next(i for i, s in enumerate(lines) if s.split()[1] == "ANS")
    assert cargo.failed((lines[:k] + lines[k + 1:], image), plan) == {"answers"}


def test_the_image_is_the_second_evidence():
    plan = cargo.draw(1, 1)
    lines, _ = cargo.fly(plan, "reference")
    assert cargo.failed((lines, cargo.BLANK * cargo.PAGES), plan) == {"image"}


def _stretch(lines, us):
    """The first answer comes `us` after its request."""
    out = list(lines)
    r = next(i for i, s in enumerate(out) if s.split()[1] == "REQ")
    a = next(i for i in range(r, len(out)) if out[i].split()[1] == "ANS")
    out[a] = f"{int(out[r].split()[0]) + us} " + out[a].split(" ", 1)[1]
    return out


def test_answer_time_at_the_limit_passes_and_one_over_fails():
    plan = cargo.draw(2, 1)
    lines, image = cargo.fly(plan, "reference")
    assert not cargo.failed((_stretch(lines, cargo.ANSWER_LIMIT), image), plan)
    assert cargo.failed((_stretch(lines, cargo.ANSWER_LIMIT + 1), image), plan) == {"answer-time"}


def test_erases_at_the_limit_pass_and_one_over_fails():
    plan = cargo.draw(2, 1)
    lines, image = cargo.fly(plan, "reference")
    have = cargo.timings(lines)[1]
    extra = "0 ERASE sector=0 used=0 bad=0"
    at = lines[:1] + [extra] * (cargo.ERASE_LIMIT - have) + lines[1:]
    if 0 in plan.factory_bad:
        at = [s.replace("sector=0 used=0", "sector=1 used=0") for s in at]
    assert not cargo.failed((at, image), plan)
    assert cargo.failed((at[:2] + [at[1]] + at[2:], image), plan) == {"erases"}


def test_stored_is_the_models_word():
    plan = cargo.draw(1, 1)
    lines, image = cargo.fly(plan, "reference")
    k = next(i for i, s in enumerate(lines) if "st=done" in s)
    lines = lines[:k] + [lines[k].replace("stored=1", "stored=0")] + lines[k + 1:]
    assert cargo.failed((lines, image), plan) == {"stored"}
