/* One station of a run, natively and in virtual time: the firmware's main.c and quakenet.c with
 * its threads, the accelerometer FIFO with its interrupt, n7's beacons, ACK bits and faults F4,
 * F5, F6 and F7 (level 2). Prints what n7 would log of this station. run_sim.py builds and judges it.
 *
 *     sim STATION BOOT_MS PPM F5_FIRST_SF F5_SKIPS SECONDS TX_FILE F7_CUT F7_NACKS HEARD_FILE F6_NACKS < samples
 *
 * One Z in ug per line; F7_CUT and F7_NACKS as in n7's table, 0 at level 1; F6_NACKS: the copies of this station's PICK
 * that stay unacknowledged, 3 = every copy.
 *
 * TX_FILE receives the bytes the station transmitted, as gen_resc.py has Renode record them.
 *
 * HEARD_FILE holds what the others put on the hub, a line each: "T_US HEX", or "-SF HEX" for junk right
 * before the beacon of superframe SF. TX_FILE.heard receives this station's part of it. Without it a
 * parser that trips over another station's frame looks right.
 *
 * With QN_SIM_TIM2 in the environment TIM2 counts 10 MHz of true time, as on Renode's stock
 * platform; without it, it reads 0, as gen_resc.py leaves it.
 *
 * It is not Renode: code takes no time, a collision between two stations does not show, and the beacon's first byte is heard BEACON_LATENCY_US late. */
#include <math.h>
#include <setjmp.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <zephyr/kernel.h>
#include "qn_n7_table.h"

#define TICK 500u
#define BEACON_LATENCY_US 250.0
#define ACCEL_IRQ_LEVEL 25u
#define FIFO_LEN 32u
#define SIM_THREADS 4

typedef void (*thread_fn)(void *, void *, void *);

static double boot_us, rate, end_us;
static unsigned int me, f5_first, f5_skips;
static int32_t z_ug[8192];
static size_t z_count, z_next;
static int32_t fifo[FIFO_LEN];
static unsigned int fifo_n;
static uint64_t accel_t0;
static bool accel_on, in_isr;
static thread_fn threads[SIM_THREADS];
static unsigned int thread_n;
static struct k_sem *woken;
static jmp_buf consumer_out, run_over;
static void (*accel_handler)(const void *);
static void (*radio_cb)(const struct device *, void *);
static uint8_t rx_buf[32];
static int rx_n;
static uint8_t out_buf[256];
static size_t out_n;
static double out_t;
static FILE *tx_file, *said;
static struct heard { double t; size_t n; uint8_t b[32]; } heard[1024];
static size_t heard_n, heard_at;
static uint32_t next_sf;
static bool acked, nacked, f4_done, tim2_runs, junk_due;
static struct qn_n7_table f7;
static uint32_t junk_n, nack_n;
static uint32_t f6_lost, pick_copies;

static uint32_t sim_reg(uint32_t offset);
static double net_of(uint64_t local) { return boot_us + (double)local / rate; }
static uint64_t local_of(double net) { return net < boot_us ? 0 : (uint64_t)((net - boot_us) * rate); }

static int32_t sim_usleep(int32_t us);
static int32_t sim_msleep(int32_t ms) { return sim_usleep(ms * 1000); }
static void sim_sem_give(struct k_sem *s) { s->count++; woken = s; }
static int sim_sem_take(struct k_sem *s, int t)
{
    if (s->count > 0) {
        s->count--;
        return 0;
    }
    if (t == K_NO_WAIT) {
        return -1;
    }
    longjmp(consumer_out, 1); /* the consumer thread blocks: back to the interrupt */
}
static void sim_poll_out(const struct device *d, uint8_t b)
{
    (void)d;
    if (out_n == 0) {
        out_t = net_of(stub_now_us);
    }
    if (out_n < sizeof(out_buf)) {
        out_buf[out_n++] = b;
    }
}
static int sim_rx_pending(const struct device *d) { (void)d; return rx_n > 0; }
static int sim_fifo_read(const struct device *d, uint8_t *b, int n)
{
    int got = rx_n < n ? rx_n : n;

    (void)d;
    memcpy(b, rx_buf, (size_t)got);
    memmove(rx_buf, rx_buf + got, (size_t)(rx_n - got));
    rx_n -= got;
    return got;
}
static void sim_radio_cb(const struct device *d, void (*cb)(const struct device *, void *), void *u)
{
    (void)d;
    (void)u;
    radio_cb = cb;
}
static void sim_thread(struct k_thread *t, char *st, size_t n, thread_fn f, void *a, void *b,
                       void *c, int prio, int opt, int delay)
{
    (void)t; (void)st; (void)n; (void)a; (void)b; (void)c; (void)prio; (void)opt; (void)delay;
    if (thread_n < SIM_THREADS) {
        threads[thread_n++] = f;
    }
}

