#!/usr/bin/env python3
"""Render output/report.html for this worktree's collected output directory.

Usage: generate_report.py <output_dir>
"""

import html
import os
import re
import sys
from datetime import datetime

REQUESTS = [
    ("GET_INFO", "OK", 0),
    ("AUTH_FIRST", "OK", 1),
    ("REPLAY_NEXT_SEQ", "ERR_REPLAY", 1),
    ("AUTH_101", "OK", 2),
    ("AUTH_102", "OK", 3),
    ("AUTH_103", "OK", 4),
    ("LOW_NONCE_NOT_FULL", "OK", 5),
    ("REPLAY_DISTANCE_2", "ERR_REPLAY", 5),
    ("REPLAY_SAME_SEQ", "ERR_REPLAY", 5),
    ("REPLAY_NO_TOUCH", "ERR_TOUCH", 5),
    ("BAD_CRC_REPLAY", "ERR_CRC", 5),
    ("UNKNOWN_CMD", "ERR_CMD", 5),
    ("NONCE_NEW_CHALLENGE", "OK", 6),
    ("NONCE_LAST_BYTE", "OK", 7),
    ("AUTH_104", "OK", 8),
    ("AUTH_105", "OK", 9),
    ("AUTH_106", "OK", 10),
    ("AUTH_107", "OK", 11),
    ("AUTH_108", "OK", 12),
    ("AUTH_109", "OK", 13),
    ("REPLAY_STALE", "ERR_REPLAY", 13),
    ("STALE_BOUNDARY", "OK", 14),
    ("REPLAY_IN_WINDOW", "ERR_REPLAY", 14),
    ("AUTH_FRESH", "OK", 15),
    ("BAD_CRC_UNKNOWN_CMD", "ERR_CRC", 15),
    ("RING_HOLDS_EIGHT", "ERR_REPLAY", 15),
]

CHECK_RE = re.compile(
    r"MOCK_USB_HOST: CHECK (?P<label>\S+) (?P<result>OK|FAIL) "
    r"expected_status=(?P<expected_status>\S+) status=(?P<status>\S+) "
    r"expected_counter=(?P<expected_counter>\d+) counter=(?P<counter>\S+) "
    r"mac=(?P<mac>\S+)"
)

FUNCTIONAL = {
    "GET_INFO",
    "AUTH_FIRST",
    "AUTH_101",
    "AUTH_102",
    "AUTH_103",
    "LOW_NONCE_NOT_FULL",
    "NONCE_NEW_CHALLENGE",
    "NONCE_LAST_BYTE",
    "AUTH_104",
    "AUTH_105",
    "AUTH_106",
    "AUTH_107",
    "AUTH_108",
    "AUTH_109",
    "STALE_BOUNDARY",
    "AUTH_FRESH",
}

PRECEDENCE = {"BAD_CRC_REPLAY", "UNKNOWN_CMD", "BAD_CRC_UNKNOWN_CMD"}


def read_text(path):
    if not os.path.exists(path):
        return ""
    with open(path, "r", errors="replace") as f:
        return f.read()


def parse_events(token_uart, renode_log):
    events = [("UART", kind, line) for kind, line in token_lines(token_uart)]
    for line in renode_log.splitlines():
        if "MOCK_USB_HOST:" not in line:
            continue
        message = line.split("MOCK_USB_HOST:", 1)[1].strip()
        kind = "host"
        if message.startswith("CHECK") and " FAIL " in message:
            kind = "fail"
        elif message.startswith("OUT"):
            kind = "host_out"
        elif message.startswith("IN"):
            kind = "host_in"
        events.append(("RENODE", kind, "MOCK_USB_HOST: " + message))
    return events


def token_lines(token_uart):
    for line in token_uart.splitlines():
        line = line.strip()
        if not line.startswith("TOKEN:"):
            continue
        if "AUTH" in line:
            yield "auth", line
        elif "GET_INFO" in line:
            yield "info", line
        else:
            yield "token", line


def parse_checks(renode_log):
    checks = {}
    for match in CHECK_RE.finditer(renode_log):
        checks.setdefault(match.group("label"), match)
    return checks


def summarize(checks):
    """Count functional, replay and precedence requests that passed."""
    groups = {"functional": [0, 0], "replay": [0, 0], "precedence": [0, 0]}
    for label, _expected_status, _expected_counter in REQUESTS:
        if label in FUNCTIONAL:
            group = "functional"
        elif label in PRECEDENCE:
            group = "precedence"
        else:
            group = "replay"
        groups[group][1] += 1
        if label in checks and checks[label].group("result") == "OK":
            groups[group][0] += 1
    return groups


