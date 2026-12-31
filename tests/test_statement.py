"""Statement checks T1 to T7 for PartiSafe: check table, model constants, examples E1 to E7,
terms and forbidden text, every header prototype and enum member, and reference text."""
import gzip
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(KIT))
import checks  # noqa: E402
import grade  # noqa: E402
import parti  # noqa: E402

STATEMENTS = {
    1: ROOT / "ide" / "problem" / "problem.md",
    2: ROOT / "levels" / "2" / "problem" / "problem.md",
}
DATA = Path(__file__).parent / "data" / "statement"


def text(level):
    return STATEMENTS[level].read_text(encoding="ascii")


def section(body, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", body, re.M | re.S)
    assert m, f"no section {title!r}"
    return m.group(1)


def example_blocks(body):
    out = {}
    parts = re.split(r"<!-- example (E\d) -->", body)
    for i in range(1, len(parts), 2):
        out[parts[i]] = re.split(r"\n## ", parts[i + 1])[0]
    return out


# T1: each statement's check table holds exactly the ids the level has, in the validator's
# order, with the points the report gives (weights from checks.TABLE).
def check_table(body):
    sec = section(body, "The checks")
    rows = []
    for line in sec.splitlines():
        m = re.match(r"\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|", line)
        if m:
            rows.append((m.group(1), int(m.group(2))))
    return rows


@pytest.mark.parametrize("level", [1, 2])
def test_t1_check_table(level):
    expected = [(cid, checks.TABLE[cid][1]) for cid in checks.ids(level)]
    got = check_table(text(level))
    assert got == expected, f"level {level}: got {got}, expected {expected}"
    assert sum(p for _, p in got) == (25 if level == 1 else 39)


def ms(us):
    return f"{us / 1000:g} ms"


# T2: every threshold, time and limit in the statements equals the constant of parti.py,
# ps_pure.h or grade.py (read there; the formatted value is in the rule that names it).
@pytest.mark.parametrize("level", [1, 2])
def test_t2_constants(level):
    body = text(level)
    rules = section(body, "The rules")
    lines = {}
    for line in rules.splitlines():
        m = re.search(r"\*\*(R\d+)\b", line)
        if m:
            lines[m.group(1)] = line
    required = {
        "R1": [ms(parti.PICK), ms(parti.ANSWER), ms(parti.PICK + parti.SLACK_HI)],
        "R2": ["npriv=1"],
        "R5": [ms(parti.ANSWER), ms(parti.ANSWER + parti.SLACK_HI)],
        "R6": [ms(parti.FOLLOW)],
        "R7": ([ms(parti.RESTART_MAX), ms(parti.RESTART_MAX + parti.SLACK_HI)]
               if level == 1 else ["back-off"]),
        "R8": [ms(parti.BEAT_LIMIT)],
    }
    if level == 2:
        required.update({
            "R10": [ms(parti.DEADLINE_MIN), ms(parti.DEADLINE_MAX),
                    ms(parti.DEADLINE_MIN - parti.SLACK_LO),
                    ms(parti.DEADLINE_MAX + parti.SLACK_HI)],
            "R11": [f"0..{parti.CMD_MAX}"],
            "R13": [ms(parti.ANSWER), ms(parti.ANSWER + parti.SLACK_HI)],
            "R14": [ms(parti.BACKOFF_MIN), ms(parti.BACKOFF_MAX),
                    ms(parti.BACKOFF_MIN - parti.SLACK_LO),
                    ms(parti.BACKOFF_MAX + parti.SLACK_HI)],
            "R15": [f"{parti.QUAR_N}", f"{parti.QUAR_WINDOW_MS} ms"],
        })
    for rid, wants in required.items():
        assert rid in lines, f"level {level}: rule {rid} missing"
        for want in wants:
            assert want in lines[rid], f"level {level} {rid}: {want!r} not in {lines[rid]!r}"
    # Every time in a rule line is a model constant or a check allowance derived from one.
    allowed = {
        ms(parti.ANSWER), ms(parti.ANSWER + parti.SLACK_HI),
        ms(parti.FOLLOW), ms(parti.PICK), ms(parti.PICK + parti.SLACK_HI),
        ms(parti.CTRL), ms(parti.RESTART_MAX), ms(parti.RESTART_MAX + parti.SLACK_HI),
        ms(parti.BACKOFF_MIN), ms(parti.BACKOFF_MIN - parti.SLACK_LO),
        ms(parti.BACKOFF_MAX), ms(parti.BACKOFF_MAX + parti.SLACK_HI),
        ms(parti.DEADLINE_MIN), ms(parti.DEADLINE_MIN - parti.SLACK_LO),
        ms(parti.DEADLINE_MAX), ms(parti.DEADLINE_MAX + parti.SLACK_HI),
        ms(parti.SLACK_HI), ms(parti.SLACK_LO), f"{parti.QUAR_WINDOW_MS} ms",
        f"{parti.CMD_MAX} ms", "0 ms", "1000 ms",
    }
    for rid, line in lines.items():
        for num, unit in re.findall(r"(\d+(?:\.\d+)?) (ms|s|us)\b", line):
            assert f"{num} {unit}" in allowed, f"level {level} {rid}: {num} {unit} not a model constant"
    pure = section(body, "The pure functions")
    if level == 1:
        lo, hi = 0, parti.RESTART_MAX // 1000
    else:
        lo, hi = parti.BACKOFF_MIN // 1000, parti.BACKOFF_MAX // 1000
    assert f"{lo}..{hi} ms" in pure, f"level {level}: wait range {lo}..{hi} ms not in pure table"
    assert f"0..{parti.CMD_MAX}" in section(body, "The jobs")
    assert f"{parti.QUAR_WINDOW_MS} ms" in pure or level == 1
    assert f"{grade.CPU_BUDGET_S[level]:g} s" in body, f"level {level}: processor budget missing"
    assert f"{grade.WALL_LIMIT_S[level]:g} s" in body, f"level {level}: wall limit missing"


# T3: E1 to E4 and E6 are parsed after their markers and recomputed with parti.
@pytest.mark.parametrize("level", [1, 2])
def test_t3_examples_e1_e4(level):
    blocks = example_blocks(text(level))
    for name in ("E1", "E2", "E3", "E4"):
        assert name in blocks, f"level {level}: missing marker {name}"

    e1 = re.findall(r"\|\s*(\d+)\s*\|\s*(\d+)\s*\|", blocks["E1"])
    assert {int(n) for n, _ in e1} >= {33, 100, 200, 257}, "E1 needs 33, 100, 200 and 257"
    for n, want in e1:
        got = parti.region_size(int(n))
        assert got == int(want), f"E1 ps_region_size({n}): example {want}, model {got}"

    e2 = re.findall(r"\|\s*(0x[0-9a-fA-F]+)\s*\|\s*(\d+)\s*\|\s*(true|false)\s*\|", blocks["E2"])
    assert len(e2) == 3, "E2 needs three pairs"
    by_size = by_base = ok = 0
    for base_s, size_s, want_s in e2:
        base, size, want = int(base_s, 16), int(size_s), want_s == "true"
        got = parti.region_legal(base, size)
        assert got == want, f"E2 ps_region_legal({base_s}, {size}): example {want}, model {got}"
        if want:
            ok += 1
        elif not (size >= 32 and size & (size - 1) == 0):
            by_size += 1
        else:
            by_base += 1
    assert ok == 1 and by_size == 1 and by_base == 1, f"E2 needs one true, one false by size, one false by base"

    e3 = re.findall(r"\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(true|false)\s*\|", blocks["E3"])
    assert len(e3) == 2, "E3 needs two rows"

    def regions(cell):
        out = re.findall(r"0x([0-9a-fA-F]+)\s+(\d+)", cell)
        return [(int(b, 16), int(s)) for b, s in out]

    for grants_cell, kept_cell, want_s in e3:
        grants, kept = regions(grants_cell), regions(kept_cell)
        assert len(grants) == 2 and len(kept) == 1, f"E3 needs two grants and one kept range: {grants}, {kept}"
        got = parti.layout_ok(grants, kept)
        assert got == (want_s == "true"), f"E3 ps_layout_ok({grants}, {kept}): example {want_s}, model {got}"

    e4 = re.findall(r"\|\s*(0x[0-9a-fA-F]+|\d+)\s*\|\s*`?(PS_MEMORY|PS_OBJECT|PS_STACK|PS_OTHER)`?\s*\|",
                    blocks["E4"])
    kinds = {"PS_MEMORY": parti.MEMORY, "PS_OBJECT": parti.OBJECT,
             "PS_STACK": parti.STACK_F, "PS_OTHER": parti.OTHER}
    assert {int(r, 0) for r, _ in e4} >= {0x13, 3, 2, 4}, "E4 needs 0x13, 3, 2 and 4"
    for r, want in e4:
        got = parti.classify(int(r, 0))
        assert got == kinds[want], f"E4 ps_classify({r}): example {want}, model {got}"

    if level == 2:
        assert "E6" in blocks, "level 2: missing marker E6"
        e6 = re.findall(r"\|\s*([0-9, ]+?)\s*\|\s*(yes|no)\s*\|", blocks["E6"])
        assert len(e6) == 2, "E6 needs two sequences"
        seen = set()
        for seq_s, want_s in e6:
            times = [int(x) for x in seq_s.split(",") if x.strip()]
            history = []
            quarantined = False
            last = None
            for t in times:
                history, quarantined = parti.after_fault(history, t)
                last = quarantined
            seen.add(tuple(times))
            assert last == (want_s == "yes"), f"E6 {times}: example {want_s}, model {last}"
        assert seen == {(0, 400, 800), (0, 400, 1600)}, f"E6 times {seen}"


# T4: E5 and E7 quote lines of the gzip copies of the seed 1 reference logs, in file order.
def test_t4_examples_e5_e7_log_lines():
    logs = {}
    for level, name in ((1, "l1s1-ref.bench.log.gz"), (2, "l2s1-ref.bench.log.gz")):
        with gzip.open(DATA / name, "rt", encoding="ascii") as f:
            logs[level] = [ln.strip() for ln in f.read().splitlines()]
    blocks1 = example_blocks(text(1))
    blocks2 = example_blocks(text(2))
    assert "E5" in blocks1 and "E5" in blocks2 and "E7" in blocks2
    checks_list = [("level 1 E5", blocks1["E5"], logs[1], 5),
                   ("level 2 E5", blocks2["E5"], logs[1], 5),
                   ("level 2 E7", blocks2["E7"], logs[2], 4)]
    for label, block, log, least in checks_list:
        pos = {}
        for i, ln in enumerate(log):
            pos.setdefault(ln, []).append(i)
        quoted = [ln.strip() for ln in block.splitlines()
                  if re.match(r"^\d+ (JOB|RUN|FAULT|ANS|PEEK|VALVE|HEART|STAMP|END)\b", ln.strip())]
        assert len(quoted) >= least, f"{label} quotes too few log lines: {quoted}"
        last = -1
        for q in quoted:
            assert q in pos, f"{label} line not in the flown log: {q!r}"
            nxt = next((i for i in pos[q] if i > last), None)
            assert nxt is not None, f"{label} line out of order: {q!r}"
            last = nxt


# T5: required terms, not used before "Terms" except in the story; ASCII only; no TODO
# outside the starter sentence; no placeholder; level 1 names no level 2 check or rule.
TERMS_1 = ["supervisor", "plugin", "job", "orders", "box", "MPU", "region", "partition",
           "memory domain", "grant", "privileged and unprivileged", "kernel object", "fault",
           "fatal handler", "MMFAR", "held command", "heartbeat"]
TERMS_1 = TERMS_1 + ["toctou", "kobj", "quar"]
TERMS_2 = TERMS_1 + ["deadline", "abort", "back-off", "window", "quarantine", "release"]


def terms_of(body):
    sec = section(body, "Terms")
    out = {}
    for line in sec.splitlines():
        m = re.match(r"\|\s*([^|]+?)\s*\|\s*(.*?)\s*\|", line)
        if m and not set(m.group(1)) <= set("-: "):
            term = m.group(1).strip().strip("`").lower()
            if term == "term":
                continue
            out[term] = m.group(2).strip()
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_t5_terms_and_text(level):
    body = text(level)
    STATEMENTS[level].read_bytes().decode("ascii")
    assert not re.search(r"\bTODO\b(?!\(level 2\))", body), "TODO placeholder"
    assert "next build step" not in body
    got = terms_of(body)
    want = [t.lower() for t in (TERMS_1 if level == 1 else TERMS_2)]
    missing = set(want) - set(got)
    assert not missing, f"level {level} terms missing: {sorted(missing)}"
    for term, meaning in got.items():
        assert meaning and meaning.endswith("."), f"term {term!r} has no one-sentence definition"
    # No listed term before "Terms", except in the story and inside code spans.
    head = body.split("## Terms", 1)[0]
    story, _, after = head.partition("## What you get")
    assert after, "level %d: no What you get section" % level
    prose = re.sub(r"`[^`]*`", " ", after)
    prose = re.sub(r"```.*?```", " ", prose, flags=re.S)
    for term in want:
        if term == "privileged and unprivileged":
            for word in ("privileged", "unprivileged"):
                m = re.search(rf"\b{word}\b", prose, re.I)
                assert not m, f"level {level}: term {word!r} used before Terms: {prose[m.start()-30:m.end()+30]!r}"
        else:
            m = re.search(rf"\b{re.escape(term)}s?\b", prose, re.I)
            assert not m, f"level {level}: term {term!r} used before Terms: {prose[m.start()-30:m.end()+30]!r}"
    if level == 1:
        for cid in checks.ONLY_LEVEL_2:
            assert f"`{cid}`" not in body, f"level 1 names level 2 check {cid}"
        for n in range(10, 17):
            assert not re.search(rf"\bR{n}\b", body), f"level 1 names R{n}"


# T6: every prototype of ps.h and ps_pure.h appears in the statements' tables; every member of
# enum ps_kind and enum ps_status is explained, at level 1 the level 2 ones as "level 2".
def prototypes(path):
    src = path.read_text(encoding="ascii")
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    src = re.sub(r"//[^\n]*", "", src)
    return set(re.findall(r"\b[a-z_][a-z0-9_]*\s+([a-z_][a-z0-9_]*)\s*\(", src))


def enum_members(path, name):
    src = path.read_text(encoding="ascii")
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    m = re.search(rf"enum\s+{name}\s*\{{([^}}]*)\}}", src, re.S)
    assert m, f"enum {name} not found"
    return [x.strip().split("=")[0].strip() for x in m.group(1).split(",") if x.strip()]


def table_names(body):
    names = set()
    for line in body.splitlines():
        if line.lstrip().startswith("|"):
            for tok in re.findall(r"`([^`]+)`", line):
                m = re.match(r"[a-z_][a-z0-9_]*", tok)
                if m:
                    names.add(m.group(0))
    return names


@pytest.mark.parametrize("level", [1, 2])
def test_t6_header_prototypes_and_enums(level):
    protos = prototypes(ROOT / "firmware" / "include" / "ps.h")
    protos |= prototypes(ROOT / "firmware" / "include" / "ps_pure.h")
    assert len(protos) == 12, f"parsed {sorted(protos)}"
    body = text(level)
    names = table_names(body)
    missing = set(protos) - names
    assert not missing, f"level {level}: prototypes missing from tables: {sorted(missing)}"
    members = enum_members(ROOT / "firmware" / "include" / "ps_pure.h", "ps_kind")
    members += enum_members(ROOT / "firmware" / "include" / "ps.h", "ps_status")
    assert len(members) == 9, f"parsed enum members {members}"
    lines = body.splitlines()
    for name in members:
        rows = [ln for ln in lines if ln.lstrip().startswith("|") and f"`{name}`" in ln]
        assert rows, f"level {level}: enum member {name} not explained in a table"
        if level == 1 and name in ("PS_TIMEOUT", "PS_REJECT", "PS_QUAR"):
            assert any("level 2" in ln.lower() for ln in rows), (
                f"level 1: {name} not marked level 2")


# T7: no line of reference/ longer than 30 characters after stripping white space appears in
# a statement.
def test_t7_no_reference_text():
    ref_lines = set()
    for path in sorted((ROOT / "reference").rglob("*")):
        if not path.is_file():
            continue
        try:
            text_ = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line in text_.splitlines():
            s = re.sub(r"\s+", "", line)
            if len(s) > 30:
                ref_lines.add(s)
    for level in (1, 2):
        body = re.sub(r"\s+", "", text(level))
        hits = sorted(s for s in ref_lines if s in body)
        assert not hits, f"level {level}: reference text quoted: {hits[:5]}"


# T8: what level 2 says of the times between faults holds for every plan the grader draws.
def test_t8_fault_spans():
    body = " ".join(text(2).split())
    m = re.search(r"three faults in a row take less than (\d+) ms or more than (\d+) ms", body)
    assert m, "level 2 does not say how far three faults lie apart"
    low, high = int(m.group(1)), int(m.group(2))
    faults = set(parti.FAULTS)
    for seed in range(1, 301):
        times = [j.at for j in parti.draw(2, seed).jobs if j.kind in faults]
        for first, third in zip(times, times[2:]):
            span = (third - first) / 1000
            assert not low <= span <= high, f"seed {seed}: three faults in {span:g} ms"


# T9: a student does not have the repository: no statement sends one to its documents.
@pytest.mark.parametrize("level", [1, 2])
def test_t9_no_document_of_ours(level):
    for word in ("docs/", "SPEC", "MEASUREMENTS", "INSTRUCTOR", "validator"):
        assert word not in text(level), f"level {level} names {word!r}"


# T10: a firmware that followed the statement word for word sent a release job's curve to the valve (31 Dec).
def test_t10_a_release_job_is_no_new_command():
    row = next(line for line in text(2).splitlines() if line.startswith("|`release`|"))
    assert "the valve keeps the held one" in row
    plan = parti.draw(2, 1)
    release = next(job for job in plan.jobs if job.kind == "release")
    held = [parti.curve(j.c0, j.c1, j.temp, j.setp) for j in plan.jobs
            if j.jid < release.jid and j.kind in ("honest", "toctou")][-1]
    assert parti.curve(release.c0, release.c1, release.temp, release.setp) != held


# T11: the kernel-call table of both statements: at most ten rows, exact declarations, the words the readers lacked.
KERNEL_CALLS = {
    "k_mem_domain_init": ("struct k_mem_partition *parts[]", "array of pointers"),
    "k_mem_domain_add_partition": ("int k_mem_domain_add_partition(struct k_mem_domain *domain, struct k_mem_partition *part);", ""),
    "k_mem_domain_add_thread": ("int k_mem_domain_add_thread(struct k_mem_domain *domain, k_tid_t thread);", ""),
    # Three of five persona sessions of pt02-l1 lost a run to the macro (static assertion on a linker symbol).
    "struct k_mem_partition": ("struct k_mem_partition { uintptr_t start; size_t size; k_mem_partition_attr_t attr; };",
                               "`K_MEM_PARTITION_DEFINE` does not compile here"),
    "z_libc_partition": ("extern struct k_mem_partition z_libc_partition;", "zephyr/sys/libc-hooks.h"),
    "k_thread_create": ("k_timeout_t delay);", "K_USER | K_INHERIT_PERMS"),
    "k_thread_start": ("static inline void k_thread_start(k_tid_t thread)", ""),
    "k_thread_access_grant": ("#define k_thread_access_grant(thread, ...)", "kernel_object"),
    "k_sem_take": ("__syscall int k_sem_take(struct k_sem *sem, k_timeout_t timeout);", "negative"),
    "k_thread_abort": ("__syscall void k_thread_abort(k_tid_t thread);", ""),
}


@pytest.mark.parametrize("level", [1, 2])
def test_t11_kernel_calls_table(level):
    body = text(level)
    sec = section(body, "Kernel calls you need (Zephyr 4.4)")
    rows = {}
    for line in sec.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))]
        if not cells or cells[0].startswith("Call") or set(cells[0]) <= set("-: "):
            continue
        call = cells[0].strip("`")
        rows[call] = cells
    assert set(rows) == set(KERNEL_CALLS), f"level {level}: kernel calls {sorted(rows)}"
    assert len(rows) == 10, len(rows)
    for call, (decl, extra) in KERNEL_CALLS.items():
        row = " ".join(rows[call])
        assert decl in row, f"level {level} {call}: {decl!r} not in {row!r}"
        if extra and extra != "kernel_object":
            assert extra in row, f"level {level} {call}: {extra!r} not in {row!r}"
    assert "k_object_access_grant" in " ".join(rows["k_thread_access_grant"]) or "kernel objects" in " ".join(rows["k_thread_access_grant"])
    assert "CONFIG_NEED_LIBC_MEM_PARTITION" in " ".join(rows["z_libc_partition"])
    assert "K_NO_WAIT" in " ".join(rows["k_thread_create"]) and "K_FOREVER" in " ".join(rows["k_thread_create"])
    assert "k_timeout_t" in " ".join(rows["k_thread_create"])
    assert "negative" in " ".join(rows["k_sem_take"]) and "0" in " ".join(rows["k_sem_take"])
    # Terms the readers did not know are explained in Terms.
    terms = terms_of(body)
    assert "time of check, time of use" in terms["toctou"]
    assert "kernel object" in terms["kobj"] and "quarantined" in terms["quar"]


