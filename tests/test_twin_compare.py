"""trusted/tools/twin_compare.py: a run against itself differs in nothing, a changed one is found."""
import shutil

import twin_compare

LOGS = {
    "scada": "10 CONNECTED conn=1 attempt=1 took=200\n20 TX n=1 adus=1 ev=mixed conn=1 hex=aa\n"
             "520 RX n=1 ev=mixed conn=1 again=0 len=1 hex=aa\n",
    "panel": "", "rack": "",
    "fridge": "100 REQ txn=1 rule=1 silence=6500 act=normal\n300 TX end=800 gap=500 txn=1 rule=1 parts=2 n=9 hex=aa\n",
}


def write(where, logs):
    where.mkdir()
    for name, text in logs.items():
        (where / f"{name}.log").write_text(text)


def test_compare(tmp_path):
    write(tmp_path / "board", LOGS)
    shutil.copytree(tmp_path / "board", tmp_path / "same")
    lines = twin_compare.compare([(tmp_path / "board", tmp_path / "same")])
    assert [line.split()[-2:] for line in lines if " ALL " in line] == [["0", "0"]] * 4
    changed = dict(LOGS, scada=LOGS["scada"].replace("520 RX", "3520 RX").replace("len=1 hex=aa", "len=1 hex=ab"))
    write(tmp_path / "twin", changed)
    lines = twin_compare.compare([(tmp_path / "board", tmp_path / "twin")])
    assert "tx_rx    ALL             1    3000    3000" in lines
    assert any("other bytes: n=[1]" in line for line in lines)
