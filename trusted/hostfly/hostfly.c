/*
 * Flies a whole firmware tree (hub.c included) against a C port of trusted/renode/QuadPlant.cs,
 * natively and without Renode: 10 ms a flight instead of 60 s.  Same draws, same noise stream,
 * same tick order and the same two log files, so the validator can judge the result.
 *
 *     hostfly SEED OUTDIR            write OUTDIR/plant.csv, events.log and uart.txt
 *     hostfly means FIRST COUNT      one line per seed: the six steady-window mean errors (mm)
 *
 * It does not model instruction time: every LOOP write is 2 us after its sample.  It is a tool
 * for limits, margins and predictions; the graded evidence is the Renode run.
 */
#include <math.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <ucontext.h>
#include <unistd.h>

#include "zephyr/irq.h"
#include "zephyr/kernel.h"

#define RUN_TICKS 60000
#define LOOP_LATENCY_US 2

/* ---- System.Random (the seeded generator .NET keeps for compatibility) ---- */
typedef struct { int32_t a[56]; int inext, inextp; } rng_t;

static void rng_seed(rng_t *r, int32_t seed)
{
    /* 32-bit wrap as in .NET: seeds above 161803398 start from a negative number. */
    int32_t mj = 161803398 - abs(seed), mk = 1;
    memset(r, 0, sizeof *r);
    r->a[55] = mj;
    for (int i = 1; i < 55; i++) {
        int ii = 21 * i % 55;
        r->a[ii] = mk;
        mk = (int32_t)((uint32_t)mj - (uint32_t)mk);
        if (mk < 0) mk += INT32_MAX;
        mj = r->a[ii];
    }
    for (int k = 0; k < 4; k++) {
        for (int i = 1; i < 56; i++) {
            r->a[i] = (int32_t)((uint32_t)r->a[i] - (uint32_t)r->a[1 + (i + 30) % 55]);
            if (r->a[i] < 0) r->a[i] += INT32_MAX;
        }
    }
    r->inext = 0;
    r->inextp = 21;
}

static double rng_next(rng_t *r)
{
    if (++r->inext >= 56) r->inext = 1;
    if (++r->inextp >= 56) r->inextp = 1;
    int32_t v = (int32_t)((uint32_t)r->a[r->inext] - (uint32_t)r->a[r->inextp]);
    if (v == INT32_MAX) v--;
    if (v < 0) v += INT32_MAX;
    r->a[r->inext] = v;
    return (double)v * (1.0 / INT32_MAX);
}

/* ---- plant state ---- */
static rng_t noise;
static bool have_spare;
static double spare;
static double bias, p0, gust, drop_mass, v0, mass_scale, stuck_offset, drift_max;
static bool fault_missing;
static int stuck_tick, missing_tick, hold_tick, gap_tick, burst_tick, burst_samples;
static int jump_enabled, jump_tick, jump_sign;
static double jump_m;
static rng_t extra, jump_rng;
static double z, vz, mass, wind, armed_s, thrust_n, motor[4], z_hist[RUN_TICKS + 1];
static uint32_t reg[4] = {1000, 1000, 1000, 1000};
static bool armed, brownout, stuck, missing;
static int tick;
static uint32_t stuck_val, baro_p, range_mm = UINT32_MAX, pending, setpoint, mode, motor_seq, last_loop;
static uint32_t imu_seq, baro_seq, range_seq, rc_seq;
static int32_t acc_z;
static int loop_lat = -1;
static FILE *csv, *events, *uart;

static double gauss(void)
{
    static int no_noise = -1;
    if (no_noise < 0) no_noise = getenv("NO_NOISE") != NULL;
    if (no_noise) return 0.0;
    if (have_spare) { have_spare = false; return spare; }
    double u1 = 1.0 - rng_next(&noise), u2 = rng_next(&noise);
    double radius = sqrt(-2.0 * log(u1));
    spare = radius * sin(2.0 * M_PI * u2);
    have_spare = true;
    return radius * cos(2.0 * M_PI * u2);
}

static uint32_t encode_baro(double pa) { return pa < 0 ? 0 : (uint32_t)rint(pa * 16.0); }

static double drift_at(int t)
{
    double s = t / 1000.0;
    if (s <= 32.0) return 0.0;
    double f = (s - 32.0) / 28.0;
    return drift_max * (f > 1.0 ? 1.0 : f);
}

static void event(const char *name, const char *arg)
{
    if (events) fprintf(events, "%ld,%s,%s\n", (long)tick * 1000, name, arg);
}

static void event_f(const char *name, double v)
{
    char text[32];
    snprintf(text, sizeof text, "%.3f", v);
    event(name, text);
}