def request_rows(checks):
    rows = []
    for label, expected_status, expected_counter in REQUESTS:
        match = checks.get(label)
        if match is None:
            status, counter, mac, passed = "no response", "-", "-", False
        else:
            status, counter = match.group("status"), match.group("counter")
            mac = match.group("mac")
            # the host compares counters relative to its previous response
            expected_counter = int(match.group("expected_counter"))
            passed = match.group("result") == "OK"
        rows.append(
            f"<tr><td>{html.escape(label)}</td>"
            f"<td>{html.escape(expected_status)}</td>"
            f"<td>{expected_counter}</td>"
            f"<td>{html.escape(status)}</td>"
            f"<td>{html.escape(counter)}</td>"
            f"<td>{html.escape(mac)}</td>"
            f"<td class=\"{'pass' if passed else 'fail'}\">{'PASS' if passed else 'FAIL'}</td></tr>"
        )
    return rows


def render_report(events, checks, token_uart, renode_log, output_path):
    groups = summarize(checks)
    functional_pass = groups["functional"][0] == groups["functional"][1]
    replay_pass = groups["replay"][0] == groups["replay"][1]
    precedence_pass = groups["precedence"][0] == groups["precedence"][1]
    all_pass = functional_pass and replay_pass and precedence_pass

    status_text = "All checks passed"
    if not functional_pass:
        status_text = "Functional validation failed"
    elif not precedence_pass:
        status_text = "Error precedence is wrong"
    elif not replay_pass:
        status_text = "Replay protection is incomplete"

    summary = "".join(
        f"<tr><td>{html.escape(name)}</td>"
        f"<td class=\"{'pass' if passed == total else 'fail'}\">{passed} / {total} passed</td></tr>"
        for name, (passed, total) in groups.items()
    )

    timeline = []
    for source, kind, message in events:
        timeline.append(
            f"<li class=\"{html.escape(kind)}\"><span>{html.escape(source)}</span>"
            f"{html.escape(message)}</li>"
        )

    log_excerpt = "\n".join(line for line in renode_log.splitlines() if "MOCK_USB_HOST:" in line)

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>STM32F4 Mock HID Token Report</title>
  <style>
    body {{ margin: 0; background: #101318; color: #e6edf3; font-family: Inter, system-ui, sans-serif; }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 32px; }}
    h1 {{ font-size: 28px; margin: 0 0 8px; }}
    h2 {{ font-size: 18px; margin-top: 28px; }}
    .status {{ display: inline-block; padding: 6px 10px; border-radius: 4px; margin: 8px 0 18px; }}
    .status.pass {{ background: #0f5132; }}
    .status.fail {{ background: #842029; }}
    table {{ border-collapse: collapse; width: 100%; background: #161b22; }}
    th {{ text-align: left; border-bottom: 1px solid #30363d; padding: 9px 10px; color: #8b949e; }}
    td {{ border-bottom: 1px solid #30363d; padding: 9px 10px; }}
    .pass {{ color: #7ee787; }}
    .fail {{ color: #ff7b72; }}
    ol {{ padding-left: 22px; }}
    li {{ margin: 7px 0; line-height: 1.4; }}
    li span {{ color: #8b949e; display: inline-block; min-width: 78px; }}
    li.fail {{ color: #ff7b72; }}
    pre {{ background: #0d1117; border: 1px solid #30363d; padding: 14px; overflow: auto; }}
  </style>
</head>
<body>
<main>
  <h1>STM32F4 Mock HID Security Token</h1>
  <div>Generated {html.escape(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))}</div>
  <div class="status {'pass' if all_pass else 'fail'}">
    {html.escape(status_text)}
  </div>
  <h2>Summary</h2>
  <table>{summary}</table>
  <h2>Requests</h2>
  <table>
    <tr><th>Label</th><th>Expected status</th><th>Expected counter</th>
        <th>Actual status</th><th>Actual counter</th><th>MAC</th><th>Result</th></tr>
    {''.join(request_rows(checks))}
  </table>
  <h2>Timeline</h2>
  <ol>{''.join(timeline)}</ol>
  <h2>Token UART</h2>
  <pre>{html.escape(token_uart)}</pre>
  <h2>Renode Log Excerpt</h2>
  <pre>{html.escape(log_excerpt)}</pre>
</main>
</body>
</html>
"""
    with open(output_path, "w") as f:
        f.write(page)
    return all_pass


def main() -> int:
    output_dir = sys.argv[1] if len(sys.argv) > 1 else "/workspace/output"
    token_uart = read_text(os.path.join(output_dir, "token_uart.txt"))
    renode_log = read_text(os.path.join(output_dir, "renode.log"))
    checks = parse_checks(renode_log)
    events = parse_events(token_uart, renode_log)
    report_path = os.path.join(output_dir, "report.html")
    all_pass = render_report(events, checks, token_uart, renode_log, report_path)
    print(f"[report] HTML report saved -> {report_path}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())