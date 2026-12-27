"""proof_l2 passes the host reference's level 2 logs and names the controller that lost its greens."""
import corridor
import proof_l2


def _run(tmp_path, seed=1, level=2):
    run = tmp_path / f"l2-s{seed}"
    plant = corridor.Plant(seed, level=level).run()
    corridor.write_logs(plant, run)
    for i in range(4):
        edges = corridor.button_edges(plant.d, i, plant.end_us)
        (run / f"console{i}.log").write_text(
            "".join(f"UV BTN lv={lv} ms={t // 1000} cyc={t * 168 % 2**32}\n" for t, lv in edges))
    return run


def test_host_logs_pass_per_controller(tmp_path, capsys):
    assert proof_l2.main([str(_run(tmp_path))]) == 0
    out = capsys.readouterr().out
    assert "| 1 | pass | - / - / - / - | - |" in out
    assert "seeds passed 1 of 1" in out


def test_a_controller_without_main_greens_is_the_one_named(tmp_path, capsys):
    run = _run(tmp_path)
    path = run / "lamps2.log"
    path.write_text("".join(x + "\n" for x in path.read_text().splitlines()
                            if "MAIN_G" not in x or x.startswith("0 ")))
    assert proof_l2.main([str(run)]) == 1
    row = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("| 1 |"))
    ctl = row.split("|")[3].split("/")
    assert "corridor-offset" in ctl[2] and ctl[0].strip() == ctl[1].strip() == ctl[3].strip() == "-"


def test_level_3_runs_are_judged_on_level_3s_checks(tmp_path, capsys):
    assert proof_l2.main(["--level", "3", str(_run(tmp_path, level=3))]) == 0
    out = capsys.readouterr().out
    assert "plan-change 1, preemption 1" in out