#define k_usleep sim_usleep
#define k_msleep sim_msleep
#define k_sem_give sim_sem_give
#define k_sem_take sim_sem_take
#define uart_poll_out sim_poll_out
#define uart_irq_update(d) 1
#define uart_irq_is_pending sim_rx_pending
#define uart_irq_rx_ready sim_rx_pending
#define uart_fifo_read sim_fifo_read
#define uart_irq_callback_user_data_set sim_radio_cb
#define k_thread_create sim_thread
#undef IRQ_CONNECT
#define IRQ_CONNECT(line, prio, isr, arg, flags) (accel_handler = (isr))
#undef printk
#define printk(...) fprintf(stderr, __VA_ARGS__)

#define main station_main
#include STATION_MAIN
#undef main

static uint32_t sim_reg(uint32_t offset)
{
    int32_t z;

    switch (offset) {
    case QN_ACCEL_CTRL: return accel_on;
    case QN_ACCEL_COUNT: return fifo_n;
    case QN_ACCEL_Z:
        if (fifo_n == 0) {
            return 0;
        }
        z = fifo[0];
        memmove(fifo, fifo + 1, --fifo_n * sizeof(fifo[0]));
        return (uint32_t)z;
    default: return 0;
    }
}

static void say(double t, const uint8_t *b, size_t n)
{
    fprintf(said, "%.0f ", t);
    for (size_t i = 0; i < n; i++) {
        fprintf(said, "%02x", b[i]);
    }
    fprintf(said, "\n");
}

/* ---- n7 ---------------------------------------------------------------------------------- */

static void log_frame(double t, const uint8_t *f, size_t n, const struct qn_decoded *d, bool ok)
{
    uint32_t t_us = (uint32_t)t, ph = t_us % QN_SUPERFRAME_US;
    char slot[8] = "guard";
    uint32_t off = ph - 180000u;
    const uint8_t *p = f + 5;

    if (ph < 180000u) {
        snprintf(slot, sizeof(slot), "%u", ph / QN_SLOT_US);
        off = ph % QN_SLOT_US;
    }
    printf("N7 t=%u rx type=%s src=%u seq=%u len=%zu crc=%s slot=%s off_us=%u air_us=%u", t_us,
           d->type == QN_TYPE_HEARTBEAT ? "HEARTBEAT" : d->type == QN_TYPE_PICK ? "PICK"
           : d->type == QN_TYPE_AMP ? "AMP" : "UNKNOWN",
           d->src, d->seq, n, ok ? "ok" : "bad", slot, off, (unsigned)qn_air_us(n));
    if (d->type == QN_TYPE_HEARTBEAT && d->payload_len >= 7) {
        printf(" hb_t=%u status=0x%02x rms_ug=%u", qn_get_u32(p), p[4], qn_get_u16(p + 5));
    } else if (d->type == QN_TYPE_PICK && d->payload_len >= 6) {
        printf(" pick_t_us=%u peak_ug10=%u", qn_get_u32(p) * 100u, qn_get_u16(p + 4));
    } else if (d->type == QN_TYPE_AMP && d->payload_len >= 6) {
        printf(" amp_t_us=%u pd_um=%u", qn_get_u32(p) * 100u, qn_get_u16(p + 4));
    }
    printf("\n");
}

static void channel_flush(void)
{
    size_t at = 0;

    fwrite(out_buf, 1, out_n, tx_file);
    for (size_t i = 0; i < out_n; i += 32) {
        say(out_t, out_buf + i, out_n - i < 32 ? out_n - i : 32);
    }
    while (at < out_n) {
        struct qn_decoded d;
        size_t n = at + 1 < out_n ? out_buf[at + 1] + 4u : 0;
        uint32_t t_us = (uint32_t)out_t;

        if (out_buf[at] != QN_SYNC || n < 7 || n > QN_MAX_FRAME || at + n > out_n ||
            !qn_frame_decode(out_buf + at, n, &d)) {
            printf("N7 t=%u rx junk n=%zu slot=%u\n", t_us, out_n - at,
                   t_us % QN_SUPERFRAME_US / QN_SLOT_US);
            break;
        }
        /* the channel's own CRC, not the firmware's */
        uint16_t crc = 0xFFFF;

        for (size_t i = 1; i < n - 2; i++) {
            crc ^= (uint16_t)(out_buf[at + i] << 8);
            for (int b = 0; b < 8; b++) {
                crc = (uint16_t)((crc & 0x8000u) ? (crc << 1) ^ 0x1021u : crc << 1);
            }
        }
        bool ok = out_buf[at + n - 2] == crc >> 8 && out_buf[at + n - 1] == (crc & 0xFFu);

        if (me == 4 && d.type == QN_TYPE_PICK && !f4_done) {
            f4_done = true;
            ok = false;
            say(out_t + 1.0, (const uint8_t *)"\x11\x2d\x5c\x2a\x1d\xe5", 6);
            printf("N7 t=%u fault F4 slot=4 reply=noise n=6 bytes=112d5c2a1de5\n", t_us);
        }
        log_frame(out_t, out_buf + at, n, &d, ok);
        if (d.type == QN_TYPE_PICK && d.src == me && (pick_copies++ < f6_lost || f6_lost == QN_F6_NEVER)) {
            nacked = true;
            printf("N7 t=%u fault F6 nack src=%u seq=%u\n", t_us, d.src, d.seq);
        }
        if (!ok) {
            nacked = true;
        } else {
            if (d.type == QN_TYPE_PICK && d.src == 1 && (f7.flags & QN_N7_FLAG_F7) != 0) {
                junk_due = true;
                if (nack_n < qn_n7_f7_nacks(&f7)) {
                    nack_n++;
                    nacked = true;
                    printf("N7 t=%u fault F7 nack src=1 seq=%u\n", t_us, d.seq);
                }
            }
            if (t_us % QN_SUPERFRAME_US / QN_SLOT_US == d.src) {
                acked = true;
            }
        }
        at += n;
    }
    out_n = 0;
}

