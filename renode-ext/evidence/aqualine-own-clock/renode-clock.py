#!/usr/bin/python3 -I
"""Stands where /opt/renode/renode stood; the real one is renode.real beside it.

LABKIT_CLOCK=own: run a copy of the script (and of the .resc files it includes) in which every
`mach create "X"` is `emulation CreateMachineWithClock "X"` + `mach set "X"`.  Else: arguments untouched.
"""
import os
import re
import sys

REAL = "/opt/renode/renode.real"
CS = "/opt/ownclock/OwnClock.cs"
LOG_DIR = "/workspace/output"

CREATE = re.compile(r'^(\s*)mach\s+create\s+(?:"([^"$]+)"|([A-Za-z_][\w.-]*))\s*(#.*)?$')
INCLUDE = re.compile(r'^(\s*(?:include|i)\s+)(?:@(\S+)|"([^"]+)")(\s*(?:#.*)?)$')
ANY = re.compile(r'\bmach(?:ine)?\s+create\b')


class State:
    own = False
    rewritten = 0
    left = 0
    included = False
    scripts = []
    seen = {}


def left_in(line):
    return 0 if line.lstrip().startswith(("#", "//", ":")) else len(ANY.findall(line))


def find(name, base):
    for path in (name, os.path.join(base, name), os.path.join("/opt/renode", name)):
        if os.path.isfile(path):
            return os.path.abspath(path)
    return None


def walk(path):
    """Return the path Renode should read in place of `path`."""
    if path in State.seen:
        return State.seen[path]
    State.seen[path] = path
    State.scripts.append(path)
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as fh:
        text = fh.read()
    out, changed = [], False
    for line in text.split("\n"):
        made = CREATE.match(line.rstrip("\r"))
        inc = INCLUDE.match(line.rstrip("\r"))
        if made and State.own:
            indent, name = made[1], made[2] or made[3]
            if not State.included:
                out.append(f"{indent}include @{CS}")
                State.included = True
            out += [f'{indent}emulation CreateMachineWithClock "{name}"', f'{indent}mach set "{name}"']
            State.rewritten += 1
            changed = True
            continue
        if inc:
            target = find((inc[2] or inc[3]).removeprefix("@"), os.path.dirname(path))
            if target and target.endswith(".resc"):
                new = walk(target)
                if new != target:
                    line, changed = f"{inc[1]}@{new}{inc[4]}", True
            elif target and target.endswith(".py"):
                with open(target, encoding="utf-8", errors="replace") as fh:
                    State.left += sum(left_in(x) for x in fh)
        State.left += left_in(line)
        out.append(line)
    if changed:
        stem = os.path.basename(path).removesuffix(".resc")
        new = os.path.join(os.path.dirname(path), f"{stem}.ownclock.resc")
        with open(new, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
            fh.write("\n".join(out))
        State.seen[path] = new
    return State.seen[path]


def main():
    State.own = os.environ.get("LABKIT_CLOCK") == "own"
    args = list(sys.argv[1:])
    given = False
    for at, arg in enumerate(args):
        if at and args[at - 1] in ("-e", "--execute"):
            given = True
            State.left += left_in(arg)
        elif arg.endswith(".resc") and os.path.isfile(arg):
            given = True
            new = walk(os.path.abspath(arg))
            if new != os.path.abspath(arg):
                args[at] = new
    if given:
        note = (f"ownclock: clock={'own' if State.own else 'stock'} rewritten={State.rewritten} "
                f"mach_create_left={State.left} scripts={','.join(State.scripts) or '-'}")
        print(note, file=sys.stderr, flush=True)
        try:
            with open(os.path.join(LOG_DIR, "ownclock.log"), "a", encoding="utf-8") as fh:
                fh.write(note + "\n")
        except OSError:
            pass
    os.execv(REAL, [sys.argv[0] if os.sep in sys.argv[0] else "renode", *(args if State.own else sys.argv[1:])])


if __name__ == "__main__":
    main()
