#!/usr/bin/env python3
"""Run one usability session: a persona plays a lab scenario in timed blocks.

Build the participant surface first, then start the session::

    session.py extract --image registry/scenario:x --out /tmp/surface
    session.py start --persona library/ioana-popescu.yaml --image registry/scenario:x \\
        --surface /tmp/surface --hints hints/scenario.md --sessions-root sessions \\
        --results-dir results

A session that was killed (reboot, a shell that hit its time limit) continues with::

    session.py resume --session sessions/<name>

The interrupted block is charged for what was typed and run in it, then the next block
starts in the same agent conversation.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

import feedback
import pace
import preflight
import twin

SCHEMA_STATE = "persona.state/1"
SCHEMA_SUMMARY = "persona.summary/1"
HERE = Path(__file__).resolve().parent
PERSONA_MO = HERE / "PERSONA_MO.md"
RUNS_DIR = Path.home() / "lab-sessions" / "launcher-runs"
LAUNCHER = HERE / "sandbox-launcher.sh"  # bubblewrap around run-block.sh
BASE_CONFIG = HERE / "base-config" / "opencode.json"
LAB = HERE.parent / "bin" / "lab"
SURFACE_PARTS = ("firmware", "problem", "renode")
# An image whose harness is closed to the participant ships no /workspace/renode: the part is
# left out of the surface and of the brief, and nothing is put in its place.
OPTIONAL_PARTS = ("renode",)
JOURNAL_TAIL = 2000
GIVE_UP = "I GIVE UP"
BLOCK_TIMEOUT = 4 * 3600
# Seconds to wait before each new try when the model could not be reached at all: 37 minutes in
# all, longer than the engine's daily restart. PERSONA_OUTAGE_WAITS ("0 0") overrides it.
OUTAGE_WAITS = (60, 120, 240, 600, 600, 600)
HINT_RE = re.compile(r"^## Hint (\d+)(?:\s*[:-]\s*(.*?))?\s*$")
SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def utc_stamp() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(moment: datetime | None = None) -> str:
    return (moment or utc_stamp()).strftime("%Y-%m-%dT%H:%M:%SZ")


def slugify(text: str) -> str:
    return SLUG_CLEAN_RE.sub("-", text.lower()).strip("-")


def image_slug(image: str) -> str:
    """The part of the image tag after the last ``:``, as a file-name safe slug."""
    tag = image.rsplit(":", 1)[-1] if ":" in image.split("/")[-1] else image.rsplit("/", 1)[-1]
    slug = slugify(tag)
    if not slug:
        raise ValueError(f"cannot make a session name from image {image!r}")
    return slug


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def parse_hints(text: str) -> list[str]:
    """Split a hint ladder into hint texts, one per ``## Hint N`` heading."""
    hints: list[list[str]] = []
    for line in text.splitlines():
        match = HINT_RE.match(line)
        if match:
            hints.append([])
        elif hints:
            hints[-1].append(line)
    return ["\n".join(hint).strip() for hint in hints]


def parse_hint_titles(text: str) -> list[str]:
    """The optional titles of a hint ladder (``## Hint 2: SipHash``), "" where a hint has none."""
    return [(match.group(2) or "").strip() for match in map(HINT_RE.match, text.splitlines()) if match]


def render_value(value: Any, depth: int = 0) -> list[str]:
    if isinstance(value, dict):
        lines = []
        for key, inner in value.items():
            if isinstance(inner, (dict, list)):
                lines.append("  " * depth + f"**{key}**:")
                lines.extend(render_value(inner, depth + 1))
            else:
                lines.append("  " * depth + f"**{key}**: {inner}")
        return lines
    if isinstance(value, list):
        return ["  " * depth + f"- {item}" for item in value]
    return ["  " * depth + str(value)]


DENIED_TOOLS = (
    "task", "subagent", "external_directory", "webfetch", "websearch", "execute", "codemode", "automation",
    "browser", "skill", "automation_*", "opencode_*", "opencode_session_move", "opencode_session_rename",
    "opencode_worktree_create", "opencode_worktree_remove", "opencode_worktree_list", "opencode_models",
    "opencode_list_mcp_events", "opencode_list_mcp_resources", "opencode_read_mcp_resource",
)


def pace_lines(persona: dict[str, Any], block_minutes: int = pace.PACE_BLOCK_MINUTES) -> int | None:
    """Typed lines the persona types in one block, or None for no typing clock.

    Persona files give the pace for a 20-minute block; longer blocks scale it.
    """
    per_block = (persona.get("pace") or {}).get("lines_per_block")
    if not (isinstance(per_block, int) and per_block > 0):
        return None
    return pace.scaled_pace(per_block, block_minutes)