static void send_beacon(uint32_t sf)
{
    static const uint8_t junk[4][6] = {{QN_SYNC, 20, 0x3B, 0xC4, 0x91}, {0}, {QN_SYNC}, {QN_SYNC, 10, 1}};
    static const size_t junk_len[4] = {5, 6, 1, 3};
    uint8_t p[7], f[14];
    uint16_t crc = 0xFFFF;

    /* n7 is the trusted, unpatched ELF: its beacon is little-endian even when the station's
     * header puts u16/u32 high byte first (arm-frame). Write it explicitly. */
    {
        uint32_t t = sf * QN_SUPERFRAME_US;

        p[0] = (uint8_t)t;
        p[1] = (uint8_t)(t >> 8);
        p[2] = (uint8_t)(t >> 16);
        p[3] = (uint8_t)(t >> 24);
        p[4] = (uint8_t)sf;
        p[5] = (uint8_t)(sf >> 8);
    }
    p[6] = acked && !nacked ? (uint8_t)(1u << me) : 0;
    acked = nacked = false;
    f[0] = QN_SYNC; f[1] = 10; f[2] = QN_TYPE_BEACON; f[3] = 0; f[4] = (uint8_t)sf;
    memcpy(f + 5, p, 7);
    for (size_t i = 1; i < 12; i++) {
        crc ^= (uint16_t)(f[i] << 8);
        for (int b = 0; b < 8; b++) {
            crc = (uint16_t)((crc & 0x8000u) ? (crc << 1) ^ 0x1021u : crc << 1);
        }
    }
    f[12] = (uint8_t)(crc >> 8);
    f[13] = (uint8_t)crc;
    size_t cut = qn_n7_f7_cut(&f7, sf), n = 0;

    if (cut == 0 && junk_due) { /* trusted/n7: f7_junk() */
        uint32_t turn = junk_n++ % 4u;

        junk_due = false;
        n = junk_len[turn];
        memcpy(rx_buf, turn == 1 ? f : junk[turn], n);
        say(-(double)sf, rx_buf, n);
        printf("N7 t=%u fault F7 junk sf=%u n=%zu bytes=00\n", sf * QN_SUPERFRAME_US, sf, n);
    }
    for (size_t i = 0; i < heard_n && cut == 0 && n == 0; i++) {
        if (heard[i].t == -(double)sf && sf != 0) {
            n = heard[i].n;
            memcpy(rx_buf, heard[i].b, n);
        }
    }
    memcpy(rx_buf + n, f, 14);
    rx_n = (int)(cut != 0 ? cut : n + 14);
    if (radio_cb != NULL) {
        radio_cb(&stub_device, NULL);
    }
    rx_n = 0;
}

/* ---- time -------------------------------------------------------------------------------- */

static void accel_tick(void)
{
    if (z_next >= z_count) {
        return;
    }
    if (fifo_n == FIFO_LEN) {
        memmove(fifo, fifo + 1, --fifo_n * sizeof(fifo[0]));
    }
    fifo[fifo_n++] = z_ug[z_next++];
    if (fifo_n >= ACCEL_IRQ_LEVEL && accel_handler != NULL) {
        accel_handler(NULL);
        if (woken != NULL && setjmp(consumer_out) == 0) {
            threads[1](NULL, NULL, NULL); /* main.c starts log, sensor, ctrl in this order */
        }
        woken = NULL;
    }
}