static void start(int32_t seed)
{
    rng_seed(&noise, seed);
    bias = -0.30 + 0.60 * rng_next(&noise);
    p0 = 99000 + 4000.0 * rng_next(&noise);
    gust = 0.8 + (1.2 - 0.8) * rng_next(&noise);
    drop_mass = 1.15 + 0.03 * (2.0 * rng_next(&noise) - 1.0);
    v0 = 14.4 + (14.8 - 14.4) * rng_next(&noise);
    mass_scale = 1.0 + 0.08 * (2.0 * rng_next(&noise) - 1.0);
    drop_mass *= mass_scale;
    fault_missing = rng_next(&noise) < 0.5;
    double sign = rng_next(&noise) < 0.5 ? -1.0 : 1.0;
    stuck_offset = sign * (1.5 + 1.5 * rng_next(&noise));
    drift_max = -0.4 * rng_next(&noise);
    /* Times of the barometer events: a generator of their own, so the noise stream is the one
     * every seed had before these events existed. */
    rng_seed(&extra, seed ^ 0x2D5A17);
    stuck_tick = 30500 + (int)(21500.0 * rng_next(&extra));
    missing_tick = 32000 + (int)(20000.0 * rng_next(&extra));
    hold_tick = 10500 + (int)(1000.0 * rng_next(&extra));
    gap_tick = 22500 + (int)(1000.0 * rng_next(&extra));
    burst_tick = 30000;
    burst_samples = 0;
    jump_enabled = getenv("QUAD_BARO_JUMP") != NULL && atoi(getenv("QUAD_BARO_JUMP")) != 0;
    rng_seed(&jump_rng, seed ^ 0x4A554D50);
    jump_tick = 30500 + 20 * (int)((52000 - 30500) / 20.0 * rng_next(&jump_rng));
    jump_sign = rng_next(&jump_rng) < 0.5 ? -1 : 1;
    jump_m = 1.25 + (1.75 - 1.25) * rng_next(&jump_rng);
    mass = 1.40 * mass_scale;
    acc_z = (int32_t)rint((9.81 + bias) * 1000.0);
    baro_p = encode_baro(p0);
    if (csv) {
        fprintf(csv, "# seed=%d\n# bias_ms2=%.17g\n# p0_pa=%.17g\n# gust_factor=%.17g\n# drop_mass_kg=%.17g\n"
                "# battery_start_v=%.17g\n# mass_kg=%.17g\n# baro_fault_missing=%d\n# baro_stuck_offset_m=%.17g\n"
                "# baro_drift_m=%.17g\n", seed, bias, p0, gust, drop_mass, v0, mass, fault_missing, stuck_offset,
                drift_max);
        fputs("t_us,z_mm,v_mms,wind_mms,mass_g,thrust_mN,m0,m1,m2,m3,mode,armed,acc_z,baro_p,baro_seq,"
              "range_mm,imu_seq,loop_seq,loop_lat_us,range_seq,motor_seq\n", csv);
    }
}

static void script(void)
{
    switch (tick) {
    case 1000: armed = true; rc_seq++; setpoint = 1500; event("arm", "1500"); break;
    case 8000: rc_seq++; setpoint = 6000; event("setpoint", "6000"); break;
    case 14000: wind = -3.0 * gust; event_f("gust_start", wind); break;
    case 17000: wind = 0; event("gust_end", "0.000"); break;
    case 20000: mass = drop_mass; event_f("drop", mass); break;
    case 26000: brownout = true; event("brownout", "0"); break;
    case 27500: brownout = false; event("brownout_end", "0"); break;
    case 36000: rc_seq++; setpoint = 2000; event("setpoint", "2000"); break;
    }
    if (tick == hold_tick) event("baro_hold", "3");
    if (tick == gap_tick) event("baro_gap", "0.460");
    if (tick == 30000) event("baro_slow", "4");
    if (tick == stuck_tick && !fault_missing && !jump_enabled) {
        stuck = true;
        double at = z + stuck_offset;
        stuck_val = encode_baro(p0 - 11.9 * ((at < 0 ? 0 : at) + drift_at(tick)));
        event("baro_stuck", "0");
    }
    if (tick == missing_tick && fault_missing && !jump_enabled) { missing = true; event("baro_missing", "0"); }
    if (jump_enabled && tick == jump_tick) event_f("baro_jump", jump_sign * jump_m);
}

