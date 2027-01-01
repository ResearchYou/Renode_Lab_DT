/* Host suite, participant side: runs the three modules on inputs the judge sends and returns
 * what they answered.  suite.py holds the limits and measures the answers (see labkit.hostjudge).
 * Numbers travel as raw little-endian arrays. */
#include <math.h>
#include <string.h>

#include "control.h"
#include "fusion.h"
#include "health.h"
#include "labkit_producer.h"

#define DT 0.002f
#define MAX_STEPS 40000

static float floats[MAX_STEPS * 3];
static uint16_t pulses[MAX_STEPS];
static uint8_t bytes_out[MAX_STEPS];

static void copy(void *to, const lk_args *in, int i, size_t max)
{
    if (lk_len(in, i) > max) lk_die("input too long");
    memcpy(to, lk_bytes(in, i), lk_len(in, i));
}

static void calibrate(fusion_state_t *s, const lk_args *in)
{
    static int32_t acc[1000];
    static uint32_t baro[100];
    size_t na = lk_len(in, 0) / 4, nb = lk_len(in, 1) / 4;

    copy(acc, in, 0, sizeof acc);
    copy(baro, in, 1, sizeof baro);
    fusion_init(s);
    for (size_t i = 0; i < na; i++) {
        fusion_calibrate_acc(s, acc[i]);
        if (i % 10 == 0 && i / 10 < nb) fusion_calibrate_baro(s, baro[i / 10]);
    }
    fusion_finish_calibration(s);
}

/* acc[], baro[] -> bias, p0, z, vz as float32; calibrated */
static void est_calibrate(const lk_args *in)
{
    fusion_state_t s;
    calibrate(&s, in);
    float out[4] = {s.bias_ms2, s.p0_pa, s.z, s.vz};
    lk_ret_bytes(out, sizeof out);
    lk_ret_i64(s.calibrated != 0);
}

/* cal acc[], cal baro[], flight acc[] (500 Hz), baro[] (50 Hz), range[] (25 Hz), step at which
 * the caller turns the barometer off (0: never) -> z after every fifth step */
static void est_fly(const lk_args *in)
{
    static int32_t acc[MAX_STEPS];
    static uint32_t baro[MAX_STEPS / 10], range[MAX_STEPS / 20];
    fusion_state_t s;
    int n = (int)(lk_len(in, 2) / 4), off = (int)lk_int(in, 5), out = 0;

    calibrate(&s, in);
    copy(acc, in, 2, sizeof acc);
    copy(baro, in, 3, sizeof baro);
    copy(range, in, 4, sizeof range);
    for (int step = 1; step <= n; step++) {
        if (off && step == off) fusion_set_baro_enabled(&s, 0);
        fusion_predict(&s, acc[step - 1], DT);
        if (step % 10 == 0) fusion_update_baro(&s, baro[step / 10 - 1]);
        if (step % 20 == 0) fusion_update_range(&s, range[step / 20 - 1]);
        if (step % 5 == 0) floats[out++] = s.z;
    }
    lk_ret_bytes(floats, (size_t)out * 4);
}

/* cal acc[], cal baro[], one rangefinder value -> z after one second of prediction at rest
 * (the calibration accelerometer samples) with the value every 20th step, then z from the
 * same second with no rangefinder value */
static void est_range(const lk_args *in)
{
    const int32_t *acc = (const int32_t *)lk_bytes(in, 0);
    size_t na = lk_len(in, 0) / 4;
    fusion_state_t s, none;
    uint32_t mm = (uint32_t)lk_int(in, 2);

    if (na == 0) {
        lk_die("input too short");
    }
    calibrate(&s, in);
    none = s;
    for (int step = 1; step <= 500; step++) {
        int32_t a = acc[(size_t)(step - 1) % na];
        fusion_predict(&s, a, DT);
        if (step % 20 == 0) {
            fusion_update_range(&s, mm);
        }
        fusion_predict(&none, a, DT);
    }
    float out[2] = {s.z, none.z};
    lk_ret_bytes(out, sizeof out);
}

/* A closed loop with a point-mass vehicle.  The judge flies the returned pulses through its own
 * copy of the same vehicle (suite.py, fly_pulses): keep the two in step.
 * double[12]: mass, upward force, battery volts, arm, step time, set point 1, set point 2,
 * brownout start, brownout end, seconds, (2 unused) -> pulses, modes */
static void ctl_fly(const lk_args *in)
{
    double p[12], z = 0, vz = 0, motor = 0, armed_s = 0;
    control_state_t ctl;
    control_out_t out;

    copy(p, in, 0, sizeof p);
    int n = (int)(p[9] * 500.0);
    if (n > MAX_STEPS) lk_die("too many steps");
    control_init(&ctl);
    control_begin_flight(&ctl);
    for (int step = 0; step < n; step++) {
        double t = step * 0.002;
        int armed = t >= p[3];
        memset(&out, 0, sizeof out);
        control_step(&ctl, armed, (float)(t >= p[4] ? p[6] : p[5]), (float)z, (float)vz, 0, 0, -0.40f, DT, &out);
        pulses[step] = (uint16_t)(out.pulse_us > 65535u ? 65535u : out.pulse_us);
        bytes_out[step] = (uint8_t)out.mode;
        if (!armed) continue;
        double u = (pulses[step] - 1000.0) / 1000.0;
        u = u < 0 ? 0 : u > 1 ? 1 : u;
        motor += (u - motor) * 0.002 / 0.040;
        double volt = (p[2] - 0.012 * armed_s) / 16.8;
        double thrust = 32.0 * (0.3 * motor + 0.7 * motor * motor) * volt * volt;
        double cap = 0.30 * 32.0 * volt * volt;
        if (t >= p[7] && t < p[8] && thrust > cap) thrust = cap;
        vz += ((thrust - 0.25 * vz * fabs(vz) + p[1]) / p[0] - 9.81) * 0.002;
        z += vz * 0.002;
        if (z <= 0) {
            z = 0;
            if (vz < 0) vz = 0;
        }
        armed_s += 0.002;
    }
    lk_ret_bytes(pulses, (size_t)n * 2);
    lk_ret_bytes(bytes_out, (size_t)n);
}