def render_brief(persona: dict[str, Any], *, minutes: int, runs: int, hints: int, max_block_runs: int,
                 block_minutes: int, hint_titles: list[str] | None = None, check: bool = False,
                 max_block_checks: int = 6, overrun_factor: float = 2.0, renode: bool = True) -> str:
    pace_n = pace_lines(persona, block_minutes)
    limit = minutes * overrun_factor
    titles = [f"{n}. {title}" for n, title in enumerate(hint_titles or [], 1) if title]
    header = ["# Your character", ""]
    for key, value in persona.items():
        header.append(f"## {key}")
        header.extend(render_value(value, 1) if isinstance(value, (dict, list)) else [str(value)])
        header.append("")
    starters = "`run-twin` and `check`" if check else "`run-twin`"
    rules = [
        "# This session",
        "",
        "You work only inside this workspace:",
        "- `firmware/`: your code.",
        "- `problem/`: the task statement."
        + (" `renode/`: notes about the emulated hardware." if renode else ""),
        "- `output/`: what the last run left: the report (`report.html`, and `results.json` if present) and, in "
        "some labs, the logs of the run in subdirectories such as `output/run1/`.",
        "- `logs/`: the whole log of every run (`run-01.log`, ...) and check (`check-01.log`, ...); a long "
        "log is shortened on screen, so read the file with your file tools.",
        "- `journal.md`: your think-aloud notes. `hints-seen.md`: the hints you took.",
        "- `run-twin` (a command, like the IDE's Run button): builds and runs your firmware on the emulated "
        "hardware. `hint`: the next hint from the TA, or `hint N` for hint N. Type them exactly like that, "
        "alone: they are on your PATH (there is no `./run-twin` file), and the terminal accepts nothing else "
        "(no `ls`, `cat`, pipes or `cd`): read and edit files with your file tools. Any other command is "
        "answered with `Permission denied: shell`; that is how this terminal is set up, it is not broken, and "
        "the commands listed here still work.",
        *([f"- `check`: what you would type in the IDE terminal to compile your code and run the sample "
           f"tests in `firmware/tests/` natively, without the twin. It takes about a minute, costs no run, "
           f"and you can use it {max_block_checks} times per block."] if check else []),
        *([f"- Hint topics: {'; '.join(titles)}."] if titles else []),
        "",
        "Your budgets for the whole session:",
        f"- {minutes} minutes of the character's time; a block normally takes {block_minutes} minutes.",
        (f"- The planned session is {minutes} minutes; the lab can be continued past that, up to {limit:.0f} "
         "minutes if your code needs it." if overrun_factor > 1 else
         f"- The session ends at {limit:.0f} minutes."),
        f"- {runs} runs of the twin in total, at most {max_block_runs} per block, and `run-twin --last` is free.",
        f"- {hints} hints.",
        (f"- A typing pace of about {pace_n} typed lines (new or rewritten; deleting and moving code is "
         f"free) per {block_minutes}-minute block. Your hard allowance is {2 * pace_n} typed lines per block. "
         f"Typing more than the pace is allowed but takes longer: a block in which you type {2 * pace_n} "
         f"lines costs {2 * block_minutes} minutes of your session. `typing-left` shows your typed lines so "
         f"far this block, the allowance and the session minutes this block will cost as it stands; "
         f"{starters} {'print the same line before they start and refuse' if check else 'prints the same line before it starts and refuses'} to start while the block is over the "
         f"allowance. A block still over the allowance at its end is rejected: the harness restores your "
         f"firmware to the block-start snapshot (keeping a copy of the rejected tree) and charges the block "
         f"its planned {block_minutes} minutes. `run-twin` also refuses to start when the typing of this "
         f"block would pass the session's hard limit of {limit:.0f} minutes." if pace_n else
         "- No typing pace limit."),
        f"- Mode: {persona.get('mode', 'solve')}.",
        "",
        "`run-twin` takes 2-4 minutes: call it with a 600000 ms timeout. If a run is cut off or you lose its "
        "output, `run-twin --last` shows the last result again for free.",
        "End every block with `BLOCK DONE`. If you give up, write `I GIVE UP` and the reason in the journal "
        "and your final message.",
        "",
    ]
    return "\n".join(header + rules)


def load_persona(path: Path) -> dict[str, Any]:
    persona = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(persona, dict):
        raise ValueError(f"{path}: a persona file must hold a YAML mapping")
    for key in ("id", "name"):
        if not isinstance(persona.get(key), str) or not persona[key].strip():
            raise ValueError(f"{path}: persona needs a non-empty {key}")
    budget = persona.get("budget") or {}
    for key in ("minutes", "runs", "hints"):
        if not isinstance(budget.get(key), int) or budget[key] < 0:
            raise ValueError(f"{path}: budget needs a whole number of {key}")
    return persona


def build_config(base_path: Path, brief_path: Path, effort: str) -> dict[str, Any]:
    """The base config, locked down to the workspace and the twin commands."""
    config = json.loads(base_path.read_text(encoding="utf-8"))
    for section in ("provider", "providers"):
        for provider in (config.get(section) or {}).values():
            key = (provider.get("options") or {}).get("apiKey") or (provider.get("settings") or {}).get("apiKey")
            if key is not None and not key.startswith("{env:"):
                raise ValueError(f"{base_path}: a provider apiKey is a literal value; use an {{env:VAR}} reference")
            for model in (provider.get("models") or {}).values():
                model.setdefault("options", {})["reasoningEffort"] = effort
    config["instructions"] = [str(PERSONA_MO), str(brief_path)]
    permission = copy.deepcopy(config.get("permission") or {})
    # opencode 2.x asks for "shell" (1.x: "bash"). Only the two twin commands, alone, run.
    commands = {"*": "deny"}
    for name in ("run-twin", "hint", "check", "typing-left"):
        for form in (name, f"{name} *", f"./{name}", f"./{name} *"):
            commands[form] = "allow"
    # Edits stay inside the workspace: patterns are workspace-relative, so absolute and parent
    # paths are refused (the worktree tools ask for "edit" with any directory).
    permission["edit"] = {"*": "allow", "/*": "deny", "../*": "deny", "~*": "deny"}
    permission["shell"] = dict(commands)
    permission["bash"] = dict(commands)
    # Code Mode can schedule automations (shell, prompt, code actions) and fetch URLs; its
    # opencode_* tools can rename or move the session and create worktrees (2.4.3 exposes them
    # as direct tools, not behind "execute").
    for name in DENIED_TOOLS:
        permission[name] = "deny"
    config["permission"] = permission
    return config


