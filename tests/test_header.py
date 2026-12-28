from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SC_H = [
    "SC_DUTY_MAX", "sc_cmd", "number", "rpm", "sc_bridge", "sc_bridge_off", "sc_hall",
    "sc_on_hall", "sc_currents", "sc_command", "sc_time_us", "sc_on_overcurrent",
    "sc_overcurrent", "sc_app",
]
SC_PURE_H = ["sc_pi", "integ", "sc_commutate", "sc_rpm", "sc_pi_step", "sc_limit_step",
             "sc_stalled"]


def test_headers_hold_section_7_names():
    sc = (ROOT / "firmware/include/sc.h").read_text()
    pure = (ROOT / "firmware/include/sc_pure.h").read_text()
    for name in SC_H:
        assert name in sc, name
    for name in SC_PURE_H:
        assert name in pure, name


def test_headers_match_spec_block():
    spec_path = Path.home() / "Renode_Lab_DT-factory/factory/plans/steadycut/SPEC.md"
    if not spec_path.exists():
        return
    spec = spec_path.read_text()
    a = spec.index("/* sc.h: given */")
    b = spec.index("/* sc_pure.h: the student's functions */")
    c = spec.index("```", b)
    sc_spec = spec[a:b]
    pure_spec = spec[b:c]
    sc = (ROOT / "firmware/include/sc.h").read_text()
    pure = (ROOT / "firmware/include/sc_pure.h").read_text()
    for name in SC_H:
        assert name in sc_spec and name in sc, name
    for name in SC_PURE_H:
        assert name in pure_spec and name in pure, name