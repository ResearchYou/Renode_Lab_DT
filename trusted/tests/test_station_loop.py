"""The given main loop wakes on received bytes. This reads the sources: the loop needs Zephyr to run, so what it
does is shown on the cluster, by the row retry_1s (one GET a second would not finish inside the winter)."""
import re
from pathlib import Path

SOURCES = Path(__file__).resolve().parents[1] / "station/app/src"


def test_the_given_loop_sleeps_on_the_receive_semaphore() -> None:
    radio, loop = (SOURCES / "radio.c").read_text(), (SOURCES / "main.c").read_text()
    wait = re.search(r"^void radio_wait\(uint64_t us\)\n\{\n(.*?)^\}", radio, re.M | re.S)
    assert wait and "k_sem_take(&rx_sem, K_USEC(us))" in wait[1]
    assert "radio_wait(d);" in loop and "k_sleep(K_USEC(" not in loop
