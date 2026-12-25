"""The attacker's main loop on the host, with stand-ins for Zephyr: a virtual clock and frames from the stations."""
import mmap
import re
import shutil
import subprocess
from pathlib import Path

import pytest

TRUSTED = Path(__file__).resolve().parents[1]

KERNEL = r"""
#include <stdint.h>
#include <stdarg.h>
#include <string.h>
#define ARG_UNUSED(x) (void)(x)
#define DEVICE_DT_GET(x) ((const struct device *)0)
#define DT_NODELABEL(x) 0
#define K_SEM_DEFINE(n, a, b) int n
#define K_THREAD_STACK_DEFINE(n, s) char n[1]
#define K_THREAD_STACK_SIZEOF(n) 1
#define K_PRIO_PREEMPT(x) 0
#define K_NO_WAIT 0
#define K_USEC(x) (x)
#define K_TICKS(x) 0
struct device { int unused; };
struct k_msgq { int unused; };
struct k_thread { int unused; };
#define k_msgq_init(q, b, s, n) (void)(q)
#define k_msgq_put(q, m, t) (puts(((struct log_msg *)(m))->text), 0)
#define k_msgq_get(q, m, t) 1
#define k_thread_create(t, s, z, e, a, b, c, p, o, d) (void)(t), (void)(e)
#define k_sleep(t) ((void)0)
#define uart_irq_callback_user_data_set(d, h, u) ((void)(h), 0)
#define uart_irq_rx_enable(d) ((void)0)
#define uart_irq_update(d) 0
#define uart_irq_rx_ready(d) 0
#define uart_fifo_read(d, b, n) 0
#define uart_poll_out(d, c) ((void)(c))
int puts(const char *);
int printk(const char *, ...);
int64_t k_uptime_get(void);
int k_sem_take(int *sem, int64_t timeout_us);
static inline void k_sem_give(int *sem) { (void)sem; }
"""

# Station 2 is B: on trial until 8 s, when it answers code 3, and code 2 after. Stations 1 and 3 answer code 2 at once.
HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#define main raider_main
#include "%s"
#undef main

static int64_t now_ms;
static uint8_t asked; /* stations that have an old offer to answer */

int64_t k_uptime_get(void) { return now_ms; }
int printk(const char *fmt, ...) { (void)fmt; return 0; }

static void say(uint8_t st, uint8_t type, const uint8_t *payload, size_t len)
{
    struct sp_frame f = {.dst = SP_ADDR_GATEWAY, .src = st, .type = type, .len = len, .payload = payload};

    now_us = (uint64_t)now_ms * 1000u;
    handle_frame(&f);
}

int k_sem_take(int *sem, int64_t timeout_us)
{
    uint8_t p[16];
    static int confirmed;

    (void)sem;
    (void)timeout_us;
    now_ms += 500;
    for (uint8_t st = 1u; st <= 3u && !confirmed; st++) {
        struct sp_confirmed c = {.version = 2u, .slot = 1u, .image_id = 9u};

        say(st, SP_T_CONFIRMED, p, sp_confirmed_pack(&c, p));
    }
    confirmed = 1;
    for (uint8_t st = 1u; st <= 3u; st++) {
        struct sp_result r = {.image_id = draw.id_downgrade,
                              .code = (st == 2u && now_ms < 8000) ? 3u : 2u};

        if (now_ms %% 1000 == 0 && now_ms < 14000) {
            printf("ANSWER t=%%u st=%%u code=%%u\n", (unsigned)now_ms * 1000u, st, r.code);
            say(st, SP_T_RESULT, p, sp_result_pack(&r, p));
        }
    }
    if (now_ms >= 16000) {
        exit(0);
    }
    return 0;
}

int main(void)
{
    struct sp_draw *d;
    char *flash = mmap((void *)0x08080000, 0x80000, PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);

    if (flash == MAP_FAILED) {
        return 77;
    }
    setvbuf(stdout, NULL, _IONBF, 0);
    d = (struct sp_draw *)(uintptr_t)SP_DRAW_ADDR;
    d->magic = SP_DRAW_MAGIC;
    d->station_a = 1u;
    d->station_b = 2u;
    d->station_c = 3u;
    d->id_downgrade = 140u;
    return raider_main();
}
"""


@pytest.fixture(scope="module")
def log(tmp_path_factory: pytest.TempPathFactory) -> str:
    cc = shutil.which("cc")
    if not cc or not hasattr(mmap, "MAP_PRIVATE"):
        pytest.skip("no host compiler")
    work = tmp_path_factory.mktemp("raider")
    (work / "zephyr/drivers").mkdir(parents=True)
    (work / "zephyr/kernel.h").write_text(KERNEL)
    for name in ("device.h", "irq.h", "drivers/uart.h"):
        (work / "zephyr" / name).write_text("")
    (work / "harness.c").write_text(HARNESS % (TRUSTED / "raider/src/main.c"))
    sources = [TRUSTED / "common" / f"{n}.c" for n in ("sp_frame", "sp_image", "sp_crc32", "sp_sha256")]
    subprocess.run([cc, "-std=gnu11", "-D_GNU_SOURCE", "-I", str(work), "-I", str(TRUSTED / "common"), "-o", str(work / "raider"),
                    str(work / "harness.c"), *map(str, sources)], check=True)
    return subprocess.run([str(work / "raider")], check=True, capture_output=True, text=True, timeout=60).stdout


def times(log: str, pattern: str) -> list[int]:
    return [int(t) for t in re.findall(pattern, log, re.M)]


def test_an_old_release_is_offered_until_a_station_on_trial_answers_it(log: str) -> None:
    offers = times(log, r"^RAID t=(\d+) tx OFFER st=2 .*id=140 ")
    answered = min(times(log, r"^ANSWER t=(\d+) st=2 code=2"))
    assert len(offers) >= 4 and max(offers) >= answered - 2_000_000


def test_a_station_that_answered_with_code_2_is_left_alone(log: str) -> None:
    for st in (1, 2, 3):
        first = min(times(log, rf"^ANSWER t=(\d+) st={st} code=2"))
        assert max(times(log, rf"^RAID t=(\d+) tx OFFER st={st} .*id=140 ")) <= first
