"""Tests of the line counting behind the task size."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import task_size  # noqa: E402

DIFF = """\
diff --git a/src/a.c b/src/a.c
index 1..2 100644
--- a/src/a.c
+++ b/src/a.c
@@ -1,3 +1,4 @@
 same
-old
+new
+
+--counter;
diff --git a/tests/t.c b/tests/t.c
--- a/tests/t.c
+++ b/tests/t.c
@@ -1 +1 @@
-x
+y
diff --git a/tests/sample.c b/tests/sample.c
deleted file mode 100644
--- a/tests/sample.c
+++ /dev/null
@@ -1,2 +0,0 @@
-one
-two
"""


def test_blank_lines_headers_and_starter_only_files_are_not_counted():
    count = task_size.parse_diff(DIFF)
    assert count["added"] == 3 and count["removed"] == 2
    assert count["changed"] == 5 and count["files"] == 2


def test_task_lines_leave_out_the_tests():
    assert task_size.parse_diff(DIFF)["task_lines"] == 3