def write_wrapper(path: Path, subcommand: str, session_dir: Path) -> None:
    path.write_text(
        "#!/usr/bin/env bash\n"
        f'exec python3 "{HERE / "twin.py"}" {subcommand} --session "{session_dir}" "$@"\n',
        encoding="utf-8",
    )
    path.chmod(0o755)


def snapshot(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("build", ".git", "__pycache__"))


def count_changed_lines(start: Path, end: Path) -> int:
    """Typed lines across the two snapshots: new or rewritten non-blank lines; deleting is free.

    A file deleted costs nothing and a new file costs its non-blank lines; moved long lines
    are free (see ``pace.changed_lines``).
    """
    return pace.changed_lines(start, end)


def block_message(block: int, state: dict[str, Any], persona: dict[str, Any],
                  previous: dict[str, Any] | None) -> str:
    used, budget = state["minutes_used"], state["minutes_budget"]
    factor = state.get("overrun_factor", 1.0)
    lines = [f"Block {block} starts at minute {used:.0f} of {budget}. "
             f"Runs left {state['runs_left']}, hints left {state['hints_left']}."]
    if factor > 1:
        lines.append(f"The planned session is {budget} minutes; the lab can be continued past it, up to "
                     f"{budget * factor:.0f} minutes at most.")
    if used > budget:
        lines.append(f"You are {used - budget:.0f} minutes past the planned {budget}.")
    waits = [run.get("queue_seconds") or 0 for run in state.get("runs", [])
             if run.get("block") == block - 1 and (run.get("queue_seconds") or 0) > 120]
    if waits:
        lines.append(f"The twin was busy for {max(waits) / 60:.0f} minutes; that wait is not counted.")
    allowance = pace.allowance(state.get("pace_lines"))
    if state.get("pace_lines"):
        lines.append(f"At your pace about {state['pace_lines']} typed lines (new or rewritten; deleting and "
                     f"moving code is free) fit in this {state['block_minutes']}-minute block. The hard "
                     f"allowance is {allowance} typed lines.")
    if block == 1:
        lines.append(f"You have just sat down; start the way {persona['name']} would.")
    elif previous and previous.get("rejected"):
        lines.append(f"Last block was rejected: you typed {previous['lines_changed']} lines, over the allowance "
                     f"of {previous['allowance']}. Your firmware was restored to how it was at the start of that "
                     f"block, a copy of what you wrote was kept, that block was charged its planned "
                     f"{previous['minutes']:.0f} minutes, and your journal was kept. This block's allowance is "
                     f"{allowance} typed lines.")
    elif previous and (previous.get("interrupted") or previous.get("launcher_exit")):
        lines.append("Your last block was cut short by an outage in the lab room. Your files are as you left "
                     "them; a run that was in progress then is lost. Read your journal and carry on.")
    elif previous and previous["minutes"] > state["block_minutes"]:
        lines.append(f"Typing {previous['lines_changed']} typed lines took you {previous['minutes']:.0f} minutes "
                     "last block.")
    return " ".join(lines) + "\n"


def private_dir(state: dict[str, Any]) -> Path:
    return Path(state["private"])


def session_id(state: dict[str, Any]) -> str:
    return private_dir(state).parent.name


def config_file(state: dict[str, Any]) -> Path:
    """The session's opencode.json."""
    return private_dir(state) / "config" / "opencode" / "opencode.json"


def parse_events(lines: list[str]) -> tuple[str | None, dict[str, int], str]:
    """Session id, summed step tokens and the last text part of launcher JSONL events."""
    session: str | None = None
    tokens = {"input": 0, "output": 0, "reasoning": 0}
    last_text = ""
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if session is None and isinstance(event.get("sessionID"), str):
            session = event["sessionID"]
        # opencode --format json: {"type": "text"|"step_finish"|..., "sessionID": ..., "part": {...}}
        part = event.get("part") if isinstance(event.get("part"), dict) else {}
        if event.get("type") == "text" and isinstance(part.get("text"), str):
            last_text = part["text"]
        if event.get("type") == "step_finish":
            for key in tokens:
                value = (part.get("tokens") or {}).get(key)
                tokens[key] += value if isinstance(value, int) else 0
    return session, tokens, last_text


def copy_results(session_dir: Path, results_dir: Path) -> None:
    """Copy the summary, journal, feedback and every participant view into the results directory."""
    target = results_dir / session_dir.name
    target.mkdir(parents=True, exist_ok=True)
    workspace = session_dir / "workspace"
    files = [workspace / "journal.md", workspace / "feedback.json"]
    files += sorted((session_dir / "private" / "runs").glob("r*/participant.txt"))
    for path in files:
        if path.is_file():
            name = f"{path.parent.name}.txt" if path.name == "participant.txt" else path.name
            shutil.copyfile(path, target / name)
    shutil.copyfile(session_dir / "private" / "summary.json", target / "summary.json")


def extract_run_id(image: str, now: datetime) -> str:
    """The extract run's id: image name and tag, then the time, in the lab's 42 characters.

    `extract-pressguard-ps19-l1-<stamp>` had 43 and the lab refused it (27 Dec); a long name
    loses its tail, never the time that keeps two extracts of one image apart.
    """
    stamp = now.strftime("%Y%m%dT%H%M%SZ").lower()
    name = f"extract-{slugify(image.rsplit('/', 1)[-1])}"
    return f"{name[:42 - len(stamp) - 1].rstrip('-')}-{stamp}"


