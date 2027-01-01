"""The interface of sg.h: every function it marks as the participant's is defined in the stubs and
called by main.c, the smoke or a suite; no name D3, D6, D7 removed is left in firmware or smoke;
sg_pure.* includes no Zephyr header."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
H = ROOT / "firmware/include/sg.h"

PURE = {"sg_crc32_ieee", "sg_check_datagram", "sg_parser_feed", "sg_filter_seen",
        "sg_queue_push", "sg_queue_pop"}
TARGET = {"sg_start", "sg_serve"}
REMOVED = {"SG_QUEUE_DEPTH", "SG_RECV_WINDOW", "SG_BLOCK_SEND_US",
           "SG_CATCHUP_AGE", "SG_CATCHUP_NEWEST", "SG_CATCHUP_LIVE_US",
           "sg_loop_or_threads", "body_len", "why"}


def code(path):
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", Path(path).read_text(), flags=re.S)


def student_names():
    text = H.read_text()
    block = text[text.index("/* yours, pure"):text.index("#endif")]
    return set(re.findall(r"\b(sg_[a-z0-9_]+)\s*\(", re.sub(r"/\*.*?\*/", "", block, flags=re.S)))


def definitions(path):
    return set(re.findall(r"^(?:int|void|bool|uint32_t)\s+(sg_[a-z0-9_]+)\s*\([^;{]*\)\s*\{",
                          code(path), re.M))


def calls(path, name):
    """True when `name` is called in the file: not only declared or defined there."""
    src = code(path)
    src = re.sub(rf"^(?:int|void|bool|uint32_t)\s+{name}\s*\([^;{{]*\)\s*(?=\{{)", "", src,
                 flags=re.M)
    return re.search(rf"\b{name}\s*\(", src) is not None


def test_the_student_functions_are_the_eight():
    assert student_names() == PURE | TARGET


def test_every_one_is_defined_in_the_stubs():
    assert definitions(ROOT / "firmware/src/sg_pure.c") == PURE
    assert definitions(ROOT / "firmware/src/server.c") == TARGET


def test_every_one_is_called():
    callers = [ROOT / "firmware/src/main.c",
               *sorted((ROOT / "trusted/smoke/smoke").glob("*.c")),
               ROOT / "firmware/tests/test_pure.c",
               ROOT / "trusted/native/driver.c"]
    for name in PURE | TARGET:
        assert any(calls(p, name) for p in callers), name
    for name in PURE:
        assert calls(ROOT / "trusted/native/driver.c", name), name
    for name in TARGET:
        assert calls(ROOT / "firmware/src/main.c", name), name


def test_no_removed_name_is_left():
    files = [p for base in (ROOT / "firmware", ROOT / "trusted/smoke")
             for p in base.rglob("*") if p.is_file() and p.suffix in (".c", ".h", ".conf")]
    assert files
    for p in files:
        text = p.read_text()
        for name in REMOVED:
            if name == "why":
                found = re.search(r"\bwhy\b", re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S))
            else:
                found = re.search(rf"\b{name}\b", text)
            assert not found, f"{name} is still in {p.relative_to(ROOT)}"


def test_no_zephyr_header_in_the_pure_files():
    for p in (ROOT / "firmware/src/sg_pure.c", ROOT / "firmware/src/sg_pure.h",
              ROOT / "trusted/smoke/smoke/sg_pure.c"):
        text = p.read_text()
        assert "zephyr/" not in text and "#include <zephyr" not in text, p
    assert not re.search(r"\bARG_UNUSED\b", (ROOT / "firmware/src/sg_pure.c").read_text())


def test_sg_header_has_the_settled_interface():
    text = H.read_text()
    macros = dict(re.findall(r"^#define[ \t]+(SG_\w+)[ \t]+(\S+)(?:[ \t]*/\*.*)?$", text, re.M))
    assert set(macros) == {
        "SG_RECORD_LEN", "SG_DATA_LEN", "SG_MAGIC", "SG_VERSION", "SG_PORT_UDP", "SG_PORT_TCP",
        "SG_MAX_CLIENTS", "SG_QUEUE_MIN", "SG_QUEUE_MAX", "SG_LATENCY_US", "SG_SILENT_MIN_US",
        "SG_SILENT_MAX_US"}
    assert macros["SG_QUEUE_MIN"] == "16" and macros["SG_QUEUE_MAX"] == "64"
    assert macros["SG_LATENCY_US"] == "60000"
    for helper in ("sg_get_be16", "sg_get_be32", "sg_put_be16", "sg_put_be32"):
        assert re.search(rf"static inline \w+\s+{helper}\s*\(", text), helper
    assert "ALL ZERO BYTES IS THE EMPTY STATE" in text and "memset" in text
    frame = re.search(r"struct sg_frame\s*\{([^}]*)\};", text, re.S).group(1)
    assert re.findall(r"\b(\w+)\s*;", frame) == ["type", "mask"]
    assert "uint8_t type;" in frame and "uint8_t mask;" in frame
    assert not re.search(r"sg_check_datagram\([^)]*why", text)
    assert "bool sg_queue_push(struct sg_queue *q, const struct sg_record *r);" in text
    assert "void sg_serve(void);" in text
