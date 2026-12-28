#!/usr/bin/env python3
"""
Judges a run (checks.py) and writes results.json, a waveform PNG and a self-contained
HTML report from the UART output and Renode peripheral log. The exit code is the verdict.

    generate_report.py OUTPUT_DIR                     after a simulation
    generate_report.py OUTPUT_DIR --build-failed LOG  after a build that failed

Two independent data sources:
  1. UART log  — what the firmware *claims* GPIO 25 is doing (printf)
  2. Renode log — what the emulator *actually observed* at the SIO registers

RP2040 SIO register offsets for GPIO output:
  0x010  GPIO_OUT      (direct write)
  0x014  GPIO_OUT_SET  (set bits)
  0x018  GPIO_OUT_CLR  (clear bits)
  0x01C  GPIO_OUT_XOR  (toggle bits)

Bit 25 = 0x02000000 = LED pin
"""
import re
import sys
import os
import base64
import json

from checks import exit_code, results, run_checks


# ── RP2040 SIO constants ────────────────────────────────────────────
GPIO_OUT_SET_OFFSET = 0x014
GPIO_OUT_CLR_OFFSET = 0x018
GPIO_OUT_XOR_OFFSET = 0x01C
GPIO_OUT_OFFSET     = 0x010
LED_BIT             = 1 << 25   # 0x02000000


# ── UART log parsing (firmware claims) ──────────────────────────────

def parse_uart_log(text):
    """The LED changes that the firmware logged."""
    found = re.findall(r'^\s*\[(\d+)\] (LED ON|LED OFF)\s+-\s+cycle (\d+)', text, re.MULTILINE)
    return [{'time_us': int(t), 'state': state, 'cycle': int(cycle)} for t, state, cycle in found]


# ── Renode SIO log parsing (emulator ground truth) ──────────────────

def parse_renode_log(filepath):
    gpio_events = []
    current_gpio25_state = 0  # assume LOW at boot

    if not os.path.exists(filepath):
        return gpio_events, False

    write_re = re.compile(
        r'(\d{2}:\d{2}:\d{2}\.\d+)\s+'
        r'\[.*?\]\s+'
        r'(?:sysbus\.)?sio:\s+'
        r'(?:\[.*?\]\s+)?'
        r'Write\w+\s+to\s+'
        r'0x([0-9A-Fa-f]+)\s+'
        r'\((\w+)\),?\s+'
        r'value\s+0x([0-9A-Fa-f]+)',
        re.IGNORECASE
    )

    with open(filepath) as f:
        for line in f:
            m = write_re.search(line)
            if not m:
                continue

            timestamp_str = m.group(1)
            offset = int(m.group(2), 16)
            value  = int(m.group(4), 16)

            if offset not in (GPIO_OUT_OFFSET, GPIO_OUT_SET_OFFSET,
                              GPIO_OUT_CLR_OFFSET, GPIO_OUT_XOR_OFFSET):
                continue

            if not (value & LED_BIT):
                continue

            if offset == GPIO_OUT_SET_OFFSET:
                new_state = 1
            elif offset == GPIO_OUT_CLR_OFFSET:
                new_state = 0
            elif offset == GPIO_OUT_XOR_OFFSET:
                new_state = 1 - current_gpio25_state
            elif offset == GPIO_OUT_OFFSET:
                new_state = 1 if (value & LED_BIT) else 0
            else:
                continue

            if new_state != current_gpio25_state:
                parts = timestamp_str.split(':')
                secs_parts = parts[2].split('.')
                total_us = (
                    int(parts[0]) * 3600_000_000
                    + int(parts[1]) * 60_000_000
                    + int(secs_parts[0]) * 1_000_000
                    + int(secs_parts[1].ljust(6, '0')[:6])
                )
                gpio_events.append({
                    'time_us_abs': total_us,
                    'time_us': 0,
                    'state': 'HIGH' if new_state else 'LOW',
                    'register': f'0x{offset:03X}',
                    'value': f'0x{value:08X}',
                })
                current_gpio25_state = new_state

    if gpio_events:
        t0 = gpio_events[0]['time_us_abs']
        for e in gpio_events:
            e['time_us'] = e['time_us_abs'] - t0

    return gpio_events, True


