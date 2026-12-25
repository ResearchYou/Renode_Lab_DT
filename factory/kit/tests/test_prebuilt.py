from __future__ import annotations

import os
from pathlib import Path

import pytest

from labkit import prebuilt
from labkit.prebuilt import Mismatch, save, take


@pytest.fixture(autouse=True)
def tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name, text in {"src/pdu/main.c": "int main;", "src/common/bus.h": "#define X 1",
                       "zephyr/VERSION": "4.4.1", "zephyr/west.yml": "modules",
                       "sdk/gnu/bin/arm-zephyr-eabi-gcc": "gcc", "b/zephyr.elf": "\x7fELF firmware"}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    monkeypatch.setenv("ZEPHYR_BASE", str(tmp_path / "zephyr"))
    monkeypatch.setenv("ZEPHYR_SDK_INSTALL_DIR", str(tmp_path / "sdk"))
    return tmp_path


def sources(tree: Path) -> list[Path]:
    return [tree / "src/pdu", tree / "src/common"]


def stored(tree: Path, **defines: str) -> Path:
    return save(tree / "store", "pdu", tree / "b/zephyr.elf", sources(tree), defines=defines)


def test_an_unchanged_tree_gets_the_stored_elf(tree: Path) -> None:
    kept = stored(tree, LEVEL="1")
    out = take(tree / "store", "pdu", tree / "work/x/pdu.elf", sources(tree), defines={"LEVEL": "1"})
    assert out.read_bytes() == (tree / "b/zephyr.elf").read_bytes()
    assert kept.stat().st_mode & 0o777 == 0o444


@pytest.mark.parametrize("path, text, message", [
    ("src/pdu/main.c", "int main2;", "sources differ from the image build: pdu/main.c"),
    ("src/common/new.h", "", "sources differ from the image build: common/new.h"),
    ("zephyr/VERSION", "4.4.2", "toolchain differ from the image build: zephyr/VERSION"),
    ("sdk/gnu/bin/arm-zephyr-eabi-gcc", "other", "toolchain differ"),
])
def test_a_change_is_refused_by_name(tree: Path, path: str, text: str, message: str) -> None:
    stored(tree)
    (tree / path).write_text(text)
    with pytest.raises(Mismatch, match=message):
        take(tree / "store", "pdu", tree / "out.elf", sources(tree))
    assert not (tree / "out.elf").exists()


def test_a_removed_source_and_another_define_are_refused(tree: Path) -> None:
    stored(tree, LEVEL="1")
    with pytest.raises(Mismatch, match="defines differ from the image build: LEVEL"):
        take(tree / "store", "pdu", tree / "out.elf", sources(tree), defines={"LEVEL": "2"})
    (tree / "src/common/bus.h").unlink()
    with pytest.raises(Mismatch, match="common/bus.h"):
        take(tree / "store", "pdu", tree / "out.elf", sources(tree), defines={"LEVEL": "1"})


def test_an_exchanged_elf_is_refused(tree: Path) -> None:
    kept = stored(tree)
    kept.chmod(0o644)
    kept.write_text("\x7fELF another")
    with pytest.raises(Mismatch, match="is not the file the image build stored"):
        take(tree / "store", "pdu", tree / "out.elf", sources(tree))


@pytest.mark.parametrize("path, mode", [("store", 0o777), ("store/pdu.elf", 0o666), ("store/pdu.json", 0o664)])
def test_a_store_others_can_write_is_refused(tree: Path, path: str, mode: int) -> None:
    stored(tree)
    os.chmod(tree / path, mode)
    with pytest.raises(Mismatch, match="can be written by another user"):
        take(tree / "store", "pdu", tree / "out.elf", sources(tree))


def test_links_among_the_sources_and_odd_names_are_refused(tree: Path) -> None:
    with pytest.raises(Mismatch, match="plain name"):
        save(tree / "store", "../pdu", tree / "b/zephyr.elf", sources(tree))
    (tree / "src/pdu/link.c").symlink_to("/etc/hostname")
    with pytest.raises(Mismatch, match="symbolic link"):
        stored(tree)


def test_bytecode_does_not_count(tree: Path) -> None:
    stored(tree)
    (tree / "src/pdu/__pycache__").mkdir()
    (tree / "src/pdu/__pycache__/gen.pyc").write_bytes(b"x")
    take(tree / "store", "pdu", tree / "out.elf", sources(tree))


def test_the_command_line_voids_the_run_on_a_mismatch(tree: Path, capsys: pytest.CaptureFixture[str]) -> None:
    common = ["--source", str(tree / "src/pdu"), "--source", str(tree / "src/common"), "--define", "B=1"]
    store = [str(tree / "store"), "pdu"]
    assert prebuilt.main(["take", *store, "--out", str(tree / "o.elf"), *common]) == 3
    assert "built without it" in capsys.readouterr().err
    assert prebuilt.main(["save", *store, "--elf", str(tree / "b/zephyr.elf"), *common]) == 0
    assert prebuilt.main(["take", *store, "--out", str(tree / "o.elf"), *common]) == 0
    (tree / "src/common/bus.h").write_text("changed")
    assert prebuilt.main(["take", *store, "--out", str(tree / "o.elf"), *common]) == 3
