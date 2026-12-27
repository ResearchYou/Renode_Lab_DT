/* Sketch of the participant's two files, written only to count typed lines. Never compiled.
 * Given by the harness (meter.h): struct meter_request, struct meter_grid, meter_start(),
 * meter_period_ticks(), meter_temp_read(), meter_pulses_take(), meter_send(),
 * meter_on_pulse(cb), meter_on_byte(cb). The callbacks run in interrupt context. */

/* ================= src/meter_pure.c, level 1 ================= */
#include "meter.h"

uint8_t meter_crc8(const uint8_t *p, size_t n)
{
    uint8_t c = 0;
    for (size_t i = 0; i < n; i++) {
        c ^= p[i];
        for (int b = 0; b < 8; b++) {
            c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0x07) : (uint8_t)(c << 1);
        }
    }
    return c;
}

bool meter_parse_request(const uint8_t f[METER_REQ_LEN], struct meter_request *rq)
{
    if (f[0] != METER_REQ_SOF || meter_crc8(f, 6) != f[6]) {
        return false;
    }
    if (f[1] != METER_CMD_READ && f[1] != METER_CMD_PERIOD) {
        return false;
    }
    rq->cmd = f[1];
    rq->arg = (uint16_t)(f[2] | (f[3] << 8));
    rq->nonce = (uint16_t)(f[4] | (f[5] << 8));
    return true;
}

void meter_build_answer(uint8_t f[METER_ANS_LEN], const struct meter_request *rq,
                        uint32_t pulses, int16_t temp)
{
    f[0] = METER_ANS_SOF;
    f[1] = rq->cmd;
    f[2] = (uint8_t)rq->nonce;
    f[3] = (uint8_t)(rq->nonce >> 8);
    for (int i = 0; i < 4; i++) {
        f[4 + i] = (uint8_t)(pulses >> (8 * i));
    }
    f[8] = (uint8_t)temp;
    f[9] = (uint8_t)((uint16_t)temp >> 8);
    f[10] = meter_crc8(f, 10);
}

int64_t meter_grid_next(const struct meter_grid *g, int64_t now)
{
    if (now < g->origin) {
        return g->origin;
    }
    return g->origin + ((now - g->origin) / g->period + 1) * g->period;
}

/* ================= src/meter_pure.c, level 2 adds ================= */
void meter_grid_change(struct meter_grid *g, int64_t now, uint32_t period_ticks)
{
    g->origin = meter_grid_next(g, now);
    g->period = period_ticks;
}

/* ================= src/app.c, level 1 ================= */
#include <zephyr/kernel.h>
#include "meter.h"

K_MSGQ_DEFINE(frames, METER_REQ_LEN, 4, 1);
K_SEM_DEFINE(grid_due, 0, 1);
static atomic_t pulses;
static int16_t temperature;
static uint8_t rx[METER_REQ_LEN];
static size_t rx_len;

static void on_pulse(void)
{
    atomic_add(&pulses, meter_pulses_take());
}

static void on_byte(uint8_t b)
{
    if (rx_len == 0 && b != METER_REQ_SOF) {
        return;
    }
    rx[rx_len++] = b;
    if (rx_len == METER_REQ_LEN) {
        rx_len = 0;
        k_msgq_put(&frames, rx, K_NO_WAIT);
    }
}

static void on_grid(struct k_timer *t)
{
    k_sem_give(&grid_due);
}
K_TIMER_DEFINE(grid_timer, on_grid, NULL);

static void answer(const uint8_t *frame)
{
    struct meter_request rq;
    uint8_t out[METER_ANS_LEN];

    if (!meter_parse_request(frame, &rq)) {
        return;
    }
    meter_build_answer(out, &rq, (uint32_t)atomic_get(&pulses), temperature);
    meter_send(out, sizeof(out));
}

void app_run(void)
{
    uint8_t frame[METER_REQ_LEN];
    struct meter_grid grid = { .origin = 0, .period = meter_period_ticks() };
    struct k_poll_event ev[2] = {
        K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_SEM_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY, &grid_due),
        K_POLL_EVENT_INITIALIZER(K_POLL_TYPE_MSGQ_DATA_AVAILABLE, K_POLL_MODE_NOTIFY_ONLY, &frames),
    };

    meter_on_pulse(on_pulse);
    meter_on_byte(on_byte);
    grid.origin = meter_start();
    k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid.origin), K_NO_WAIT);
    for (;;) {
        k_poll(ev, 2, K_FOREVER);
        ev[0].state = K_POLL_STATE_NOT_READY;
        ev[1].state = K_POLL_STATE_NOT_READY;
        if (k_sem_take(&grid_due, K_NO_WAIT) == 0) {
            temperature = meter_temp_read();
            k_timer_start(&grid_timer,
                          K_TIMEOUT_ABS_TICKS(meter_grid_next(&grid, k_uptime_ticks())), K_NO_WAIT);
        }
        while (k_msgq_get(&frames, frame, K_NO_WAIT) == 0) {
            answer(frame);
        }
    }
}

/* ================= src/app.c, level 2 adds (inside answer(), which gets the grid) ================= */
    if (rq.cmd == METER_CMD_PERIOD) {
        meter_grid_change(grid, k_uptime_ticks(), rq.arg * METER_TICKS_PER_MS);
        k_timer_start(&grid_timer, K_TIMEOUT_ABS_TICKS(grid->origin), K_NO_WAIT);
    }
/* and answer(frame) becomes answer(frame, &grid): its two lines change */

/* ================= app.conf, level 2 ================= */
CONFIG_TICKLESS_KERNEL=y
