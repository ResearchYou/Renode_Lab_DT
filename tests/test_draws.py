"""The red-team trees fail at the seeds of the Renode rows (docs/INSTRUCTOR.md, "Passing by luck")."""

from __future__ import annotations

import draws
import pytest
import twin


@pytest.mark.parametrize("tree", draws.TREES)
def test_a_red_team_tree_fails_at_the_fixed_seeds(tree):
    assert min(draws.failures(twin.ROOT / tree, range(1, 3))) >= 9
