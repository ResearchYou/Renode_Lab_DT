"""proof_l1 passes the host reference's logs and fails a run that lost a walk."""
import corridor
import proof_l1


def _run(tmp_path, seed=1):
    run = tmp_path / f"l1-s{seed}"
    plant = corridor.Plant(seed, level=1).run()
    corridor.write_logs(plant, run)
    for i in range(4):
        edges = corridor.button_edges(plant.d, i, plant.end_us)
        (run / f"console{i}.log").write_text(
            "".join(f"UV BTN lv={lv} ms={t // 1000} cyc={t * 168 % 2**32}\n" for t, lv in edges))
    return run


def test_host_logs_pass_and_every_press_and_edge_is_counted(tmp_path, capsys):
    assert proof_l1.main([str(_run(tmp_path))]) == 0
    out = capsys.readouterr().out
    served, drawn = out.split("presses served=")[1].split("\n")[0].split(" drawn=")
    assert served == drawn != "0"
    assert "smallest gap between two interrupts us: c3=1000.0 c0..c2=1000.0" in out


def test_a_lamp_log_without_walks_fails(tmp_path, capsys):
    run = _run(tmp_path)
    path = run / "lamps0.log"
    path.write_text("".join(x + "\n" for x in path.read_text().splitlines() if "PED_G" not in x or x.startswith("0 ")))
    assert proof_l1.main([str(run)]) == 1
    assert "pedestrian         passed=0 failed=1" in capsys.readouterr().out
