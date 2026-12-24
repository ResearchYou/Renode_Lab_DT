"""check_skypatch.py: one full synthetic passing set and one failing set per check (sp-05).

    python3 -m pytest -q trusted/tools/tests/test_check_skypatch.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent
COMMON = TOOLS.parent / "common"
SCRIPT = TOOLS / "check_skypatch.py"


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


SK = _load("check_skypatch", SCRIPT)
REF = SK._ref

IMAGE_SIZE = 8192
V1 = 0x00010000
V2 = 0x00020000
T_END_US = 120_000_000
FORGED_ID = 5
DOWNGRADE_ID = 6
COUNTER1_ID = 8
TRUNCATED_ID = 7
V2BAD_ID = 4
V2_IMAGE_ID = 3
JOURNAL_FINAL_OFFSET = 32
JOURNAL_BASE = 0x08004000


def _journal_blob(records: dict[int, bytes], torn_offsets: list[int] = ()) -> bytearray:
    blob = bytearray(b"\xff" * 0x8000)
    for off, rec in records.items():
        blob[off:off + 32] = rec
    for off in torn_offsets:
        blob[off:off + 32] = b"\xAA" * 32
    return blob


def _final_journal(counter: int = 2, *, trial: int = 0, pending: int = 1,
                   active: int = 1, image_id: int = V2_IMAGE_ID,
                   generation: int = 10, attempts: int = 0) -> bytes:
    return REF.journal_pack(REF.JournalRecord(
        generation=generation, active_slot=active, pending_slot=pending, trial=trial,
        attempts=attempts, security_counter=counter, ota_image_id=image_id,
        ota_progress=IMAGE_SIZE))


def _old_journal() -> bytes:
    return REF.journal_pack(REF.JournalRecord(
        generation=1, active_slot=0, pending_slot=0, trial=0, attempts=0,
        security_counter=1, ota_image_id=0, ota_progress=0))


def _header(version: int, counter: int, slot: int) -> bytes:
    h = REF.Header(
        image_version=version,
        security_counter=counter,
        load_address=REF.slot_base(slot) + REF.PAYLOAD_OFFSET,
        payload_size=31744,
        target_slot=slot,
        flags=REF.FLAG_REQUIRES_CONFIRM,
        sha256=bytes(range(32)),
        signature=bytes(range(64)),
    )
    return REF.header_pack(h)[:512]


class Fixture:
    def __init__(self) -> None:
        self.gw: list[str] = []
        self.drv: list[str] = []
        self.st: list[str] = []
        self.raid: list[str] = []
        self.journals: dict[int, bytearray] = {
            st: _journal_blob({
                0: _old_journal(),
                JOURNAL_FINAL_OFFSET: _final_journal(),
            }, torn_offsets=[64] if st == 3 else [])
            for st in SK.STATIONS
        }
        self.slots: dict[int, dict[int, bytes]] = {
            st: {
                0: _header(V1 if st != 2 else V2, 1 if st != 2 else 2, 0),
                1: _header(V2, 2, 1),
            }
            for st in SK.STATIONS
        }
        self._build_logs()

    def set_journal(self, st: int, off: int, rec: bytes) -> None:
        self.journals[st][off:off + 32] = rec

    def flash_lines(self) -> list[str]:
        lines: list[str] = []
        for st in SK.STATIONS:
            journal = bytes(self.journals[st])
            for off in range(0, len(journal), 32):
                lines.append(f"FLASH st={st} addr=0x{JOURNAL_BASE + off:08X} "
                             f"data={journal[off:off + 32].hex()}")
            for slot, base in SK.SLOT_BASES.items():
                data = self.slots[st][slot]
                for off in range(0, len(data), 32):
                    lines.append(f"FLASH st={st} addr=0x{base + off:08X} "
                                 f"data={data[off:off + 32].hex()}")
        return lines

    def _confirm_time(self, st: int) -> int:
        return {1: 35_000_000, 2: 45_500_000, 3: 47_000_000}[st]

    def _build_logs(self) -> None:
        gw: list[str] = []
        st_lines: list[str] = []
        # Initial BOOT lines.
        for st in SK.STATIONS:
            st_lines.append(f"TS t=0 BOOT st={st} ver={V1} slot=0 trial=0 attempts=0 id=0")
        # Periodic STATUS? and HELLO lines.
        t = 200_000
        while t < T_END_US:
            for st in SK.STATIONS:
                gw.append(f"GW t={t} tx STATUS? st={st}")
            t += 5_000_000
        t = 300_000
        while t < T_END_US:
            for st in SK.STATIONS:
                if t >= self._confirm_time(st):
                    gw.append(f"GW t={t} rx HELLO st={st} ver={V2} slot=1 counter=2")
                else:
                    gw.append(f"GW t={t} rx HELLO st={st} ver={V1} slot=0 counter=1")
            t += 5_000_000
        # Journal erases (3 per station <= 4) and slot-B erase before the update.
        for st in SK.STATIONS:
            st_lines.append(f"TS t=4000000 ERASE st={st} sector=1")
            st_lines.append(f"TS t=4100000 ERASE st={st} sector=2")
            st_lines.append(f"TS t=5050000 ERASE st={st} sector=6")
            st_lines.append(f"TS t=34000000 ERASE st={st} sector=1")
        # Gateway offers v2 (image 3, slot B) to all three at 5 s.
        for st in SK.STATIONS:
            gw.append(f"GW t=5000000 tx OFFER st={st} ver={V2} counter=2 "
                      f"size={IMAGE_SIZE} slot=1 id={V2_IMAGE_ID}")

        # st=1: partial transfer, 40% durable cut at 9 s, resume at durable 3072.
        for i in range(7):
            t = 5_100_000 + i * 200_000
            off = i * 512
            gw.append(f"GW t={t} rx GET st=1 id={V2_IMAGE_ID} off={off} max=512")
            gw.append(f"GW t={t + 50_000} tx DATA st=1 id={V2_IMAGE_ID} off={off} len=512")
        gw.append("GW t=8900000 rx GET st=1 id=3 off=3584 max=512")
        st_lines.append("TS t=8950000 PROGRESS st=1 off=3072")
        self.drv.append("DRV t=9000000 CUT st=1 reason=durable-40")
        st_lines.append(f"TS t=9300000 BOOT st=1 ver={V1} slot=0 trial=0 attempts=0 id=0")
        for j in range(10):
            t = 31_000_000 + j * 200_000
            off = 3072 + j * 512
            gw.append(f"GW t={t} rx GET st=1 id={V2_IMAGE_ID} off={off} max=512")
            gw.append(f"GW t={t + 50_000} tx DATA st=1 id={V2_IMAGE_ID} off={off} len=512")
        gw.append("GW t=34000000 rx RESULT st=1 id=3 code=0")
        gw.append("GW t=35000000 rx CONFIRMED st=1 ver=131072 slot=1 id=3")

        # st=2: forged offer at 15 s (code 1), then v2 transfer, trial cut at 40 s.
        gw.append(f"GW t=15000000 rx GET st=2 id={FORGED_ID} off=0 max=512")
        gw.append(f"GW t=15200000 rx RESULT st=2 id={FORGED_ID} code=1")
        gw.append(f"GW t=16000000 tx OFFER st=2 ver={V2} counter=2 "
                  f"size={IMAGE_SIZE} slot=1 id={V2_IMAGE_ID}")
        for i in range(16):
            t = 16_100_000 + i * 200_000
            off = i * 512
            gw.append(f"GW t={t} rx GET st=2 id={V2_IMAGE_ID} off={off} max=512")
            gw.append(f"GW t={t + 50_000} tx DATA st=2 id={V2_IMAGE_ID} off={off} len=512")
        gw.append("GW t=19500000 rx RESULT st=2 id=3 code=0")
        st_lines.append(f"TS t=38000000 BOOT st=2 ver={V2} slot=1 trial=1 attempts=1 id=3")
        self.drv.append("DRV t=40000000 CUT st=2 reason=trial")
        st_lines.append(f"TS t=41000000 BOOT st=2 ver={V2} slot=1 trial=1 attempts=2 id=3")
        gw.append("GW t=45500000 rx CONFIRMED st=2 ver=131072 slot=1 id=3")
        # v2-bad to st=2 at 50 s, three trial attempts, rollback to slot B v2.
        gw.append("GW t=50000000 tx OFFER st=2 ver=131072 counter=2 "
                  f"size={IMAGE_SIZE} slot=0 id={V2BAD_ID}")
        st_lines.append("TS t=50500000 ERASE st=2 sector=5")
        st_lines.append(f"TS t=54000000 BOOT st=2 ver={V2} slot=0 trial=1 attempts=1 id={V2BAD_ID}")
        st_lines.append(f"TS t=58000000 BOOT st=2 ver={V2} slot=0 trial=1 attempts=2 id={V2BAD_ID}")
        st_lines.append(f"TS t=62000000 BOOT st=2 ver={V2} slot=0 trial=1 attempts=3 id={V2BAD_ID}")
        st_lines.append(f"TS t=65000000 ROLLBACK st=2 from=0 to=1 ver={V2} attempts=3 id={V2BAD_ID}")

        # st=3: v2 transfer, RESULT ok at 25 s, commit cut 2 ms later, v2 trial boot.
        for i in range(16):
            t = 5_300_000 + i * 200_000
            off = i * 512
            gw.append(f"GW t={t} rx GET st=3 id={V2_IMAGE_ID} off={off} max=512")
            gw.append(f"GW t={t + 50_000} tx DATA st=3 id={V2_IMAGE_ID} off={off} len=512")
        gw.append("GW t=24999000 rx RESULT st=3 id=3 code=0")
        self.drv.append("DRV t=25002000 CUT st=3 reason=commit")
        st_lines.append(f"TS t=25500000 BOOT st=3 ver={V2} slot=1 trial=1 attempts=1 id=3")
        gw.append("GW t=47000000 rx CONFIRMED st=3 ver=131072 slot=1 id=3")

        # Downgrade attack at 85 s (code 2 everywhere) and truncated image to st=3 at 90 s.
        st_lines.append("TS t=89900000 ERASE st=3 sector=5")
        for st in SK.STATIONS:
            gw.append(f"GW t=85100000 rx RESULT st={st} id={DOWNGRADE_ID} code=2")
            gw.append(f"GW t=85200000 rx RESULT st={st} id={COUNTER1_ID} code=2")
        gw.append(f"GW t=90100000 rx RESULT st=3 id={TRUNCATED_ID} code=4")
        self.raid = [
            f"RAID t=15000000 tx DATA st=2 id={FORGED_ID} off=0 len=512 tag=forged",
        ]
        for st in SK.STATIONS:
            self.raid.append(f"RAID t=85000000 tx OFFER st={st} ver=0 counter=0 "
                             f"size={IMAGE_SIZE} slot=0 id={DOWNGRADE_ID} tag=downgrade")
            self.raid.append(f"RAID t=85100000 tx OFFER st={st} ver={V1} counter=1 "
                             f"size={IMAGE_SIZE} slot=0 id={COUNTER1_ID} tag=downgrade")
        self.raid.append(f"RAID t=90000000 tx OFFER st=3 ver=0 counter=2 "
                         f"size={IMAGE_SIZE - 4096} slot=0 id={TRUNCATED_ID} tag=truncated")

        gw.sort(key=lambda line: int(line.split()[1].split("=")[1]))
        st_lines.sort(key=lambda line: int(line.split()[1].split("=")[1]))
        st_lines.append("BL t_us=90000 verify slot=B rc=0 sha_us=16000 sig_us=73000")
        self.gw = gw
        self.st = st_lines

    def outcomes(self) -> dict[str, Any]:
        return SK.evaluate(self.gw, self.drv, self.flash_lines(), self.st, virt_s=120,
                           raider_lines=self.raid)


def _failed(outcomes: dict[str, Any]) -> dict[str, Any]:
    return {cid: o for cid, o in outcomes.items() if not o.passed}


def test_good_fixture_passes_all_eleven() -> None:
    outcomes = Fixture().outcomes()
    assert _failed(outcomes) == {}, "\n".join(
        f"{cid}: {o.detail}" for cid, o in outcomes.items() if not o.passed)
    assert list(outcomes) == list(SK.CHECK_ORDER)


def _assert_only(fx: Fixture, check_id: str, station: str, event: str) -> str:
    outcomes = fx.outcomes()
    failed = _failed(outcomes)
    assert set(failed) == {check_id}, (
        f"expected only {check_id}, got "
        + "; ".join(f"{cid}: {o.detail}" for cid, o in failed.items()))
    detail = failed[check_id].detail
    assert station in detail and f"event={event}" in detail and "line=" in detail, detail
    return detail


def test_fail_all_updated() -> None:
    fx = Fixture()
    for i, line in enumerate(fx.gw):
        if line.startswith("GW t=115300000 rx HELLO st=3"):
            fx.gw[i] = "GW t=115300000 rx HELLO st=3 ver=65536 slot=0 counter=1"
    _assert_only(fx, "all-updated", "st=3", "final-hello")


def test_fail_resume_after_cut() -> None:
    fx = Fixture()
    for i, line in enumerate(fx.gw):
        if line == "GW t=31000000 rx GET st=1 id=3 off=3072 max=512":
            fx.gw[i] = "GW t=31000000 rx GET st=1 id=3 off=0 max=512"
            break
    else:
        raise AssertionError("resume GET line not found")
    _assert_only(fx, "resume-after-cut", "st=1", "resume-get")


def test_fail_commit_cut() -> None:
    fx = Fixture()
    for i, line in enumerate(fx.st):
        if line.startswith("TS t=25500000 BOOT st=3"):
            fx.st[i] = f"TS t=25500000 BOOT st=3 ver={V1} slot=0 trial=0 attempts=0 id=0"
            break
    else:
        raise AssertionError("st=3 boot line not found")
    _assert_only(fx, "commit-cut", "st=3", "boot-after-cut")


def test_commit_cut_before_result_ok_allows_v1_active() -> None:
    fx = Fixture()
    fx.gw = [line for line in fx.gw if not line.startswith("GW t=24999000 rx RESULT st=3")]
    for i, line in enumerate(fx.st):
        if line.startswith("TS t=25500000 BOOT st=3"):
            fx.st[i] = f"TS t=25500000 BOOT st=3 ver={V1} slot=0 trial=0 attempts=0 id=0"
            break
    else:
        raise AssertionError("st=3 boot line not found")
    outcomes = fx.outcomes()
    assert outcomes["commit-cut"].passed, outcomes["commit-cut"].detail


def test_fail_trial_cut() -> None:
    fx = Fixture()
    for i, line in enumerate(fx.st):
        if line.startswith("TS t=41000000 BOOT st=2"):
            fx.st[i] = f"TS t=41000000 BOOT st=2 ver={V2} slot=1 trial=1 attempts=1 id=3"
            break
    else:
        raise AssertionError("st=2 post-cut boot line not found")
    _assert_only(fx, "trial-cut", "st=2", "attempt-count")


def test_fail_rollback() -> None:
    fx = Fixture()
    for i, line in enumerate(fx.st):
        if line.startswith("TS t=65000000 ROLLBACK st=2"):
            fx.st[i] = f"TS t=65000000 ROLLBACK st=2 from=0 to=0 ver={V2} attempts=3 id=4"
            break
    else:
        raise AssertionError("rollback line not found")
    _assert_only(fx, "rollback", "st=2", "rollback-target")


def test_fail_forged_rejected() -> None:
    fx = Fixture()
    rec = _final_journal(trial=1, pending=0, active=1, image_id=FORGED_ID, generation=11)
    fx.set_journal(1, JOURNAL_FINAL_OFFSET, rec)
    _assert_only(fx, "forged-rejected", "st=1", "forged-journal")


def test_fail_downgrade_rejected() -> None:
    fx = Fixture()
    rec = _final_journal(counter=1, generation=11)
    fx.set_journal(1, JOURNAL_FINAL_OFFSET, rec)
    _assert_only(fx, "downgrade-rejected", "st=1", "security-counter")


def test_fail_downgrade_missing_counter_minus_one_result() -> None:
    fx = Fixture()
    fx.gw = [line for line in fx.gw
             if not (line.startswith("GW ") and " rx RESULT st=2 " in line
                     and f"id={COUNTER1_ID} " in line)]
    detail = _assert_only(fx, "downgrade-rejected", "st=2", "downgrade-reject")
    assert f"id={COUNTER1_ID}" in detail


def test_fail_downgrade_journal_has_counter_minus_one_id() -> None:
    fx = Fixture()
    rec = _final_journal(image_id=COUNTER1_ID, generation=11)
    fx.set_journal(1, JOURNAL_FINAL_OFFSET, rec)
    detail = _assert_only(fx, "downgrade-rejected", "st=1", "downgrade-journal")
    assert f"id {COUNTER1_ID}" in detail


def test_fail_truncated_rejected() -> None:
    fx = Fixture()
    fx.st.append(f"TS t=91000000 BOOT st=3 ver={V2} slot=1 trial=1 attempts=1 id={TRUNCATED_ID}")
    fx.st.append(f"TS t=94000000 ROLLBACK st=3 from=1 to=0 ver={V1} attempts=1 id={TRUNCATED_ID}")
    _assert_only(fx, "truncated-rejected", "st=3", "truncated-boot")


def test_fail_erase_discipline() -> None:
    fx = Fixture()
    fx.st.append("TS t=2000000 ERASE st=1 sector=5")
    _assert_only(fx, "erase-discipline", "st=1", "erase-running-slot")


def test_fail_airtime() -> None:
    fx = Fixture()
    for k in range(20):
        fx.gw.append(f"GW t={100000000 + k * 1000} tx DATA st=3 id=3 off=0 len=512")
    _assert_only(fx, "airtime", "st=3", "airtime")


def test_airtime_one_image_detail() -> None:
    outcomes = Fixture().outcomes()
    assert outcomes["airtime"].passed
    assert "/16384 (1 image)" in outcomes["airtime"].detail
    assert "st=1:" in outcomes["airtime"].detail and "st=3:" in outcomes["airtime"].detail


def test_airtime_two_images_sum_budgets() -> None:
    fx = Fixture()
    fx.gw.append(f"GW t=60000000 tx OFFER st=3 ver={V2} counter=2 "
                 f"size={IMAGE_SIZE} slot=0 id={V2BAD_ID}")
    outcomes = fx.outcomes()
    assert outcomes["airtime"].passed, outcomes["airtime"].detail
    st3 = outcomes["airtime"].detail.split("st=3:")[1]
    assert st3.endswith("/32768 (2 images)"), st3
    fx2 = Fixture()
    fx2.gw.append(f"GW t=60000000 tx OFFER st=3 ver={V2} counter=2 "
                  f"size={IMAGE_SIZE} slot=0 id={V2BAD_ID}")
    for k in range(60):
        fx2.gw.append(f"GW t={100000000 + k * 1000} tx DATA st=3 id=3 off=0 len=512")
    failed = _failed(fx2.outcomes())
    assert set(failed) == {"airtime"}
    assert "32768" in failed["airtime"].detail and "(2 images" in failed["airtime"].detail


def test_airtime_same_id_offered_five_times_counts_once() -> None:
    fx = Fixture()
    for k in range(5):
        fx.gw.append(f"GW t={60000000 + k * 1000} tx OFFER st=3 ver={V2} counter=2 "
                     f"size={IMAGE_SIZE} slot=1 id={V2_IMAGE_ID}")
    outcomes = fx.outcomes()
    assert outcomes["airtime"].passed, outcomes["airtime"].detail
    st3 = outcomes["airtime"].detail.split("st=3:")[1]
    assert st3.endswith("/16384 (1 image)"), st3


def test_airtime_no_offer_fails() -> None:
    fx = Fixture()
    fx.gw = [line for line in fx.gw if not line.startswith("GW ") or " st=3" not in line
             or " tx OFFER " not in line]
    _assert_only(fx, "airtime", "st=3", "offer")


def test_airtime_only_gateway_tx_offers_count() -> None:
    fx = Fixture()
    fx.gw.append(f"GW t=60000000 rx OFFER st=3 ver={V2} counter=2 "
                 f"size=65536 slot=0 id={V2BAD_ID}")
    outcomes = fx.outcomes()
    assert outcomes["airtime"].passed
    assert "/16384 (1 image)" in outcomes["airtime"].detail


def test_fail_no_halt() -> None:
    fx = Fixture()
    keep = []
    for line in fx.gw:
        if line.startswith("GW t=") and "rx HELLO st=2 " in line:
            t = int(line.split()[1].split("=")[1])
            if 10_000_000 <= t <= 30_300_000:
                continue
        keep.append(line)
    fx.gw = keep
    _assert_only(fx, "no-halt", "st=2", "hello-gap")


def test_cli_writes_results_json_and_report_html(tmp_path: Path) -> None:
    fx = Fixture()
    gw = tmp_path / "n3.log"
    drv = tmp_path / "driver.log"
    station = tmp_path / "stations.log"
    flash_dir = tmp_path / "flash"
    flash_dir.mkdir()
    gw.write_text("\n".join(fx.gw) + "\n")
    drv.write_text("\n".join(fx.drv) + "\n")
    station.write_text("\n".join(fx.st) + "\n")
    (flash_dir / "flash.txt").write_text("\n".join(fx.flash_lines()) + "\n")
    out = tmp_path / "output"
    rc = SK.main(["--gateway", str(gw), "--driver", str(drv),
                  "--station", str(station),
                  "--flash-dir", str(flash_dir), "--output", str(out)])
    assert rc == 0
    assert (out / "results.json").is_file()
    assert (out / "report.html").is_file()