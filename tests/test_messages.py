"""What a failed check tells the participant: lamps by name, the times of the presses, early or late."""
import re

import corridor
import pytest


def reasons(level, mut, check, seed=1):
    failed, metrics = corridor.run_one((seed, level, mut, None))
    assert check in failed
    return " | ".join(metrics["_reasons"][check])


def test_a_phase_is_named_like_in_the_statement():
    text = reasons(1, "no_all_red", "phase-order")
    assert re.search(r"yellow was followed by (MAIN|CROSS) green, limit: all red next", text), text
    assert set(corridor.CLASS_WORDS) == {corridor.vehicle_class(m) for m in range(256)}


def test_the_pedestrian_message_has_the_presses_and_the_walks():
    text = reasons(1, "walk_without_request", "pedestrian")
    found = re.search(r"(\d+) walks for (\d+) presses, limit one walk per press; pressed at ([\d., ]+) s; "
                      r"walks began at ([\d., ]+)", text)
    assert found, text
    walks, presses = int(found[1]), int(found[2])
    assert walks > presses == len(found[3].split(", "))
    assert len(re.findall(r"\d+\.\d{3}", found[4])) == min(walks, 10)
    assert corridor.seconds_list([]) == "none"


@pytest.mark.parametrize("pos,cycle,words", [(7.2, 8000, "7.2 ms late"), (7992.5, 8000, "7.5 ms early")])
def test_a_start_off_the_grid_is_early_or_late(pos, cycle, words):
    assert corridor.off_grid(pos, cycle) == words


def test_the_grid_checks_say_the_side():
    assert re.search(r"MAIN green started \d+\.\d ms (early|late) for its offset in corridor time, limit 5 ms either way",
                     reasons(2, "drift_not_corrected", "corridor-offset"))


def _edges(plant, node):
    prev, out = corridor.ALL_RED, []
    for t, mask in plant.lamp_logs[node]:
        changed = mask ^ prev
        for bit, name in enumerate(corridor.LAMP_ORDER):
            if changed >> bit & 1:
                out.append((t, name, (mask >> bit) & 1))
        prev = mask
    return out


def _masks(edges):
    prev, out, i = corridor.ALL_RED, [], 0
    edges = sorted(edges, key=lambda e: (e[0], corridor.LAMP_ORDER.index(e[1])))
    while i < len(edges):
        t, mask = edges[i][0], prev
        while i < len(edges) and edges[i][0] == t:
            _, name, level = edges[i]
            bit = 1 << corridor.LAMP_ORDER.index(name)
            mask = mask | bit if level else mask & ~bit
            i += 1
        if mask != prev:
            out.append((t, mask))
            prev = mask
    return out


def _walk_text(tmp_path, edit):
    plant = corridor.Plant(1, level=1).run()
    cycle = plant.d["base"]["cycle"]
    edit(plant, cycle)
    folder = tmp_path / "run"
    corridor.write_logs(plant, folder)
    failed, metrics = corridor.evaluate(corridor.LogRun(folder, 1, 1))
    return failed, metrics


def test_a_walk_that_started_late_is_named_with_its_delay(tmp_path):
    def edit(plant, cycle):
        delta = (cycle + 55) * 1000
        edges = _edges(plant, 0)
        plant.lamp_logs[0] = _masks([
            (t + delta if name.startswith("PED") and t >= 32_900_000 and t > 0 else t, name, lv)
            for t, name, lv in edges])
    failed, metrics = _walk_text(tmp_path, edit)
    cycle = corridor.draw(1, 1)["base"]["cycle"]
    assert "pedestrian" in failed
    assert f"controller 0: no walk for the press at 32.916 s, limit one within {cycle} ms; " \
           f"the first one left for it began {cycle + 99} ms after the press" in " | ".join(metrics["_reasons"]["pedestrian"])


def test_a_press_with_no_walk_after_it_says_so(tmp_path):
    def edit(plant, cycle):
        first_cross = next(t for t, _, m in corridor.events_to_intervals(plant.lamp_logs[0], plant.end_us)
                           if m & corridor.CROSS_G and t < 7_000_000)
        edges = [e for e in _edges(plant, 0)
                 if not (e[1].startswith("PED") and e[0] >= 32_900_000 and e[0] > 0)]
        edges += [(first_cross + 50_000, "PED_R", 0), (first_cross + 50_000, "PED_G", 1),
                  (first_cross + 800_000, "PED_G", 0), (first_cross + 800_000, "PED_R", 1)]
        plant.lamp_logs[0] = _masks(edges)
    failed, metrics = _walk_text(tmp_path, edit)
    assert "pedestrian" in failed
    cycle = corridor.draw(1, 1)["base"]["cycle"]
    text = " | ".join(metrics["_reasons"]["pedestrian"])
    assert f"controller 0: no walk for the press at 32.916 s, limit one within {cycle} ms" in text
    assert "left for it" not in text


def test_a_cycle_of_two_plan_cycles_names_the_skipped_main_green(tmp_path):
    def edit(plant, cycle):
        edges = _edges(plant, 0)
        greens = corridor.main_green_intervals(corridor.events_to_intervals(plant.lamp_logs[0], plant.end_us))
        start, following = greens[3][0], greens[4][0]
        plant.lamp_logs[0] = _masks([e for e in edges if not (start <= e[0] < following)])
    failed, metrics = _walk_text(tmp_path, edit)
    cycle = corridor.draw(1, 1)["base"]["cycle"]
    assert "cycle-split" in failed
    text = " | ".join(metrics["_reasons"]["cycle-split"])
    assert re.search(rf"cycle lasted \d+\.\d ms, limit {cycle} \+/- 20 ms \(2 cycles: one MAIN green was skipped\)", text), text
