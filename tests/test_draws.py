"""One generator per drawn value: a new draw changes no other one."""

import random

import cs_plan


def own(seed, name):
    return random.Random(f"carpatsat/{seed}/{name}")


def test_every_drawn_value_has_its_own_generator():
    plan = cs_plan.draw(7, 2)
    assert plan.rate0 == own(7, "rate0").uniform(8.0, 12.0)
    assert plan.half_life == own(7, "half_life").uniform(5.0, 7.0)
    r = own(7, "key")
    assert plan.key == bytes(r.randrange(256) for _ in range(16))
    assert plan.last_counter == own(7, "last_counter").randrange(0x10000, 0xF0000000)
    assert plan.last_seq == own(7, "last_seq").randrange(16330, 16381)
    for unit in ("eps", "orbit", "adcs"):
        assert plan.phases[f"{unit}_ms"] == own(7, f"phase_{unit}").randrange(0, 101), unit
    which = ["newer", "older"]
    own(7, "flip_order").shuffle(which)
    assert [f["which"] for f in plan.flips] == which
    assert [f["bit"] for f in plan.flips] == [own(7, f"flip_bit_{i}").randrange(32) for i in (1, 2)]
    command = {c.name: c.time_ms for c in plan.commands}
    event = {e.name: e.t_ms for e in plan.events}
    ecl2, sun2, ecl3 = event["eclipse_2"], event["sun_2"], event["eclipse_3"]
    for name, got, nominal in (("noop", command["noop"], 1500),
                               ("rate2", event["rate_script_2"], ecl2 + 500),
                               ("set_b", command["b_valid_noop"], ecl2 + 2000),
                               ("gap", event["adcs_gap"], sun2 + 6000),
                               ("cut1", command["cut1_cmd"], ecl2 + 10000),
                               ("cut2", command["cut2_cmd"], ecl3 + 5000)):
        assert got - nominal == own(7, f"jitter_{name}").randint(-500, 500), name
    # set A follows sun 1, which is drawn itself: its own draw moves it by 0.2 s only
    j = own(7, "jitter_set_a").randint(-500, 500)
    assert command["length_bad"] == plan.t0_ms + 100 + (j + 500) // 5


def test_one_more_drawn_value_leaves_all_others_as_they_were(monkeypatch):
    names = [name for name, _ in cs_plan.DRAWS]
    assert len(set(names)) == len(names) == 18
    before = cs_plan.draw(7, 2).json()
    monkeypatch.setattr(cs_plan, "DRAWS", [("new_value", lambda r: r.random()), *cs_plan.DRAWS])
    assert cs_plan.draw(7, 2).json() == before
