"""The trusted nodes read their plan from a binary page: one build serves every seed, and a node that
does not like its page stops."""

import struct

import pytest

import plan_page
from cs_plan import draw
from hostnode import build_node, run_node, run_page


@pytest.mark.parametrize("node", ["bus", "radio"])
def test_one_build_of_a_node_serves_every_seed(node, tmp_path):
    exe = build_node(node, tmp_path)
    for seed in (1, 6):
        log = run_node(node, draw(seed, 2), [], tmp_path)
        assert f"BOOT node={node} seed={seed} level=2" in log[0]
    assert build_node(node, tmp_path) == exe
    assert [p.name for p in tmp_path.glob("*.exe")] == [exe.name]


def spoiled(page, at):
    return page[:at] + bytes([page[at] ^ 1]) + page[at + 1:]


@pytest.mark.parametrize("node, page", [("bus", plan_page.bus_page), ("radio", plan_page.radio_page)])
@pytest.mark.parametrize("what", ["magic", "version", "node", "length", "crc", "payload", "zeros", "other"])
def test_a_node_that_does_not_like_its_page_prints_planerr_and_stops(node, page, what, tmp_path):
    good = page(draw(1, 2))
    offset = {"magic": 0, "version": 4, "node": 8, "length": 12, "crc": 16, "payload": 24}
    other = plan_page.radio_page if node == "bus" else plan_page.bus_page
    bad = bytes(len(good)) if what == "zeros" else other(draw(1, 2)) if what == "other" else \
        spoiled(good, offset[what])
    assert run_page(node, bad, [], tmp_path) == [f"10 PLANERR node={node}"]


def test_the_pages_have_the_size_of_the_structs():
    plan = draw(1, 2)
    head = struct.calcsize("<5I")
    assert len(plan_page.bus_page(plan)) == head + 16 * 4
    assert len(plan_page.radio_page(plan)) == head + 4 * 4 + plan_page.CMD_MAX * 48