static void set_now(uint64_t t)
{
    stub_now_us = t;
    if (tim2_runs) {
        *(volatile uint32_t *)0x40000024u = (uint32_t)(int64_t)((net_of(t) - boot_us) * 10.0);
    }
}

/* Move local time to `to`, delivering beacons and samples on the way. */
static void advance(uint64_t to)
{
    channel_flush();
    for (;;) {
        double b_net = next_sf * (double)QN_SUPERFRAME_US + BEACON_LATENCY_US;
        uint64_t b = local_of(b_net);
        while (heard_at < heard_n && heard[heard_at].t <= boot_us) {
            heard_at++;
        }
        uint64_t h = heard_at < heard_n ? local_of(heard[heard_at].t) : UINT64_MAX;
        uint64_t s = accel_on ? accel_t0 + (z_next + 1u) * 10000u : UINT64_MAX;

        if (z_next >= z_count) {
            s = UINT64_MAX;
        }
        if (b_net >= end_us || net_of(stub_now_us) >= end_us) {
            longjmp(run_over, 1);
        }
        if (b > to && s > to && h > to) {
            break;
        }
        in_isr = true;
        if (h < b && h <= s) { /* another station's frame */
            const struct heard *o = &heard[heard_at++];

            set_now(h > stub_now_us ? h : stub_now_us);
            memcpy(rx_buf, o->b, o->n);
            rx_n = (int)o->n;
            if (radio_cb != NULL) {
                radio_cb(&stub_device, NULL);
            }
            rx_n = 0;
        } else if (b <= s) {
            set_now(b > stub_now_us ? b : stub_now_us);
            if (b_net > boot_us && (next_sf < f5_first || next_sf >= f5_first + f5_skips)) {
                send_beacon(next_sf);
            } else {
                acked = nacked = false;
            }
            next_sf++;
        } else {
            set_now(s > stub_now_us ? s : stub_now_us);
            accel_tick();
        }
        in_isr = false;
        channel_flush();
    }
    set_now(to);
}

/* 2 kHz fixed tick: wake on a tick boundary, at least the given time from the last one. */
static int32_t sim_usleep(int32_t us)
{
    uint64_t ticks = us <= 0 ? 1u : ((uint64_t)us + TICK - 1u) / TICK;

    if (!in_isr) {
        advance((stub_now_us / TICK + ticks) * TICK);
    }
    return 0;
}

int main(int argc, char **argv)
{
    long v;

    if (argc != 12 || (tx_file = fopen(argv[7], "wb")) == NULL) {
        return 2;
    }
    char path[512], hex[80];
    double t;
    FILE *in = fopen(argv[10], "r");

    snprintf(path, sizeof(path), "%s.heard", argv[7]);
    said = fopen(path, "w");
    if (said == NULL) {
        return 2;
    }
    while (in != NULL && heard_n < 1024 && fscanf(in, "%lf %79s", &t, hex) == 2) {
        struct heard *o = &heard[heard_n++];

        o->t = t;
        for (o->n = 0; o->n < 32 && sscanf(hex + 2 * o->n, "%2hhx", &o->b[o->n]) == 1; o->n++) {
        }
    }
    me = (unsigned int)atoi(argv[1]);
    f6_lost = (uint32_t)atoi(argv[11]);
    boot_us = atof(argv[2]) * 1000.0;
    rate = 1.0 + atof(argv[3]) * 1e-6;
    f5_first = (unsigned int)atoi(argv[4]);
    f5_skips = (unsigned int)atoi(argv[5]);
    end_us = atof(argv[6]) * 1e6;
    if (atoi(argv[8]) != 0) {
        f7.flags = QN_N7_FLAG_F7 | (uint32_t)atoi(argv[8]) << QN_N7_F7_CUT_SHIFT |
                   (uint32_t)atoi(argv[9]) << QN_N7_F7_NACKS_SHIFT;
    }
    while (z_count < 8192 && scanf("%ld", &v) == 1) {
        z_ug[z_count++] = (int32_t)v;
    }
    for (int i = 0; i < 4; i++) {
        const uintptr_t page = (const uintptr_t[]){0x080FC000u, 0x50001000u, 0x40000000u, 0x40023000u}[i];

        if (mmap((void *)page, 4096, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) != (void *)page) {
            perror("mmap");
            return 2;
        }
    }
    *(uint32_t *)0x080FC000u = 0x514E0000u | me;
    tim2_runs = getenv("QN_SIM_TIM2") != NULL;
    set_now(1300);
    if (setjmp(run_over) == 0) {
        station_main();
        accel_t0 = stub_now_us;
        accel_on = *(uint32_t *)(uintptr_t)(QN_ACCEL_BASE + QN_ACCEL_CTRL) & 1u;
        if (thread_n < 3) {
            return 3;
        }
        threads[2](NULL, NULL, NULL);
    }
    return 0;
}
