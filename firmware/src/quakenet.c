/* QuakeNet station logic (starter): filters, STA/LTA detector, network-clock sync,
 * flat-line health and retransmission state. Plain C11, no Zephyr, host-testable.
 * The TODO functions are the station logic you write (core level). */
#include <math.h>
#include <string.h>

#include "quakenet.h"

#define QN_SYNC_WINDOW 8u
#define QN_PI 3.14159265358979323846

/* ---- biquads (RBJ cookbook, a0 = 1) --------------------------------------------------- */

void qn_biquad_init_highpass(struct qn_biquad *f, double fc, double rate)
{
    double w0 = 2.0 * QN_PI * fc / rate;
    double cw = cos(w0);
    double alpha = sin(w0) / (2.0 * sqrt(0.5));
    double a0 = 1.0 + alpha;

    f->b0 = (1.0 + cw) / 2.0 / a0;
    f->b1 = -(1.0 + cw) / a0;
    f->b2 = f->b0;
    f->a1 = -2.0 * cw / a0;
    f->a2 = (1.0 - alpha) / a0;
    f->z1 = 0.0;
    f->z2 = 0.0;
}

void qn_biquad_init_bandpass(struct qn_biquad *f, double lo, double hi, double rate)
{
    double f0 = sqrt(lo * hi);
    double w0 = 2.0 * QN_PI * f0 / rate;
    double alpha = sin(w0) / 2.0;
    double a0 = 1.0 + alpha;

    f->b0 = alpha / a0;
    f->b1 = 0.0;
    f->b2 = -alpha / a0;
    f->a1 = -2.0 * cos(w0) / a0;
    f->a2 = (1.0 - alpha) / a0;
    f->z1 = 0.0;
    f->z2 = 0.0;
}

double qn_biquad_step(struct qn_biquad *f, double x)
{
    double y = f->b0 * x + f->z1;

    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return y;
}

/* ---- STA/LTA detector ------------------------------------------------------------------ */

void qn_detector_init(struct qn_detector *d)
{
    memset(d, 0, sizeof(*d));
    qn_biquad_init_bandpass(&d->bp, 1.0, 10.0, QN_RATE_HZ);
    qn_biquad_init_bandpass(&d->bp2, 1.0, 10.0, QN_RATE_HZ);
    d->armed = true;
}

/* TODO 3 (detect): firmware/src/quakenet.c: qn_detector_step -- update the STA/LTA
 * energies on the band-passed Z sample, trigger at ratio 4.0, re-arm below 1.5 and
 * report one pick time per event. */
bool qn_detector_step(struct qn_detector *d, double z_bandpassed_mg)
{
    (void)d;
    (void)z_bandpassed_mg;
    return false;
}

/* ---- network-clock sync (regression over the last 8 beacons) ---------------------------- */

void qn_sync_init(struct qn_sync *s)
{
    memset(s, 0, sizeof(*s));
}

/* TODO 2 (sync): firmware/src/quakenet.c: qn_sync_on_beacon -- estimate the clock offset
 * and drift from the beacon's network time and its local first-byte receive time. */
void qn_sync_on_beacon(struct qn_sync *s, uint32_t local_rx_us, uint32_t net_us)
{
    (void)s;
    (void)local_rx_us;
    (void)net_us;
}

/* TODO 2 (sync): firmware/src/quakenet.c: qn_sync_net_now -- convert a local timestamp
 * to network time, including the holdover while beacons are missing. */
int64_t qn_sync_net_now(const struct qn_sync *s, uint32_t local_us)
{
    (void)s;
    return (int64_t)local_us;
}

/* ---- flat-line health ------------------------------------------------------------------- */

void qn_health_init(struct qn_health *h)
{
    memset(h, 0, sizeof(*h));
    h->ok = true;
}

/* TODO 5 (health): firmware/src/quakenet.c: qn_health_step -- keep the windowed RMS and
 * flat-line health flag and the noise RMS reported in HEARTBEAT. */
void qn_health_step(struct qn_health *h, double z_mg)
{
    (void)h;
    (void)z_mg;
}

/* ---- retransmission on a missing ACK bit ------------------------------------------------ */

void qn_retx_init(struct qn_retx *r)
{
    memset(r, 0, sizeof(*r));
}

/* TODO 6 (tdma_send): firmware/src/quakenet.c: qn_retx_on_ack -- read your station's ACK
 * bit from the beacon and schedule a retransmission when it is missing (max 3, same seq). */
void qn_retx_on_ack(struct qn_retx *r, uint8_t ack_bitmap, uint8_t station_id, uint32_t sf)
{
    (void)r;
    (void)ack_bitmap;
    (void)station_id;
    (void)sf;
}

/* TODO 6 (tdma_send): firmware/src/quakenet.c: qn_retx_on_sent -- track a sent frame's
 * pending ACK state, retransmission count and repeated sequence number. */
void qn_retx_on_sent(struct qn_retx *r, uint8_t seq, uint32_t sf, bool is_retransmit)
{
    (void)r;
    (void)seq;
    (void)sf;
    (void)is_retransmit;
}