def cmd_extract(args: argparse.Namespace) -> int:
    slug = image_slug(args.image)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = out.parent / f".{slug}-extract"
    if tmp.exists():
        shutil.rmtree(tmp)
    # The lab keeps a run directory per id and merges a new run's output into it, so the id
    # names the image (not only its tag) and the time: `r1-extract` of an old image left its
    # files in a new image's surface.
    run_id = extract_run_id(args.image, datetime.now(timezone.utc))
    # It only copies files: the default 3 GiB made it wait eight minutes for a full namespace (30 Dec).
    command = [args.lab, "run", "--image", args.image, "--cpu", "1", "--mem", "512Mi", "--cmd", "true",
               "--collect", "/workspace/firmware_seed", "--collect", "/workspace/problem_seed",
               "--collect", "/workspace/renode", "--out", str(tmp), "--id", run_id]
    exit_code = subprocess.run(command).returncode
    if exit_code != 0:
        print(f"extract: the lab run failed ({exit_code}); see {tmp}", file=sys.stderr)
        return 1
    for name, source in zip(SURFACE_PARTS, ("firmware_seed", "problem_seed", "renode")):
        origin = tmp / "output" / source
        target = out / name
        if target.exists():
            shutil.rmtree(target)
        if not origin.exists() and name in OPTIONAL_PARTS:
            print(f"extract: the image has no {source}; the surface has no {name}/", file=sys.stderr)
            continue
        if not origin.exists():
            print(f"extract: {origin} is missing; does the image build the participant surface?", file=sys.stderr)
            return 1
        shutil.move(str(origin), str(target))
    print(out)
    return 0


def prepare_session(args: argparse.Namespace, persona: dict[str, Any], session_dir: Path,
                    max_blocks: int, minutes_budget: int,
                    preflight_record: dict[str, Any] | None) -> dict[str, Any]:
    """Fill the layout of a new session and return its starting state."""
    workspace = session_dir / "workspace"
    private = session_dir / "private"
    for folder in (workspace / "output", private / "config" / "opencode", private / "blocks", private / "runs"):
        folder.mkdir(parents=True)
    for name in SURFACE_PARTS:
        source = Path(args.surface) / name
        if not source.is_dir() and name in OPTIONAL_PARTS:
            continue
        if not source.is_dir():
            raise FileNotFoundError(f"surface is missing {source}")
        shutil.copytree(source, workspace / name)
    (workspace / "journal.md").write_text(f"# Journal of {persona['name']}\n\n", encoding="utf-8")
    # The commands live outside the workspace (on PATH), so the persona cannot edit them.
    (private / "bin").mkdir()
    write_wrapper(private / "bin" / "run-twin", "run", private)
    write_wrapper(private / "bin" / "hint", "hint", private)
    write_wrapper(private / "bin" / "check", "check", private)
    write_wrapper(private / "bin" / "typing-left", "typing-left", private)

    hint_text = Path(args.hints).read_text(encoding="utf-8")
    hints = parse_hints(hint_text)
    if not hints:
        raise ValueError(f"{args.hints}: no '## Hint N' headings")
    (private / "hints.json").write_text(json.dumps(hints, indent=2) + "\n", encoding="utf-8")

    (private / "brief.md").write_text(
        render_brief(persona, minutes=minutes_budget, runs=persona["budget"]["runs"],
                     hints=persona["budget"]["hints"], max_block_runs=args.max_block_runs,
                     block_minutes=args.block_minutes, hint_titles=parse_hint_titles(hint_text),
                     check=bool(args.check_cmd), max_block_checks=args.max_block_checks,
                     overrun_factor=args.overrun_factor, renode=(workspace / "renode").is_dir()),
        encoding="utf-8",
    )
    config = build_config(Path(args.base_config), private / "brief.md", persona.get("reasoning_effort", "medium"))
    write_atomic(private / "config" / "opencode" / "opencode.json", json.dumps(config, indent=2) + "\n")

    return {
        "schema": SCHEMA_STATE, "image": args.image, "env": args.env, "lab": str(Path(args.lab).resolve()),
        "workspace": str(workspace.resolve()),
        "private": str(private.resolve()), "run_prefix": f"p-{secrets.token_hex(4)}",
        "cpu": args.cpu, "mem": args.mem, "timeout": args.timeout, "block": 1,
        "block_minutes": args.block_minutes, "block_runs": 0, "max_block_runs": args.max_block_runs,
        "runs_left": persona["budget"]["runs"], "hints_left": persona["budget"]["hints"],
        "runs": [], "hints": [], "passed": False, "session": None,
        "pace_lines": pace_lines(persona, args.block_minutes), "persona_name": persona["name"],
        "time_refusals": 0, "minutes_used": 0.0, "minutes_budget": minutes_budget,
        "overrun_factor": args.overrun_factor, "minutes_at_pass": None, "passed_in_budget": False,
        "overrun_minutes": 0.0, "end_reason": None,
        "check_cmd": args.check_cmd, "max_block_checks": args.max_block_checks, "block_checks": 0,
        "checks": [], "preflight": preflight_record,
    }


