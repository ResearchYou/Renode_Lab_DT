"""proof_twin finds the host model's own logs equal to the plan, and a moved edge unequal."""
import corridor
import proof_twin


def _run(tmp_path):
    run = tmp_path / "l2-s2"
    corridor.write_logs(corridor.Plant(2, level=2).run(), run)
    for i, node in enumerate(corridor.draw(2)["nodes"]):
        (run / f"console{i}.log").write_text(f"SMOKE CFG magic=55564346 width_mm={node['width_mm']} id={i}\n")
    return run


def test_host_logs_are_equal(tmp_path, capsys):
    proof_twin.main([str(_run(tmp_path))])
    out = capsys.readouterr().out
    assert "DIFF" not in out and "widths_and_ids equal=4/4 end_markers=10/10" in out
    assert "L2 corridor-offset    failed=0 passed=1 void=0" in out


def test_a_late_edge_is_reported_with_its_size(tmp_path, capsys):
    run = _run(tmp_path)
    path = run / "io1.log"
    line = next(x for x in path.read_text().splitlines() if " BTN " in x)
    t = int(line.split()[0])
    path.write_text(path.read_text().replace(line + "\n", f"{t + 300} BTN {line.split()[2]}\n", 1))
    proof_twin.main([str(run)])
    assert "edges c1" in (out := capsys.readouterr().out) and "max=300" in out