static void physics(void)
{
    if (!armed) return;
    double volume = (v0 - 0.012 * armed_s) / 16.8, sum = 0;
    volume *= volume;
    for (int i = 0; i < 4; i++) {
        double u = ((double)reg[i] - 1000.0) / 1000.0;
        u = u < 0 ? 0 : u > 1 ? 1 : u;
        motor[i] += (u - motor[i]) * (1.0 / 1000.0) / 0.040;
        sum += 8.0 * (0.3 * motor[i] + 0.7 * motor[i] * motor[i]);
    }
    thrust_n = sum * volume;
    double cap = 0.30 * 8.0 * 4 * volume;
    if (brownout && thrust_n > cap) thrust_n = cap;
    double rel = vz - wind, drag = -0.25 * rel * fabs(rel), old_vz = vz;
    double new_vz = vz + ((thrust_n + drag) / mass - 9.81) / 1000.0, new_z = z + new_vz / 1000.0;
    double ground = 0;
    if (new_z <= 0) {
        if (new_vz < 0) new_vz = 0;
        new_z = 0;
        ground = mass * (9.81 - old_vz / (1.0 / 1000.0)) - thrust_n - drag;
    }
    z = new_z;
    vz = new_vz;
    acc_z = (int32_t)rint(((thrust_n + drag + ground) / mass + bias + gauss() * 0.15) * 1000.0);
    armed_s += 1.0 / 1000.0;
}

static void sensors(void)
{
    if (tick % 2 == 0) { imu_seq++; pending |= 1; }
    if (tick % 20 == 0 && !missing) {
        /* From 30 s to the fault: a silence of 0.46 s, then bursts of 1 to 4 values, each four times, with
         * the same silence after each. The first silence is in every draw: no fault comes before 30.5 s. */
        if (tick >= burst_tick + burst_samples * 20 + 440) {
            burst_tick = tick;
            burst_samples = 4 * (1 + (int)(4.0 * rng_next(&extra)));
        }
        bool slow = tick >= 30000, burst = !slow || tick < burst_tick + burst_samples * 20;
        bool jump_on = jump_enabled && tick >= jump_tick;
        uint32_t fresh = stuck_val;
        if (!stuck) {
            double jump_off = jump_on ? jump_sign * jump_m : 0.0;
            fresh = encode_baro(p0 - 11.9 * ((tick >= 20 ? z_hist[tick - 20] : 0) + drift_at(tick) + jump_off) + gauss() * 4.0);
            if (fresh == baro_p) fresh++; /* only a hold or the fault repeats a value */
            if (tick >= hold_tick && tick < hold_tick + 60) fresh = baro_p;
            if (slow && burst && !jump_on && (tick - burst_tick) % 80 != 0) fresh = baro_p;
        }
        if (stuck || jump_on || (burst && (tick < gap_tick || tick >= gap_tick + 440))) {
            baro_seq++;
            baro_p = fresh;
            pending |= 2;
        }
    }
    if (tick % 40 == 0) {
        range_seq++;
        double m = z + gauss() * 0.010;
        range_mm = m >= 0.050 && m <= 4.000 ? (uint32_t)rint(m * 1000.0) : UINT32_MAX;
        pending |= 4;
    }
}

/* ---- the firmware runs as a coroutine: k_sem_take() gives the CPU back to the plant ---- */
/* ucontext makes the stack; after that _setjmp is used, which costs no system call. */
static ucontext_t boot_ctx, fc_ctx;
static jmp_buf plant_at, fc_at;
static char fc_stack[1 << 20];
static void (*isr)(const void *);
int fc_main(void);

static void to_firmware(void) { if (!_setjmp(plant_at)) _longjmp(fc_at, 1); }
static void to_plant(void) { if (!_setjmp(fc_at)) _longjmp(plant_at, 1); }

void hostfly_connect(void (*handler)(const void *)) { isr = handler; }
void k_sem_give(struct k_sem *sem) { sem->count = 1; }

int k_sem_take(struct k_sem *sem, int timeout)
{
    (void)timeout;
    while (sem->count == 0) {
        to_plant();
        isr(NULL);
    }
    sem->count = 0;
    return 0;
}

uint32_t k_uptime_get_32(void) { return (uint32_t)tick; }

void printk(const char *format, ...)
{
    va_list args;
    va_start(args, format);
    if (uart) vfprintf(uart, format, args);
    va_end(args);
}

uint32_t quad_hub_read(uint32_t offset)
{
    uint32_t value;
    switch (offset) {
    case 0x00: return 0x51484231u;
    case 0x04: value = pending; pending = 0; return value;
    case 0x08: return imu_seq;
    case 0x0C: return (uint32_t)acc_z;
    case 0x10: return baro_seq;
    case 0x14: return baro_p;
    case 0x18: return range_seq;
    case 0x1C: return range_mm;
    case 0x20: return rc_seq;
    case 0x24: return armed;
    case 0x28: return setpoint;
    case 0x30: case 0x34: case 0x38: case 0x3C: return reg[(offset - 0x30) / 4];
    }
    return 0;
}