def create_session(args: argparse.Namespace, preflight_record: dict[str, Any] | None = None,
                   ) -> tuple[Path, Path, dict[str, Any], dict[str, Any], int]:
    """Create the layout for one session: its directory, state path, state, persona and block count."""
    persona = load_persona(Path(args.persona))
    # Refuse a bad base config (for example a literal apiKey) before creating anything on disk.
    build_config(Path(args.base_config), Path("brief.md"), persona.get("reasoning_effort", "medium"))
    name = f"{image_slug(args.image)}--{persona['id']}--{utc_stamp().strftime('%Y%m%dT%H%M%SZ')}"
    session_dir = Path(args.sessions_root) / name
    if session_dir.exists():
        raise FileExistsError(f"{session_dir} already exists")
    # The scenario's length (for example an 8-hour hackathon) wins over the persona's default.
    minutes = args.session_minutes or persona["budget"]["minutes"]
    if args.max_blocks:
        max_blocks = args.max_blocks
        minutes_budget = max_blocks * args.block_minutes
    else:
        minutes_budget = minutes
        max_blocks = max(1, math.ceil(minutes_budget * args.overrun_factor / args.block_minutes))
    state = prepare_session(args, persona, session_dir, max_blocks, minutes_budget, preflight_record)
    state_path = session_dir / "private" / "state.json"
    write_state(state_path, state)
    return session_dir, state_path, state, persona, max_blocks


def run_launcher(session_dir: Path, private: Path, state: dict[str, Any], block: int, message: str,
              launcher: Path, runs_dir: Path) -> dict[str, Any]:
    """Run one opencode block through the launcher and measure it."""
    block_dir = private / "blocks" / f"b{block:02d}"
    block_dir.mkdir(parents=True, exist_ok=True)
    workspace = Path(state["workspace"])
    snapshot(workspace / "firmware", block_dir / "start")
    message_file = block_dir / "message.md"
    message_file.write_text(message, encoding="utf-8")

    write_state(private / "state.json", state)
    name = f"{session_dir.name}-b{block:02d}"
    command = [str(launcher), name, str(message_file)]
    if state.get("session"):
        command += ["--session", state["session"]]
    started = time.monotonic()
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=BLOCK_TIMEOUT,
                              env=launcher_env(state))
        exit_code = proc.returncode
    except subprocess.TimeoutExpired:
        exit_code = 124
    wall = round(time.monotonic() - started, 1)
    return close_block(private, state, block, name, runs_dir, wall, exit_code)


def is_outage(record: dict[str, Any]) -> bool:
    """A block in which the model never answered: nothing was thought, typed, run or checked."""
    return (record["launcher_exit"] != 0 and not record.get("interrupted") and not any(record["tokens"].values())
            and not record["lines_changed"] and not record["runs"] and not record["checks"])


def outage_waits() -> tuple[float, ...]:
    text = os.environ.get("PERSONA_OUTAGE_WAITS")
    return OUTAGE_WAITS if text is None else tuple(float(word) for word in text.split())


def close_block(private: Path, state: dict[str, Any], block: int, name: str, runs_dir: Path,
                wall: float, exit_code: int) -> dict[str, Any]:
    """Measure a block from what it left on disk: runs, typed lines, minutes, tokens."""
    block_dir = private / "blocks" / f"b{block:02d}"
    # twin.py updated state.json during the block (runs, budgets, passed): reload it so the
    # driver never writes back a stale copy.
    fresh = json.loads((private / "state.json").read_text(encoding="utf-8"))
    state.clear()
    state.update(fresh)
    workspace = Path(state["workspace"])
    events = copy_launcher_output(name, runs_dir, block_dir)
    session, tokens, text = parse_events(events)
    if session:
        state["session"] = session
    lines_changed = pace.changed_lines(block_dir / "start", workspace / "firmware")
    allowance = pace.allowance(state.get("pace_lines"))
    rejected = allowance is not None and lines_changed > allowance
    minutes = pace.block_cost_minutes(lines_changed, state.get("pace_lines"), state["block_minutes"])
    if rejected:
        # Keep the rejected tree and restore the firmware to the block-start snapshot; the journal stays.
        snapshot(workspace / "firmware", block_dir / "rejected")
        snapshot(block_dir / "start", workspace / "firmware")
        minutes = float(state["block_minutes"])
    state["minutes_used"] = round(state["minutes_used"] + minutes, 2)
    snapshot(workspace / "firmware", block_dir / "end")
    record = {
        "n": block, "lines_changed": lines_changed, "minutes": round(minutes, 1),
        "runs": state["block_runs"], "checks": state.get("block_checks", 0), "tokens": tokens,
        "wall_seconds": wall,
        "launcher_exit": exit_code, "final_text": text,
    }
    if allowance is not None:
        record["allowance"] = allowance
        record["rejected"] = rejected
    if is_outage(record):
        refund_outage(state, record)
    return record


def refund_outage(state: dict[str, Any], record: dict[str, Any]) -> None:
    """A block without an answer took none of the persona's time."""
    state["minutes_used"] = round(state["minutes_used"] - record["minutes"], 2)
    record.update({"minutes": 0.0, "outage": True})


def copy_launcher_output(name: str, runs_dir: Path, block_dir: Path) -> list[str]:
    """Copy the launcher's event and error files into the block and return the event lines."""
    lines: list[str] = []
    for suffix in ("jsonl", "err"):
        source = runs_dir / f"{name}.{suffix}"
        if not source.exists():
            (block_dir / f"launcher.{suffix}").write_text("", encoding="utf-8")
            continue
        shutil.copyfile(source, block_dir / f"launcher.{suffix}")
        if suffix == "jsonl":
            lines = source.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines


def write_state(state_path: Path, state: dict[str, Any]) -> None:
    write_atomic(state_path, json.dumps(state, indent=2) + "\n")


def journal_tail(state: dict[str, Any]) -> str:
    path = Path(state["workspace"]) / "journal.md"
    return path.read_text(encoding="utf-8", errors="replace")[-JOURNAL_TAIL:]


