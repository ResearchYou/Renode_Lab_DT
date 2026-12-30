"""Designs written by the reviewer from the rules alone, not by varying the reference's policy.

`Policy` moves the reference's own constants; these three lay the data out differently or write
at moments of their own. A check that refuses one of them grades the reference's habits. Run as a
program with a number of seeds for the wide count in SPEC.md: `python test_designs.py 300`.
"""
import collections
import sys
from concurrent.futures import ProcessPoolExecutor

import pytest

import cargo

OWN_PAGE = 200  # a page number no request can name: at level 1 and 2 they end at 95


class SkipZero(cargo.Fw):
    """Page 0 of a sector carries the bad mark: keep data out of it."""

    def take(self):
        super().take()
        self.next = 1


class HeadPage(cargo.Fw):
    """Page 0 of a sector holds a header of the design's own."""

    def take(self):
        super().take()
        self.c.program(self.open * cargo.SPS, cargo.pack(OWN_PAGE, self.seq, bytes(cargo.DATA)))
        self.next = 1


class Scrub(cargo.Fw):
    """Writes every page that needed a correction at mount anew, with the next request."""

    def mount(self):
        super().mount()
        self.todo = [page for page, at in self.loc.items() if cargo.check(self.c.a[at])[4]]

    def write(self, lpn, data):
        for page in [page for page in self.todo if page != lpn]:
            super().write(page, cargo.check(self.c.read(self.loc[page]))[3])
        self.todo = []
        return super().write(lpn, data)


DESIGNS = {cls.__name__: cls for cls in (cargo.Fw, SkipZero, HeadPage, Scrub)}


def policies(level):
    resume = {"resume_tail": True, **({"reserve": 5} if level == 2 else {})}
    return [{}, {"rewrite_corrected": True}, resume, {"alloc": "last", "rewrite_corrected": True}]


def fly(job):
    name, pol, level, seed = job
    plan, before = cargo.draw(level, seed), cargo.Fw
    cargo.Fw = DESIGNS[name]
    try:
        lines, image = cargo.fly(plan, cargo.Policy(**pol))
    finally:
        cargo.Fw = before
    failed = tuple(k for k, bad in cargo.evaluate(lines, image, plan).items() if bad)
    return (level, name, str(pol)), failed, sum(" ERASE " in line for line in lines)


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("name", [n for n in DESIGNS if n != "Fw"])
def test_another_layout_passes(name, level):
    for pol in policies(level):
        for seed in range(1, 6):
            assert fly((name, pol, level, seed))[1] == (), (pol, seed)


if __name__ == "__main__":
    jobs = [(name, pol, level, seed) for level in (1, 2) for name in DESIGNS for pol in policies(level)
            for seed in range(1, int(sys.argv[1]) + 1)]
    seen, most = collections.defaultdict(collections.Counter), collections.Counter()
    with ProcessPoolExecutor(2) as pool:
        for key, failed, erases in pool.map(fly, jobs, chunksize=8):
            seen[key].update(failed or ["pass"])
            most[key] = max(most[key], erases)
    for key in seen:
        print(*key, dict(seen[key]), "erases at most", most[key])