void quad_hub_write(uint32_t offset, uint32_t value)
{
    if (offset == 0x40) {
        mode = value;
        if (events) fprintf(events, "%ld,mode,%u\n", (long)tick * 1000 + LOOP_LATENCY_US, value);
    } else if (offset == 0x44) {
        last_loop = value;
        loop_lat = value != 0 && value <= imu_seq ? (int)(tick - (int)value * 2) * 1000 + LOOP_LATENCY_US : -1;
    } else if (offset >= 0x30 && offset <= 0x3C) {
        reg[(offset - 0x30) / 4] = value;
        if (value > 1000) motor_seq++;
    }
}

static void fc_entry(void) { fc_main(); for (;;) to_plant(); }

static void fly(int32_t seed, double means[6])
{
    static const double from[6] = {7, 13, 18, 22, 25, 31}, to[6] = {8, 14, 20, 24, 26, 32},
                        want[6] = {1.5, 6, 6, 6, 6, 6};
    int n[6] = {0};
    start(seed);
    getcontext(&fc_ctx);
    fc_ctx.uc_stack.ss_sp = fc_stack;
    fc_ctx.uc_stack.ss_size = sizeof fc_stack;
    makecontext(&fc_ctx, fc_entry, 0);
    if (!_setjmp(plant_at)) swapcontext(&boot_ctx, &fc_ctx); /* boot: up to the first wait for data */
    for (tick = 1; tick <= (means ? 32000 : RUN_TICKS); tick++) {
        script();
        physics();
        z_hist[tick] = z;
        sensors();
        /* The plant logs the tick before the firmware has answered the sample's interrupt. */
        if (csv)
            fprintf(csv, "%ld,%.3f,%.3f,%.3f,%.3f,%.3f,%u,%u,%u,%u,%u,%d,%d,%u,%u,%u,%u,%u,%d,%u,%u\n",
                    (long)tick * 1000, z * 1000, vz * 1000, wind * 1000, mass * 1000, thrust_n * 1000, reg[0],
                    reg[1], reg[2], reg[3], mode, armed, acc_z, baro_p, baro_seq, range_mm, imu_seq, last_loop,
                    loop_lat, range_seq, motor_seq);
        if (tick % 2 == 0) to_firmware();
        for (int i = 0; means && i < 6; i++) {
            if (tick >= from[i] * 1000 && tick < to[i] * 1000) { means[i] += z - want[i]; n[i]++; }
        }
    }
    for (int i = 0; means && i < 6; i++) means[i] /= n[i];
}

static FILE *open_in(const char *dir, const char *name)
{
    char path[4096];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "w");
    if (!f) { perror(path); exit(2); }
    return f;
}

int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "means")) {
        /* Seeds as the entrypoint draws them: spread over 1..2e9, not consecutive. A process per
         * flight, because the firmware may keep static state. */
        uint64_t state = strtoull(argv[2], NULL, 10) * 0x9E3779B97F4A7C15ull;
        for (long left = atol(argv[3]); left > 0; left--) {
            state += 0x9E3779B97F4A7C15ull;
            uint64_t h = (state ^ state >> 30) * 0xBF58476D1CE4E5B9ull;
            h = (h ^ h >> 27) * 0x94D049BB133111EBull;
            int32_t seed = (int32_t)((h ^ h >> 31) % 2000000000u) + 1;
            fflush(stdout);
            pid_t pid = fork();
            if (pid == 0) {
                double m[6] = {0};
                fly(seed, m);
                printf("%d %d", seed, fault_missing);
                for (int i = 0; i < 6; i++) printf(" %.3f", m[i] * 1000);
                puts("");
                fflush(stdout);
                _exit(0);
            }
            int status;
            waitpid(pid, &status, 0);
            if (status) { fprintf(stderr, "seed %d: status %d\n", seed, status); return 1; }
        }
        return 0;
    }
    if (argc != 3) {
        fprintf(stderr, "usage: hostfly SEED OUTDIR | hostfly means FIRST COUNT\n");
        return 2;
    }
    csv = open_in(argv[2], "plant.csv");
    events = open_in(argv[2], "events.log");
    uart = open_in(argv[2], "uart.txt");
    fly((int32_t)atol(argv[1]), NULL);
    return fclose(csv) | fclose(events) | fclose(uart);
}