def end_reason(state: dict[str, Any], record: dict[str, Any], failed_twice: bool) -> str | None:
    """Why the session stops after this block, or ``None`` to continue."""
    if state["passed"]:
        return "passed"
    if GIVE_UP in record["final_text"] or GIVE_UP in journal_tail(state):
        return "gave_up"
    if state["runs_left"] == 0:
        return "out_of_runs"
    if failed_twice:
        return "launcher_error"
    return None


def run_launcher_block(session_dir: Path, private: Path, state: dict[str, Any], block: int,
                       launcher: Path, runs_dir: Path, persona: dict[str, Any],
                       previous: dict[str, Any] | None) -> dict[str, Any]:
    state.update({"block": block, "block_runs": 0, "block_checks": 0})
    message = block_message(block, state, persona, previous)
    record = run_launcher(session_dir, private, state, block, message, launcher, runs_dir)
    write_state(private / "state.json", state)
    return record


def read_feedback(state: dict[str, Any], mode: str) -> tuple[dict[str, Any] | None, list[str]]:
    path = Path(state["workspace"]) / "feedback.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"feedback.json could not be read: {exc}"]
    if not isinstance(doc, dict):
        return None, ["feedback.json must hold one JSON object"]
    problems = feedback.validate(doc, mode)
    return (None if problems else doc), problems


def ask_feedback(session_dir: Path, state: dict[str, Any], persona: dict[str, Any], reason: str,
                 launcher: Path, runs_dir: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """Ask for feedback.json, once more if it does not validate; returns the doc and the problems."""
    mode = persona.get("mode", "solve")
    message = (f"The session is over ({reason}). Write feedback.json in the workspace, answering as "
               f"{persona['name']}, exactly in this format:\n{feedback.schema_text(mode)}")
    send_feedback_block(session_dir, state, message, launcher, runs_dir, 0)
    doc, problems = read_feedback(state, mode)
    if problems:
        retry = ("feedback.json still has problems, rewrite the whole file:\n- " + "\n- ".join(problems)
                 + "\n\n" + message)
        send_feedback_block(session_dir, state, retry, launcher, runs_dir, 1)
        doc, problems = read_feedback(state, mode)
    return doc, problems


def launcher_env(state: dict[str, Any]) -> dict[str, str]:
    """The launcher environment: the workspace and the locked-down config dir.

    The config keeps its ``{env:...}`` apiKey reference; the launcher reads the owner token
    itself, so no key is ever written to disk here.
    """
    path = f"{private_dir(state) / 'bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    return dict(os.environ, PATH=path, WORKHORSE_WT=state["workspace"],
                WORKHORSE_CFG=str(private_dir(state) / "config"), PERSONA_SESSION=str(private_dir(state).parent))


def send_feedback_block(session_dir: Path, state: dict[str, Any], text: str, launcher: Path,
                       runs_dir: Path, attempt: int) -> None:
    block_dir = private_dir(state) / "blocks" / f"feedback{attempt + 1}"
    block_dir.mkdir(exist_ok=True)
    message_file = block_dir / "message.md"
    message_file.write_text(text, encoding="utf-8")
    name = f"{session_dir.name}-fb{attempt + 1}"
    command = [str(launcher), name, str(message_file)]
    if state.get("session"):
        command += ["--session", state["session"]]
    for wait in (*outage_waits(), None):
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=BLOCK_TIMEOUT,
                                  env=launcher_env(state))
        except subprocess.TimeoutExpired:
            proc = None
        _, tokens, _ = parse_events(copy_launcher_output(name, runs_dir, block_dir))
        if proc is None or proc.returncode == 0 or any(tokens.values()) or wait is None:
            return
        time.sleep(wait)


def build_summary(session_dir: Path, persona: dict[str, Any], state: dict[str, Any], reason: str,
                  blocks: list[dict[str, Any]], doc: dict[str, Any] | None,
                  problems: list[str]) -> dict[str, Any]:
    tokens_total = {key: sum(b["tokens"][key] for b in blocks) for key in ("input", "output", "reasoning")}
    first_pass = next((run["n"] for run in state["runs"] if run.get("passed")), None)
    checked = state.get("preflight") or {}
    return {
        "schema": SCHEMA_SUMMARY, "session_id": session_dir.name,
        "persona": {"id": persona["id"], "name": persona["name"], "mode": persona.get("mode", "solve"),
                    "reasoning_effort": persona.get("reasoning_effort", "medium")},
        "image": state["image"], "end_reason": reason, "passed": state["passed"],
        "minutes_budget": state["minutes_budget"],
        "minutes_at_pass": state.get("minutes_at_pass"),
        "passed_in_budget": bool(state.get("passed_in_budget", False)),
        "overrun_minutes": round(max(0.0, state["minutes_used"] - state["minutes_budget"]), 2),
        "blocks": [{k: v for k, v in block.items() if k != "final_text"} for block in blocks],
        "blocks_rejected": sum(1 for block in blocks if block.get("rejected")),
        "runs": state["runs"], "hints": state["hints"], "checks": state.get("checks", []),
        "first_pass_run": first_pass,
        "void_runs": sum(1 for run in state["runs"] if run.get("void")),
        "outages": sum(1 for block in blocks if block.get("outage")), "reopened": state.get("reopened", []),
        "preflight": state.get("preflight"), "pilot": checked.get("pilot"),
        # What the runs really used; the preflight's digest is what its evidence was about.
        "image_digests": sorted({run["image_digest"] for run in state["runs"] if run.get("image_digest")}),
        "tokens_total": tokens_total, "wall_seconds": round(sum(b["wall_seconds"] for b in blocks), 1),
        "queue_seconds_total": round(sum(run.get("queue_seconds") or 0 for run in state["runs"]), 1),
        "feedback": doc, "feedback_problems": problems,
        "sus": feedback.sus_score(doc["sus"]) if doc and not problems else None,
    }


