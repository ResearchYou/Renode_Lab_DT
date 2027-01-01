"""slice_steps.py: the step of accepted runs that the kit's rule for late loops must stay clear of."""
import importlib.util
import json
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "slice_steps.py"
spec = importlib.util.spec_from_file_location("slice_steps", BIN)
steps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(steps)


def run(folder, name, slices, open_cpu, **extra):
    (folder / name).mkdir()
    doc = {"run": {"renode_slice_cpu": slices, "renode_open_cpu": open_cpu, **extra}}
    (folder / name / "results.json").write_text(json.dumps(doc))


def test_a_flat_run_has_no_step_and_a_plan_with_a_dear_half_is_named(tmp_path, capsys):
    run(tmp_path, "flat", [5.0, 0.6, 0.6, 0.6], 0.6)
    run(tmp_path, "stopped", [5.0, 0.6, 0.6, 0.6], 44.0, ended_early_by="firmware")
    assert steps.main([str(tmp_path)]) == 0
    assert "1 finished runs, largest step 0.00" in capsys.readouterr().out
    run(tmp_path, "half", [5.0, 1.0, 1.0, 4.0, 4.0], 4.0)
    assert steps.main([str(tmp_path)]) == 1
    assert capsys.readouterr().out.startswith(" 4.00  ")


def test_old_results_are_not_taken_for_an_answer(tmp_path):
    (tmp_path / "results.json").write_text('{"run": {}}')
    assert steps.main([str(tmp_path)]) == 2