def cross_reference(uart_events, gpio_events):
    rows = []
    match = True

    max_len = max(len(uart_events), len(gpio_events))
    for i in range(max_len):
        uart_e = uart_events[i] if i < len(uart_events) else None
        gpio_e = gpio_events[i] if i < len(gpio_events) else None

        if uart_e and gpio_e:
            uart_state = 'HIGH' if uart_e['state'] == 'LED ON' else 'LOW'
            ok = uart_state == gpio_e['state']
            rows.append({
                'index': i,
                'uart_time_us': uart_e['time_us'],
                'uart_state': uart_state,
                'gpio_time_us': gpio_e['time_us'],
                'gpio_state': gpio_e['state'],
                'gpio_reg': gpio_e['register'],
                'match': ok,
            })
            if not ok:
                match = False
        elif uart_e:
            rows.append({
                'index': i,
                'uart_time_us': uart_e['time_us'],
                'uart_state': 'HIGH' if uart_e['state'] == 'LED ON' else 'LOW',
                'gpio_time_us': None,
                'gpio_state': '(missing)',
                'gpio_reg': '-',
                'match': False,
            })
            match = False
        else:
            rows.append({
                'index': i,
                'uart_time_us': None,
                'uart_state': '(missing)',
                'gpio_time_us': gpio_e['time_us'],
                'gpio_state': gpio_e['state'],
                'gpio_reg': gpio_e['register'],
                'match': False,
            })
            match = False

    return rows, match


# ── Waveform generation ─────────────────────────────────────────────

def generate_waveform(uart_events, gpio_events, output_path):
    if not uart_events and not gpio_events:
        print("[report] No events found — skipping waveform")
        return False

    import matplotlib  # here, because a report without a picture must not need it
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    has_gpio = len(gpio_events) > 0
    nrows = 2 if has_gpio else 1
    fig, axes = plt.subplots(nrows, 1, figsize=(13, 2.4 * nrows + 0.4),
                             sharex=True)
    if nrows == 1:
        axes = [axes]

    fig.patch.set_facecolor('white')

    def plot_trace(ax, events, time_key, state_map, title, color):
        ax.set_facecolor('white')
        times = [0.0]
        vals  = [0]
        for e in events:
            times.append(e[time_key] / 1000.0)
            vals.append(state_map(e))
        times.append(times[-1] + 100)
        vals.append(vals[-1])

        ax.step(times, vals, where='post', color=color, linewidth=2)
        ax.fill_between(times, vals, step='post', alpha=0.25, color=color)
        ax.set_ylabel('GPIO 25', color='#33454b', fontsize=9)
        ax.set_yticks([0, 1])
        ax.set_yticklabels(['LOW', 'HIGH'], color='#33454b', fontsize=8)
        ax.set_ylim(-0.3, 1.4)
        ax.set_title(title, color='#13282e', fontsize=10, pad=6, loc='left')
        ax.tick_params(colors='#33454b')
        for spine in ax.spines.values():
            spine.set_edgecolor('#c5d1d3')
        ax.grid(True, axis='x', color='#c5d1d3', linewidth=0.5)

    plot_trace(axes[0], uart_events, 'time_us',
               lambda e: 1 if e['state'] == 'LED ON' else 0,
               'Firmware-reported (UART printf)', '#a87400')

    if has_gpio:
        plot_trace(axes[1], gpio_events, 'time_us',
                   lambda e: 1 if e['state'] == 'HIGH' else 0,
                   'Emulator-observed (SIO register writes)', '#0c6b63')

    axes[-1].set_xlabel('Time (ms)', color='#33454b')
    axes[-1].set_xlim(left=-20)
    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight',
                facecolor=fig.get_facecolor())
    plt.close()
    print(f"[report] Waveform saved → {output_path}")
    return True