def write_progress(private: Path, blocks: list[dict[str, Any]], reason: str | None) -> None:
    """Keep the finished blocks and the end reason on disk, so a killed session can resume."""
    write_atomic(private / "progress.json", json.dumps({"blocks": blocks, "reason": reason}, indent=2) + "\n")


def next_reason(state: dict[str, Any], blocks: list[dict[str, Any]], max_blocks: int) -> str | None:
    """Why the session stops after its last block, or ``None`` to continue."""
    record = blocks[-1]
    answered = [b for b in blocks if not b.get("outage")]
    if record.get("outage"):
        silent = next((n for n, b in enumerate(reversed(blocks)) if not b.get("outage")), len(blocks))
        return "launcher_error" if silent > len(outage_waits()) else None
    failed = [b["launcher_exit"] != 0 and not b.get("interrupted") for b in answered[-2:]]
    reason = end_reason(state, record, len(failed) == 2 and all(failed))
    if not reason:
        factor = state.get("overrun_factor", 1.0)
        limit = state["minutes_budget"] * factor
        if state["minutes_used"] >= limit:
            reason = "out_of_time" if factor <= 1.0 else "out_of_overrun"
        elif len(answered) >= max_blocks:
            reason = "out_of_time"
    return reason


def firmware_changed(private: Path, state: dict[str, Any]) -> bool:
    """Whether the workspace firmware differs from the firmware of the last twin run."""
    firmware = Path(state["workspace"]) / "firmware"
    current = twin.firmware_digest(firmware)
    digests = []
    for run_dir in sorted((private / "runs").glob("r*")):
        path = run_dir / "firmware.sha256"
        if path.is_file():
            digests.append(path.read_text(encoding="utf-8").strip())
    return not digests or digests[-1] != current


def auto_final_run(private: Path, state: dict[str, Any]) -> bool:
    """Run the current firmware once at the end for time, outside the persona's run budget."""
    completed = subprocess.run(
        [sys.executable, str(HERE / "twin.py"), "final-run", "--session", str(private)],
        capture_output=True, text=True, timeout=BLOCK_TIMEOUT,
    )
    if completed.stdout:
        sys.stdout.write(completed.stdout)
        sys.stdout.flush()
    if completed.stderr:
        sys.stderr.write(completed.stderr)
        sys.stderr.flush()
    fresh = json.loads((private / "state.json").read_text(encoding="utf-8"))
    state.clear()
    state.update(fresh)
    return completed.returncode in (0, 1)


def drive(session_dir: Path, state: dict[str, Any], persona: dict[str, Any], blocks: list[dict[str, Any]],
          reason: str | None, max_blocks: int, launcher: Path, runs_dir: Path, results_dir: Path) -> int:
    """Run blocks until the session ends, ask for feedback, write and copy the summary."""
    private = session_dir / "private"
    silent = 0
    while not reason:
        previous = next((block for block in reversed(blocks) if not block.get("outage")), None)
        record = run_launcher_block(session_dir, private, state, len(blocks) + 1, launcher, runs_dir, persona,
                                    previous)
        blocks.append(record)
        reason = next_reason(state, blocks, max_blocks)
        write_progress(private, blocks, reason)
        silent = silent + 1 if record.get("outage") else 0
        if silent and not reason:
            time.sleep(outage_waits()[min(silent, len(outage_waits())) - 1])

    if (reason in ("out_of_time", "out_of_overrun") and state.get("overrun_factor", 1.0) > 1.0
            and firmware_changed(private, state)):
        auto_final_run(private, state)
    state["end_reason"] = reason
    state["overrun_minutes"] = round(max(0.0, state["minutes_used"] - state["minutes_budget"]), 2)
    write_state(private / "state.json", state)
    doc, problems = ask_feedback(session_dir, state, persona, reason, launcher, runs_dir)
    summary = build_summary(session_dir, persona, state, reason, blocks, doc, problems)
    write_atomic(private / "summary.json", json.dumps(summary, indent=2) + "\n")
    copy_results(session_dir, results_dir)
    print(json.dumps({"session": str(session_dir), "end_reason": reason, "passed": state["passed"]}))
    return 0


def cmd_start(args: argparse.Namespace) -> int:
    checked = None
    if not args.dry_run:  # a dry run asks no model and leaves no result
        checked = preflight.check(args.image, registry=args.registry, runs_root=args.lab_runs, pilot=args.pilot)
        print(preflight.render(checked), file=sys.stderr, flush=True)
        if not checked["ok"]:
            return 2
    session_dir, _, state, persona, max_blocks = create_session(args, checked)
    private = session_dir / "private"
    if args.dry_run:
        print(session_dir)
        print(private / "brief.md")
        return 0

    plan = {"persona": persona, "max_blocks": max_blocks, "overrun_factor": args.overrun_factor,
            "launcher": str(Path(args.launcher).resolve()),
            "runs_dir": str(Path(args.runs_dir).resolve()), "results_dir": str(Path(args.results_dir).resolve())}
    write_atomic(private / "plan.json", json.dumps(plan, indent=2) + "\n")
    write_progress(private, [], None)
    return drive(session_dir, state, persona, [], None, max_blocks, Path(args.launcher), Path(args.runs_dir),
                 Path(args.results_dir))


