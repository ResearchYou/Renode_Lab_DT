import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import batch_runner  # noqa: E402
import seed_pair  # noqa: E402


def test_parse_jobs_and_needed_flights(tmp_path):
    jobs_file = tmp_path / "jobs.txt"
    jobs_file.write_text(
        "# comment\n\n"
        "E ref-s1 ref 1\n"
        "F fam-s2 fam 2\n"
        "E ref-s3 ref 3\n"
    )
    jobs = batch_runner.parse_jobs(jobs_file)
    assert jobs == [("E", "ref-s1", "ref", 1), ("F", "fam-s2", "fam", 2),
                    ("E", "ref-s3", "ref", 3)]
    flights = batch_runner.needed_flights(jobs)
    assert flights[0] == ("ref", 1)
    assert flights[1] == ("ref", seed_pair.second_seed(1))
    assert ("fam", 2) in flights
    # The pair for 3 reuses seed 4 already flown for seed 3's pair and vice versa.
    assert len(flights) == len(set(flights))


def test_bad_job_line_is_reported(tmp_path):
    jobs_file = tmp_path / "jobs.txt"
    jobs_file.write_text("X bad fw 1\n")
    try:
        batch_runner.parse_jobs(jobs_file)
    except ValueError as exc:
        assert "bad job line" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_main_runs_pair_and_single_flights(tmp_path, monkeypatch):
    jobs_file = tmp_path / "jobs.txt"
    jobs_file.write_text("E e1 fw 301\nF f1 fw 301\n")
    calls = []
    monkeypatch.setattr(batch_runner, "OUT", tmp_path / "out")
    monkeypatch.setattr(batch_runner, "prepare_firmware", lambda fw: None)
    monkeypatch.setattr(batch_runner, "prepare_flight",
                        lambda fw, seed: calls.append(("flight", fw, seed)) or None)
    monkeypatch.setattr(batch_runner, "validate_eval",
                        lambda label, fw, seed: calls.append(("eval", label, fw, seed)) or 0)
    monkeypatch.setattr(batch_runner, "validate_flight",
                        lambda label, fw, seed: calls.append(("single", label, fw, seed)) or 0)
    assert batch_runner.main([str(jobs_file)]) == 0
    second = seed_pair.second_seed(301)
    assert calls == [
        ("flight", "fw", 301),
        ("flight", "fw", second),
        ("eval", "e1", "fw", 301),
        ("single", "f1", "fw", 301),
    ]
