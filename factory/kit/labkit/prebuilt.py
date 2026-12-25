#!/usr/bin/env python3
"""Trusted firmware built once, in the image, and only checked in the run.

A trusted node is built from the same sources by the same compiler in every run, about 31 s on one
CPU. In the Dockerfile, after the sources are copied::

    west build ... -d /tmp/b /workspace/harness/pdu
    python3 -P -m labkit.prebuilt save /opt/prebuilt pdu --elf /tmp/b/zephyr/zephyr.elf \\
        --source /workspace/harness/pdu --source /workspace/harness/common --define BOARD=stm32f4_disco

In the run script, as root, in place of that build::

    python3 -P -m labkit.prebuilt take /opt/prebuilt pdu --out "$WORK/pdu.elf" \\
        --source /workspace/harness/pdu --source /workspace/harness/common --define BOARD=stm32f4_disco

``take`` refuses (exit code 3: the run is void) when the sources, the toolchain, a define or the ELF
is not what ``save`` saw, or when somebody but the owner of the process could have written it. Name
every directory the build reads and every option it gets as ``--define``: what is not named is not
checked. A value drawn per run (a seed, a phase) must not be compiled in; write it to flash instead.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
from pathlib import Path
from typing import Iterable, Mapping, Sequence

SCHEMA = "labkit-prebuilt/1"
VOID = 3
SKIP = ("__pycache__",)


class Mismatch(RuntimeError):
    """The stored firmware may not be used."""


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def source_files(sources: Sequence[Path | str]) -> dict[str, str]:
    """``<directory name>/<path>`` to sha256, for every file below the source directories."""
    files: dict[str, str] = {}
    for source in map(Path, sources):
        if not source.is_dir():
            raise Mismatch(f"{source} is not a directory")
        for path in sorted(source.rglob("*")):
            name = f"{source.name}/{path.relative_to(source)}"
            if any(part in SKIP for part in path.relative_to(source).parts):
                continue
            if path.is_symlink():
                raise Mismatch(f"{path} is a symbolic link: what it points to would not be checked")
            if path.is_file():
                if name in files:
                    raise Mismatch(f"two source directories hold {name}")
                files[name] = _sha256(path)
    if not files:
        raise Mismatch("no source files")
    return files


def toolchain(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """What identifies compiler and Zephyr: version files, the module manifest, the compiler binary."""
    env = os.environ if env is None else env
    zephyr = Path(env.get("ZEPHYR_BASE", "/opt/zephyrproject/zephyr"))
    sdk = Path(env.get("ZEPHYR_SDK_INSTALL_DIR", "/opt/zephyr-sdk"))
    found = {"zephyr/VERSION": zephyr / "VERSION", "zephyr/west.yml": zephyr / "west.yml",
             "sdk/sdk_version": sdk / "sdk_version"}
    found |= {f"sdk/{path.name}": path for path in sdk.glob("**/bin/arm-zephyr-eabi-gcc")}
    result = {name: _sha256(path) for name, path in found.items() if path.is_file()}
    if "zephyr/VERSION" not in result or "sdk/arm-zephyr-eabi-gcc" not in result:
        raise Mismatch(f"no Zephyr toolchain at {zephyr} and {sdk}")
    return result


def _only_owner_writes(path: Path) -> None:
    """The file and every directory above it belong to root or to us, and nobody else may write."""
    for entry in (path, *path.parents):
        info = entry.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise Mismatch(f"{entry} is a symbolic link")
        sticky = stat.S_ISDIR(info.st_mode) and info.st_mode & stat.S_ISVTX
        if info.st_uid not in (0, os.geteuid()) or (info.st_mode & 0o022 and not sticky):
            raise Mismatch(f"{entry} can be written by another user")


def _record(sources: Sequence[Path | str], defines: Mapping[str, str],
            env: Mapping[str, str] | None) -> dict[str, dict[str, str]]:
    return {"sources": source_files(sources), "toolchain": toolchain(env), "defines": dict(defines)}


def _paths(store: Path | str, name: str) -> tuple[Path, Path]:
    if not name or name != Path(name).name or name.startswith("."):
        raise Mismatch(f"{name!r} must be a plain name")
    base = Path(store).resolve()
    return base / f"{name}.elf", base / f"{name}.json"


def save(store: Path | str, name: str, elf: Path | str, sources: Sequence[Path | str], *,
         defines: Mapping[str, str] | None = None, env: Mapping[str, str] | None = None) -> Path:
    """Keep ``elf`` in ``store`` with the hashes of what it was built from. For the image build."""
    target, note = _paths(store, name)
    if Path(elf).read_bytes()[:4] != b"\x7fELF":
        raise Mismatch(f"{elf} is not an ELF file")
    record = _record(sources, defines or {}, env)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.parent.chmod(0o755)
    for path in (target, note):
        path.unlink(missing_ok=True)
    shutil.copyfile(elf, target)
    note.write_text(json.dumps({"schema": SCHEMA, "elf": _sha256(target), **record}, indent=1) + "\n", encoding="utf-8")
    for path in (target, note):
        path.chmod(0o444)
    return target


def take(store: Path | str, name: str, out: Path | str, sources: Sequence[Path | str], *,
         defines: Mapping[str, str] | None = None, env: Mapping[str, str] | None = None) -> Path:
    """Copy the stored ELF to ``out``, or raise ``Mismatch`` with the first things that differ."""
    target, note = _paths(store, name)
    for path in (target, note):
        if not path.is_file():
            raise Mismatch(f"{path} is missing: the image was built without it")
        _only_owner_writes(path)
    saved = json.loads(note.read_text(encoding="utf-8"))
    if saved.get("schema") != SCHEMA:
        raise Mismatch(f"{note} has schema {saved.get('schema')!r}, not {SCHEMA}")
    for part, now in _record(sources, defines or {}, env).items():
        then = saved.get(part, {})
        changed = [key for key in sorted(now.keys() | then.keys()) if now.get(key) != then.get(key)]
        if changed:
            raise Mismatch(f"{name}: {part} differ from the image build: {', '.join(changed[:5])}"
                           + (f" and {len(changed) - 5} more" if len(changed) > 5 else ""))
    data = target.read_bytes()
    if hashlib.sha256(data).hexdigest() != saved.get("elf"):
        raise Mismatch(f"{target} is not the file the image build stored")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return out


def _defines(items: Iterable[str]) -> dict[str, str]:
    pairs = [item.partition("=") for item in items]
    if any(not equals for _, equals, _ in pairs):
        raise Mismatch("--define needs NAME=VALUE")
    return {key: value for key, _, value in pairs}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Keep trusted firmware in the image; check it in the run.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command, text in (("save", "image build: store an ELF"), ("take", "run: check and copy it; exit code 3 = void")):
        sub = commands.add_parser(command, help=text)
        sub.add_argument("store", type=Path)
        sub.add_argument("name")
        sub.add_argument("--elf" if command == "save" else "--out", dest="path", type=Path, required=True)
        sub.add_argument("--source", type=Path, action="append", required=True, help="a directory the build reads")
        sub.add_argument("--define", action="append", default=[], metavar="NAME=VALUE", help="an option of the build")
    args = parser.parse_args(argv)
    try:
        act = save if args.command == "save" else take
        print(f"prebuilt {args.name}: {act(args.store, args.name, args.path, args.source, defines=_defines(args.define))}")
    except (Mismatch, OSError, ValueError) as error:
        print(f"prebuilt: {error}", file=sys.stderr)
        return VOID
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