def reopen(private: Path) -> None:
    """Undo the end of a session that stopped on ``launcher_error``, keeping its old records.

    The old summary, state, progress and feedback blocks go to ``private/reopened/<n>/``; blocks in
    which the model never answered are refunded.
    """
    summary = json.loads((private / "summary.json").read_text(encoding="utf-8"))
    if summary["end_reason"] != "launcher_error":
        raise ValueError(f"{private.parent} ended {summary['end_reason']}: only launcher_error can be reopened")
    state = json.loads((private / "state.json").read_text(encoding="utf-8"))
    progress = json.loads((private / "progress.json").read_text(encoding="utf-8"))
    kept = private / "reopened" / str(len(state.get("reopened", [])) + 1)
    kept.mkdir(parents=True)
    for name in ("state.json", "progress.json"):
        shutil.copyfile(private / name, kept / name)
    for record in progress["blocks"]:
        if not record.get("outage") and is_outage(record):
            refund_outage(state, record)
    state.setdefault("reopened", []).append(iso_utc())
    state["end_reason"] = None
    for path in sorted((private / "blocks").glob("feedback*")):
        path.rename(kept / path.name)
    write_state(private / "state.json", state)
    write_progress(private, progress["blocks"], None)
    (private / "summary.json").rename(kept / "summary.json")


def cmd_resume(args: argparse.Namespace) -> int:
    """Continue a session whose driver was killed, or with --reopen one that ended on launcher_error."""
    session_dir = Path(args.session).resolve()
    private = session_dir / "private"
    if args.reopen and (private / "summary.json").exists():
        reopen(private)
    if (private / "summary.json").exists():
        raise ValueError(f"{session_dir} is finished (summary.json exists)")
    for name in ("state.json", "plan.json", "progress.json"):
        if not (private / name).is_file():
            raise FileNotFoundError(f"{private / name} is missing: this session cannot be resumed")
    state = json.loads((private / "state.json").read_text(encoding="utf-8"))
    plan = json.loads((private / "plan.json").read_text(encoding="utf-8"))
    progress = json.loads((private / "progress.json").read_text(encoding="utf-8"))
    state.setdefault("overrun_factor", plan.get("overrun_factor", 1.0))
    state.setdefault("minutes_at_pass", None)
    state.setdefault("passed_in_budget", False)
    state.setdefault("overrun_minutes", 0.0)
    state.setdefault("end_reason", None)
    blocks, reason = progress["blocks"], progress["reason"]
    runs_dir = Path(args.runs_dir or plan["runs_dir"])

    # A block that had started (its start snapshot exists) but has no record was cut off.
    # Charge it for what it typed and ran; its edits stay in the workspace.
    block = len(blocks) + 1
    if not reason and (private / "blocks" / f"b{block:02d}" / "start").is_dir():
        record = close_block(private, state, block, f"{session_dir.name}-b{block:02d}", runs_dir, 0.0, 130)
        record["interrupted"] = True
        blocks.append(record)
        write_state(private / "state.json", state)
        reason = next_reason(state, blocks, plan["max_blocks"])
        write_progress(private, blocks, reason)
    return drive(session_dir, state, plan["persona"], blocks, reason, plan["max_blocks"],
                 Path(args.launcher or plan["launcher"]), runs_dir, Path(args.results_dir or plan["results_dir"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    extract = sub.add_parser("extract", help="build the participant surface of an image")
    extract.add_argument("--image", required=True)
    extract.add_argument("--out", required=True)
    extract.add_argument("--lab", default=str(LAB))

    start = sub.add_parser("start", help="run one persona session")
    start.add_argument("--persona", required=True)
    start.add_argument("--image", required=True)
    start.add_argument("--surface", required=True)
    start.add_argument("--hints", required=True)
    start.add_argument("--sessions-root", required=True)
    start.add_argument("--results-dir", required=True)
    start.add_argument("--env", action="append", default=[])
    start.add_argument("--block-minutes", type=int, default=20)
    start.add_argument("--max-blocks", type=int, default=None)
    start.add_argument("--overrun-factor", type=float, default=2.0,
                       help="continue past the minute budget up to this multiple (1.0: stop at the budget)")
    start.add_argument("--max-block-runs", type=int, default=4)
    start.add_argument("--session-minutes", type=int, default=None,
                       help="session length set by the scenario (default: the persona's budget)")
    start.add_argument("--check-cmd", default=None,
                       help="shell command for `check` inside the lab image (firmware at /workspace/firmware)")
    start.add_argument("--max-block-checks", type=int, default=6)
    start.add_argument("--launcher", default=str(LAUNCHER))
    start.add_argument("--base-config", default=str(BASE_CONFIG))
    start.add_argument("--runs-dir", default=str(RUNS_DIR))
    start.add_argument("--lab", default=str(LAB))
    start.add_argument("--cpu", default="4")
    start.add_argument("--mem", default="4Gi")
    start.add_argument("--timeout", type=int, default=900)
    start.add_argument("--dry-run", action="store_true")
    preflight.add_arguments(start)

    resume = sub.add_parser("resume", help="continue a session whose driver was killed")
    resume.add_argument("--session", required=True, help="the session directory")
    resume.add_argument("--reopen", action="store_true",
                        help="also continue a session that ended launcher_error (the model was unreachable)")
    resume.add_argument("--launcher", default=None, help="default: the one the session started with")
    resume.add_argument("--runs-dir", default=None)
    resume.add_argument("--results-dir", default=None)

    args = parser.parse_args()
    try:
        if args.command == "extract":
            return cmd_extract(args)
        if args.command == "resume":
            return cmd_resume(args)
        return cmd_start(args)
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"session: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())