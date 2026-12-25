"""The binary pages: what goes in comes out, and a damaged page is refused."""
import pytest

import plan_page
from trusted.model import cg_plan as p


@pytest.mark.parametrize("level", (1, 2))
def test_client_pages_round_trip(level):
    plan = p.draw(7, level)
    for client in p.CLIENTS:
        back = plan_page.parse(plan_page.client_page(plan, client))
        assert (back["seed"], back["level"], back["end_ms"]) == (7, level, plan.end_ms)
        assert back["mac"] == p.MAC[client] and back["ip"] == p.IP[client] and back["server"] == p.IP["gw"]
        assert len(back["ops"]) == len(plan.ops[client])
        for got, op in zip(back["ops"], plan.ops[client]):
            for key in ("t_ms", "think_ms", "op", "event", "data", "pause_ms", "nresp", "timeout_ms", "hold_ms"):
                assert got[key] == getattr(op, key), key
            assert got["cuts"] == op.cuts and got["n"] == (op.adus[0].n if op.adus else 0)


@pytest.mark.parametrize("level", (1, 2))
def test_device_pages_round_trip(level):
    plan = p.draw(7, level)
    for device, unit in (("fridge", plan.unit_a), ("rack", plan.unit_b)):
        back = plan_page.parse(plan_page.device_page(plan, device))
        rules = [r for r in plan.rules if r.unit in (0, unit)]
        assert back["unit"] == unit and back["coil_base"] == plan.coil_base
        assert back["hold_base"] == plan.hold_base[unit] and len(back["rules"]) == len(rules) <= 1024
        for got, r in zip(back["rules"], rules):
            assert (got["n"], got["unit"], got["action"], got["delay_ms"], got["cuts"], got["param"]) == (
                r.n, r.unit, r.action, r.delay_ms, r.cuts, r.param)


def test_damaged_pages_are_refused():
    page = bytearray(plan_page.client_page(p.draw(1, 1), "scada"))
    for at in (0, 4, len(page) - 1):
        bad = bytearray(page)
        bad[at] ^= 1
        with pytest.raises(ValueError):
            plan_page.parse(bytes(bad))