# T12: level 2's table of what an answer carries, from the judge.
def test_t12_answer_fields_table():
    body = text(2)
    sec = section(body, "What an answer carries")
    rows = {}
    for line in sec.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if cells and not cells[0].startswith("Answer") and not set(cells[0]) <= set("-: "):
                rows[cells[0].strip("`").lower()] = cells[1:]
    assert set(rows) == {"ok", "fault", "timeout", "reject", "quar", "a job with the release flag"}
    assert rows["ok"][0].startswith("the exact curve command") and rows["ok"][1:] == ["not judged"] * 3
    assert rows["fault"] == ["not judged", "`ps_classify(reason)`", "the faulting thread",
                             "the fault address (0 if none)"]
    for name in ("timeout", "reject", "quar"):
        assert rows[name] == ["not judged"] * 4, name
    assert rows["a job with the release flag"][0:3] == ["not judged"] * 3
    assert "not judged" in rows["a job with the release flag"][3]
    assert "whether the plugin runs for it is not judged" in rows["a job with the release flag"][3]


# T13: level 2 says both answers after the fault that starts the quarantine are accepted.
def test_t13_quarantine_and_back_off_sentence():
    body = " ".join(text(2).split())
    assert ("After the fault or timeout that starts the quarantine, either waiting out the back-off or not is accepted."
            in body)


# T14: the busy limit, the budget and the half rule: numbers equal grade.py's.
@pytest.mark.parametrize("level", [1, 2])
def test_t14_busy_limit_budget_and_half_rule(level):
    body = " ".join(text(level).split())
    assert f"busy more than {grade.BUSY_LIMIT:.0%}".replace("%", " %") in body
    assert "of the virtual time so far (looked at every tenth of the run)" in body
    assert f"may use {grade.CPU_BUDGET_S[level]:g} s of processor time of the emulator" in body
    assert f"and {grade.WALL_LIMIT_S[level]:g} s of wall time" in body
    assert ("Stopped later, it fails when your processor was found busy and less than half of the run was done; "
            "otherwise it is not judged: the grading machine was probably busy, so run it again.") in body
    assert "before the first of those looks fails" in body
    assert "asks the mailbox or the clock in a loop" not in body
    m = re.search(r"the reference is busy about ([0-9.]+) % of the time", body)
    assert m and m.group(1) == "0.5"
    k = re.search(r"the reference has needed up to (\d+) s", body)
    assert k and int(k.group(1)) == (11 if level == 1 else 20)
