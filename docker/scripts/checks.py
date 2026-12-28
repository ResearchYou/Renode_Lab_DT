"""The checks of this lab, in one place.

The harness (exit code), the report and the panel beside the editor all read this list, so they
cannot disagree. Every check says what was expected and what was seen instead. The document that
results() makes has the format of the newer scenarios, "labkit.results/1".
"""
from datetime import datetime, timezone

SCENARIO = {"id": "rp2040-hello-world", "title": "RP2040 Hello World"}
PLATFORM = "RP2040 (Raspberry Pi Pico), simulated by Renode"
CYCLES = 5

PASS, FAIL, VOID = 0, 1, 3  # exit codes: 3 means that the run does not count


def _check(id_, title, passed, expected, detail="", *, hint="", required=True):
    return {"id": id_, "title": title, "passed": passed, "required": required, "expected": expected,
            "detail": "" if passed else detail, "hint": hint, "evidence": []}


def _count(n, noun):
    return f"{n} {noun}" + ("" if n == 1 else "s")


def _missing(line, uart):
    """Why a line is missing: nothing printed at all is another mistake than a wrong text."""
    if not uart.strip():
        return "The firmware printed nothing on the UART."
    last = uart.strip().splitlines()[-1][:160]
    return f'No line contains "{line}". The last line printed is: {last}'


def run_checks(uart, gpio_events, gpio_log_found, xref_rows):
    """The checks of a run that was built and simulated, in the order in which to mend them."""
    silent = "" if uart.strip() else "Look at stdio_init_all() and at the first printf in main()."
    checks = []
    for id_, title, line in (("boot", "The boot message is printed", "BOOT: RP2040 Digital Twin POC"),
                             ("uart-init", "The UART reports that it is ready", "UART initialized successfully")):
        checks.append(_check(id_, title, line in uart, f'a line with "{line}"', _missing(line, uart), hint=silent))
    checks.append(_check("led-cycle", "The first LED cycle is logged", "LED ON  - cycle 0" in uart,
                         'a line with "LED ON  - cycle 0" (two spaces after ON)', _missing("LED ON  - cycle 0", uart)))
    checks.append(_check("test-complete", "The firmware reports its end", "TEST COMPLETE" in uart,
                         'a line with "TEST COMPLETE" within 15 s of virtual time', _missing("TEST COMPLETE", uart)))

    # Shown, but not needed to pass: the harness never let these decide.
    ons = uart.count("LED ON")
    checks.append(_check("led-count", f"All {CYCLES} LED cycles are logged", ons == CYCLES,
                         f"{CYCLES} lines with LED ON", f"{_count(ons, 'line')} with LED ON", required=False))
    if gpio_log_found:
        wrong = next((r for r in xref_rows if not r["match"]), None)
        detail = "The firmware logged no LED change and the pin did not move."
        if wrong:
            detail = (f"Change {wrong['index'] + 1}: the firmware reported {wrong['uart_state']}, "
                      f"the pin was {wrong['gpio_state']}.")
        checks.append(_check("gpio-match", "The pin does what the log says", bool(xref_rows) and wrong is None,
                             "each logged LED change is also seen on GPIO 25", detail, required=False))
        checks.append(_check("gpio-count", "The LED pin changes with each cycle", len(gpio_events) == 2 * CYCLES,
                             f"{2 * CYCLES} changes of GPIO 25", f"{_count(len(gpio_events), 'change')} of GPIO 25",
                             required=False))
    return checks


def results(checks, *, build_log=None, void=None):
    """The document written to results.json. build_log: its lines, only if the build failed."""
    build = {"ok": build_log is None, "errors": [], "log_tail": []}
    if build_log is not None:
        marks = (": error:", ": fatal error:", "undefined reference to", "multiple definition of", "CMake Error")
        errors = [line for line in build_log if any(mark in line for mark in marks)]
        build.update(errors=errors[:10], log_tail=build_log[-80:])
        checks = [_check("build", "The firmware builds", False, "the firmware compiles and links",
                         errors[0] if errors else "The build stopped; its output says why.")]
    passed = void is None and all(c["passed"] for c in checks if c["required"])
    return {
        "schema": "labkit.results/1",
        "scenario": SCENARIO,
        "platform": PLATFORM,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "passed": passed,
        "void": void is not None,
        "verdict": "void" if void else "pass" if passed else "fail",
        "build": build,
        "checks": checks,
        **({"infrastructure_error": {"text": void}} if void else {}),
    }


def exit_code(document):
    return {"pass": PASS, "fail": FAIL, "void": VOID}[document["verdict"]]
