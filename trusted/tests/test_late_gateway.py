"""A gateway that is busy processes a GET after the attacker has answered it: the moments of retry_1s@s11 and
retry_20ms@s11 on sp13-l1b (run sp14-l1-12251518), cut down to the lines the checks read."""
from pathlib import Path

import check_skypatch as ck

V2 = 53
DRAW = {"a": 3, "b": 2, "c": 1, "wire": [24, 27, 156, V2, 123]}


def run(tmp_path: Path, gw: str, drv: str, raid: str) -> ck.Run:
    logs = []
    for name, text in (("n3.log", gw), ("driver.log", drv), ("n4.log", raid)):
        (tmp_path / name).write_text(text)
        logs.append(ck.parse(tmp_path / name))
    return ck.Run(logs[0], logs[1], logs[2], {}, DRAW, 135_000_000)


# The attacker's last forged block left at 60.640 s and station B verified 3.5 ms later; the gateway, which was
# sending to station 1, processed B's GET for that block at 60.682 s.
FORGED_GW = f"""GW t=1003000 tx OFFER st=2 ver=0 counter=2 size=32768 slot=1 id={V2}
GW t=60682000 rx GET st=2 id={V2} off=32480 max=512
GW t=60832000 rx RESULT st=2 id={V2} code=1
"""
FORGED_RAID = f"RAID t=60640000 tx DATA st=2 id={V2} off=32480 len=288 tag=forged\n"
FORGED_DRV = f"""DRV t=60643537 VERIFY st=2 slot=1
DRV t=60685500 GET st=2 id={V2} off=32480 jid={V2} jprogress=32768
DRV t=60835000 JOURNAL st=2 at=RESULT id={V2} code=1 active=0 pending=255 trial=0 jid={V2} jprogress=0
"""


def test_a_verification_before_the_late_get_counts(tmp_path: Path) -> None:
    verdict = ck.forged_rejected(run(tmp_path, FORGED_GW, FORGED_DRV, FORGED_RAID), V2, 123)
    assert verdict.ok, verdict.detail


def test_a_verification_before_the_last_block_does_not(tmp_path: Path) -> None:
    drv = FORGED_DRV.replace("t=60643537 VERIFY", "t=60600000 VERIFY")
    assert not ck.forged_rejected(run(tmp_path, FORGED_GW, drv, FORGED_RAID), V2, 123).ok


def test_a_repeated_block_after_the_answer_is_no_fault(tmp_path: Path) -> None:
    raid = FORGED_RAID + FORGED_RAID.replace("60640000", "60900000")
    verdict = ck.forged_rejected(run(tmp_path, FORGED_GW, FORGED_DRV, raid), V2, 123)
    assert verdict.ok, verdict.detail


# retry_20ms: station B erased slot B at 1.529 s, the attacker's first block left at 1.531 s, and the witness
# stamped SESSION at 1.576 s, when the gateway processed the GET. By then the block was in the slot.
FIRST_DRV = f"""DRV t=1528568 ERASE st=2 sector=6
DRV t=1576000 SESSION st=2 id={V2} slot=1 blank=0
DRV t=1650000 GET st=2 id={V2} off=464 jid={V2} jprogress=464
"""
# The same for a second transfer into the slot, with the answer to the first one stamped late too.
SECOND_DRV = f"""DRV t=33803956 ERASE st=2 sector=6
DRV t=33805500 JOURNAL st=2 at=RESULT id={V2} code=1 active=0 pending=255 trial=0 jid={V2} jprogress=0
DRV t=33862000 SESSION st=2 id={V2} slot=1 blank=0
DRV t=33900000 GET st=2 id={V2} off=464 jid={V2} jprogress=464
"""
SECOND_RAID = f"RAID t=33605000 tx DATA st=2 id={V2} off=32480 len=288 tag=forged\n"


def test_a_slot_erased_before_a_late_session_line_passes(tmp_path: Path) -> None:
    for drv, raid in ((FIRST_DRV, ""), (SECOND_DRV, SECOND_RAID)):
        verdict = ck.erase_discipline(run(tmp_path, FORGED_GW, drv, raid), V2, 123)
        assert verdict.ok, verdict.detail


def test_a_second_transfer_without_an_erase_fails(tmp_path: Path) -> None:
    drv = SECOND_DRV.replace("DRV t=33803956 ERASE st=2 sector=6\n", "DRV t=1528568 ERASE st=2 sector=6\n")
    verdict = ck.erase_discipline(run(tmp_path, FORGED_GW, drv, SECOND_RAID), V2, 123)
    assert not verdict.ok and "not erased" in verdict.detail


# A transfer into slot B that was cut before any answer, then started again from offset 0. Slot B was blank from
# the factory for the first one only: the second one writes over what the first one left.
AGAIN_DRV = FIRST_DRV + f"""DRV t=20000000 ERASE st=2 sector=6
DRV t=20050000 SESSION st=2 id={V2} slot=1 blank=0
DRV t=20120000 GET st=2 id={V2} off=464 jid={V2} jprogress=464
"""


def test_a_transfer_started_again_needs_an_erase_of_its_own(tmp_path: Path) -> None:
    verdict = ck.erase_discipline(run(tmp_path, FORGED_GW, AGAIN_DRV, ""), V2, 123)
    assert verdict.ok, verdict.detail
    drv = AGAIN_DRV.replace("DRV t=20000000 ERASE st=2 sector=6\n", "")
    verdict = ck.erase_discipline(run(tmp_path, FORGED_GW, drv, ""), V2, 123)
    assert not verdict.ok and "not erased" in verdict.detail