# ── Report data assembly ─────────────────────────────────────────────

def build_report_data(document, uart='', uart_events=(), xref_rows=(), gpio_log_found=False, waveform_png=None):
    """What the page in report-app/ shows. The keys of the first version are kept."""
    waveform_b64 = ''
    if waveform_png and os.path.exists(waveform_png):
        with open(waveform_png, 'rb') as f:
            waveform_b64 = base64.b64encode(f.read()).decode()
    return {
        'generated_at': document['generated_at'],
        'all_pass': document['passed'],
        'checks': [{**c, 'name': c['title']} for c in document['checks']],
        'waveform_b64': waveform_b64,
        'gpio_log_found': gpio_log_found,
        'xref_rows': list(xref_rows),
        'uart_events': list(uart_events),
        'raw_uart': uart.strip(),
        'title': document['scenario']['title'],
        'platform': document['platform'],
        'verdict': document['verdict'],
        'void_reason': document.get('infrastructure_error', {}).get('text', ''),
        'build': document['build'],
    }


def generate_html(report_data, template_path, output_path):
    with open(template_path, encoding='utf-8') as f:
        template = f.read()

    # The UART text is the participant's: "</script>" in it must not end the script.
    data_json = json.dumps(report_data, indent=2).replace('<', '\\u003c')
    injected = template.replace(
        '// __REPORT_DATA_PLACEHOLDER__',
        f'window.__REPORT_DATA__ = {data_json};'
    )

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(injected)
    print(f"[report] HTML report saved → {output_path}")


# ── main ────────────────────────────────────────────────────────────

def read(path):
    """A log as text, whatever bytes the firmware sent. None if there is no such file."""
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8', errors='replace') as f:
        return f.read()


def main(output_dir, build_log=None, template_path=None):
    def out(name):
        return os.path.join(output_dir, name)

    template_path = template_path or os.path.join(os.path.dirname(__file__), 'report_template.html')
    shown = {}
    uart = read(out('uart_output.txt'))
    if build_log is not None:
        document = results([], build_log=(read(build_log) or '').splitlines())
    elif uart is None:
        document = results([], void='The simulator ended before it opened the UART, so the firmware never ran.')
    else:
        uart_events = parse_uart_log(uart)
        gpio_events, gpio_log_found = parse_renode_log(out('renode.log'))
        xref_rows, _ = cross_reference(uart_events, gpio_events)
        document = results(run_checks(uart, gpio_events, gpio_log_found, xref_rows))
        try:
            generate_waveform(uart_events, gpio_events, out('waveform.png'))
        except Exception as error:  # a missing picture must not cost the verdict
            print(f"[WARN] No waveform: {error}")
        shown = {'uart': uart, 'uart_events': uart_events, 'xref_rows': xref_rows,
                 'gpio_log_found': gpio_log_found, 'waveform_png': out('waveform.png')}

    for check in document['checks']:
        word = 'PASS' if check['passed'] else 'FAIL' if check['required'] else 'WARN'
        print(f"[{word}] {check['title']}" + (f": {check['detail']}" if check['detail'] else ''))
    if document['void']:
        print(f"[ERROR] {document['infrastructure_error']['text']} This run does not count.")

    try:
        generate_html(build_report_data(document, **shown), template_path, out('report.html'))
    except OSError as error:
        print(f"[WARN] No report: {error}")
    # Last and in one step: whoever sees results.json sees all of it, and the report beside it.
    with open(out('results.json.part'), 'w', encoding='utf-8') as f:
        json.dump(document, f, indent=1)
    os.replace(out('results.json.part'), out('results.json'))
    return exit_code(document)


if __name__ == '__main__':
    args = sys.argv[1:]
    log = args[args.index('--build-failed') + 1] if '--build-failed' in args else None
    sys.exit(main(args[0] if args else '/workspace/output', build_log=log))