/* float[7] per step: armed, set point, z, vz, baro_fault, touchdown, failsafe_vz.  An armed value
 * of 2 calls control_begin_flight first.  -> pulses, modes, mode_changed, vz_cmd */
static void ctl_feed(const lk_args *in)
{
    static float row[MAX_STEPS][7];
    static uint8_t changed[MAX_STEPS];
    int n = (int)(lk_len(in, 0) / sizeof row[0]);
    control_state_t ctl;
    control_out_t out;

    copy(row, in, 0, sizeof row);
    control_init(&ctl);
    control_begin_flight(&ctl);
    for (int i = 0; i < n; i++) {
        const float *r = row[i];
        if (r[0] > 1.5f) control_begin_flight(&ctl);
        memset(&out, 0, sizeof out);
        control_step(&ctl, r[0] > 0.5f, r[1], r[2], r[3], r[4] > 0.5f, r[5] > 0.5f, r[6], DT, &out);
        pulses[i] = (uint16_t)(out.pulse_us > 65535u ? 65535u : out.pulse_us);
        bytes_out[i] = (uint8_t)out.mode;
        changed[i] = out.mode_changed != 0;
        floats[i] = out.vz_cmd;
    }
    lk_ret_bytes(pulses, (size_t)n * 2);
    lk_ret_bytes(bytes_out, (size_t)n);
    lk_ret_bytes(changed, (size_t)n);
    lk_ret_bytes(floats, (size_t)n * 4);
}

/* BARO_SEQ at arming; per step uint32 seq, uint32 pressure, float z, float baro_alt, uint32 in_failsafe
 * -> flag bits (1 new sample, 2 new fault, 4 fault, 8 touchdown, 16 disarm), descent command */
static void health_feed(const lk_args *in)
{
    static struct { uint32_t seq, p; float z, baro_alt; uint32_t in_failsafe; } row[MAX_STEPS];
    static float last_descent;
    size_t have = 0;
    health_state_t s;
    health_out_t out;

    for (int a = 1; a < in->n; a++) {
        size_t len = lk_len(in, a);
        if (have + len > sizeof row) lk_die("input too long");
        memcpy((uint8_t *)row + have, lk_bytes(in, a), len);
        have += len;
    }
    if (have % sizeof row[0] || have == 0) lk_die("input size");
    int n = (int)(have / sizeof row[0]);
    health_init(&s);
    health_begin_flight(&s, (uint32_t)lk_int(in, 0));
    for (int i = 0; i < n; i++) {
        memset(&out, 0, sizeof out);
        health_step(&s, (int)row[i].in_failsafe, row[i].seq, row[i].p, row[i].baro_alt, row[i].z, -0.4f, DT,
                    &out);
        bytes_out[i] = (uint8_t)((out.new_baro_sample != 0) | (out.new_fault != 0) << 1 | (out.baro_fault != 0) << 2 |
                                 (out.touchdown != 0) << 3 | (out.disarm != 0) << 4);
        last_descent = out.descent_vz;
    }
    lk_ret_bytes(bytes_out, (size_t)n);
    lk_ret_bytes(&last_descent, sizeof last_descent);
}

/* BARO_SEQ at arming; 50 Hz samples as uint32 pressure, float baro_alt, z constant 2.0, healthy
 * rate (ten 2 ms steps per sample) -> flag bits per 2 ms step, last descent command */
static void health_noise(const lk_args *in)
{
    static struct { uint32_t p; float alt; } samples[MAX_STEPS / 10];
    static uint8_t flags[MAX_STEPS];
    static float last_descent;
    size_t len = lk_len(in, 1);
    if (len % sizeof samples[0] || len / sizeof samples[0] > MAX_STEPS / 10) lk_die("input size");
    copy(samples, in, 1, sizeof samples);
    int n = (int)(len / sizeof samples[0]), k = 0;
    uint32_t seq0 = (uint32_t)lk_int(in, 0);
    health_state_t s;
    health_out_t out;

    health_init(&s);
    health_begin_flight(&s, seq0);
    for (int i = 0; i < n; i++) {
        for (int step = 0; step < 10; step++) {
            memset(&out, 0, sizeof out);
            health_step(&s, 0, seq0 + (uint32_t)i + 1, samples[i].p, samples[i].alt, 2.0f, -0.4f, DT, &out);
            flags[k++] = (uint8_t)((out.new_baro_sample != 0) | (out.new_fault != 0) << 1 |
                                   (out.baro_fault != 0) << 2 | (out.touchdown != 0) << 3 |
                                   (out.disarm != 0) << 4);
            last_descent = out.descent_vz;
        }
    }
    lk_ret_bytes(flags, (size_t)k);
    lk_ret_bytes(&last_descent, sizeof last_descent);
}

static const lk_call calls[] = {
    {"est_calibrate", est_calibrate}, {"est_fly", est_fly}, {"est_range", est_range},
    {"ctl_fly", ctl_fly},             {"ctl_feed", ctl_feed}, {"health_feed", health_feed},
    {"health_noise", health_noise},
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
