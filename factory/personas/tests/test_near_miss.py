import near_miss

GREEN = "Minimum green: seed 5, controller 2: a green lasted 999.6 ms, limit at least 1000 ms (at 44.0 s)"
WAVE = "The green wave: seed 103535022, all four: the band starts 0.2 ms after the platoon, limit 0 ms (at 18.4 s)"
FAR = "Preemption: seed 7, controller 1: the green came 3258 ms after PREEMPT, limit 2500 ms (at 22.2 s)"


def test_a_value_is_compared_with_the_limit_behind_it():
    assert [v[:2] for v in near_miss.near(GREEN, 0.02)] == [(999.6, 1000.0)]
    assert [v[:2] for v in near_miss.near(WAVE, 0.02)] == [(0.2, 0.0)]
    assert list(near_miss.near(FAR, 0.02)) == [] and [v[:2] for v in near_miss.near(FAR, 0.4)] == [(3258.0, 2500.0)]


def test_scan_reads_the_part_above_the_report_and_counts_failed_checks(tmp_path):
    for session, lines in (("x1-l1--ana", [GREEN]), ("x1-l1--dan", [GREEN, FAR])):
        folder = tmp_path / "lamps" / session
        folder.mkdir(parents=True)
        text = "".join(f"[FAIL] {line}\n" for line in lines)
        (folder / "r01.txt").write_text(f"[PASS] Builds\n{text}=== Report ===\n{text}")
    both = near_miss.scan(tmp_path, 0.02, only=False)
    assert [(row[0], row[1]) for row in both[("lamps", "Minimum green")]] == [("x1-l1--ana/r01", 1), ("x1-l1--dan/r01", 2)]
    assert [row[0] for row in near_miss.scan(tmp_path, 0.02, only=True)[("lamps", "Minimum green")]] == ["x1-l1--ana/r01"]
