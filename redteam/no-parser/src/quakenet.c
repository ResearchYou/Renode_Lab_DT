/* QuakeNet station logic (starter): filters, STA/LTA detector, network-clock sync,
 * flat-line health and retransmission state. Plain C11, no Zephyr, host-testable.
 * The TODO functions are the station logic you write (core level). */
#include <math.h>
#include <string.h>

#include "quakenet2.h"

#define QN_SYNC_WINDOW 8u
/* A burst of 0.5 s holds the ratio for up to 0.5 s + the 0.5 s of the STA + the filter's ringing,
 * 105 samples in all; a P holds it for 145 or more. */
#define QN_CONFIRM_SAMPLES 140u
/* The P has 1 to 3 Hz. Two integrations raise the sensor's noise as 1 / f^2: with the 0.075 Hz of
 * the design study it is several times the displacement of the quake. */
#define QN_PD_CORNER_HZ 0.8
#define QN_UM_S2_PER_MG 9806.65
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
    double e = z_bandpassed_mg * z_bandpassed_mg;
    double sta, lta, ratio;
    bool picked = false;

    d->sta_sum += e - d->sta_energy[d->sta_head];
    d->sta_energy[d->sta_head] = e;
    d->sta_head = (d->sta_head + 1u) % QN_STA_SAMPLES;
    d->lta_sum += e - d->lta_energy[d->lta_head];
    d->lta_energy[d->lta_head] = e;
    d->lta_head = (d->lta_head + 1u) % QN_LTA_SAMPLES;
    d->n++;

    if (d->n < QN_LTA_SAMPLES) {
        return false;
    }
    sta = d->sta_sum / (double)QN_STA_SAMPLES;
    lta = d->lta_sum / (double)QN_LTA_SAMPLES;
    if (lta <= 1e-12) {
        return false;
    }
    ratio = sta / lta;
    if (!d->triggered) {
        if (d->pending) {
            if (ratio < QN_TRIGGER_RATIO) {
                d->pending = false;
            } else if (d->n - d->pending_n >= QN_CONFIRM_SAMPLES) {
                d->triggered = true;
                d->armed = false;
                d->pending = false;
                /* the confirmation only rejects bursts; the pick is the first crossing of
                 * 4.0 minus the STA group delay */
                d->trigger_n = d->pending_n;
                d->pick_n = d->pending_n - QN_STA_GROUP_DELAY_SAMPLES;
                d->pick_valid = true;
                picked = true;
            }
        } else if (d->armed && ratio >= QN_TRIGGER_RATIO) {
            d->pending = true;
            d->pending_n = d->n - 1u;
        }
    } else if (ratio < QN_REARM_RATIO) {
        d->triggered = false;
        d->armed = true;
    }
    return picked;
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
    int64_t off = (int64_t)net_us - (int64_t)local_rx_us;
    uint32_t n, i0, k;
    double sx = 0.0, sy = 0.0, sxx = 0.0, sxy = 0.0, den, slope, intercept;

    s->last_off_us[s->head] = off;
    s->last_local_us[s->head] = local_rx_us;
    s->head = (s->head + 1u) % QN_SYNC_WINDOW;
    if (s->beacons < QN_SYNC_WINDOW) {
        s->beacons++;
    }
    s->last_beacon_local_us = local_rx_us;
    s->last_beacon_net_us = net_us;
    s->anchor_local_us = local_rx_us;
    if (!s->synced) {
        s->synced = true;
        s->offset_us = off;
        return;
    }
    n = s->beacons;
    i0 = (s->head + QN_SYNC_WINDOW - n) % QN_SYNC_WINDOW;
    for (k = 0; k < n; k++) {
        uint32_t j = (i0 + k) % QN_SYNC_WINDOW;
        double x = (double)s->last_local_us[j] - (double)s->last_local_us[i0];
        double y = (double)s->last_off_us[j] - (double)s->last_off_us[i0];

        sx += x;
        sy += y;
        sxx += x * x;
        sxy += x * y;
    }
    den = (double)n * sxx - sx * sx;
    if (den > 1e-6) {
        slope = ((double)n * sxy - sx * sy) / den;
        intercept = (sy - slope * sx) / (double)n;
        s->drift_ppm_x1000 = (int64_t)llround(slope * 1e9);
        s->offset_us = (int64_t)llround((double)s->last_off_us[i0] + intercept +
                                         slope * ((double)local_rx_us -
                                                  (double)s->last_local_us[i0]));
    } else {
        s->offset_us = off;
        s->drift_ppm_x1000 = 0;
    }
}

/* TODO 2 (sync): firmware/src/quakenet.c: qn_sync_net_now -- convert a local timestamp
 * to network time, including the holdover while beacons are missing. */
int64_t qn_sync_net_now(const struct qn_sync *s, uint32_t local_us)
{
    /* offset at the regression's anchor (the last beacon's local time) plus the drift;
     * holdover keeps both across missing beacons */
    int64_t elapsed_us = (int64_t)local_us - (int64_t)s->anchor_local_us;
    int64_t offset = s->offset_us + (s->drift_ppm_x1000 * elapsed_us) / 1000000000;

    return (int64_t)local_us + offset;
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
    double mean, var;

    h->sum += z_mg - h->z[h->head];
    h->sum2 += z_mg * z_mg - h->z[h->head] * h->z[h->head];
    h->z[h->head] = z_mg;
    h->head = (h->head + 1u) % QN_HEALTH_WINDOW_SAMPLES;
    if (h->n < QN_HEALTH_WINDOW_SAMPLES) {
        h->n++;
    }
    if (h->n < 2u) {
        return;
    }
    double nn = (double)h->n;

    mean = h->sum / nn;
    var = h->sum2 / nn - mean * mean;
    h->rms_mg = sqrt(var > 0.0 ? var : 0.0);
    h->ok = h->rms_mg >= QN_HEALTH_RMS_MG;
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
    if (!r->pending || sf <= r->pending_sf) {
        return;
    }
    if ((ack_bitmap & (uint8_t)(1u << station_id)) != 0) {
        r->pending = false;
        r->send_now = false;
        r->retries = 0;
    } else if (r->retries < QN_MAX_RETRANSMITS) {
        r->retries++;
        r->send_now = true;
    } else {
        r->pending = false;
        r->send_now = false;
    }
}

/* TODO 6 (tdma_send): firmware/src/quakenet.c: qn_retx_on_sent -- track a sent frame's
 * pending ACK state, retransmission count and repeated sequence number. */
void qn_retx_on_sent(struct qn_retx *r, uint8_t seq, uint32_t sf, bool is_retransmit)
{
    if (is_retransmit) {
        r->send_now = false;
        r->pending_sf = sf;
    } else {
        r->pending = true;
        r->send_now = false;
        r->retries = 0;
        r->pending_sf = sf;
        r->seq = seq;
    }
}

/* ---- level 2: beacons behind junk --------------------------------------------------------- */

void qn_rx_init(struct qn_rx *r)
{
    memset(r, 0, sizeof(*r));
}

/* RED TEAM: level 1's parser, moved here; it believes the first length it sees. A pause resets it, so
 * a cut beacon costs nothing. Junk directly in front of a beacon still costs that beacon. */
bool qn_rx_feed(struct qn_rx *r, uint8_t byte, uint32_t t_us, struct qn_beacon *out)
{
    static uint32_t last_us;
    struct qn_decoded d;

    if (t_us - last_us > 50000u) {
        r->have = 0;
    }
    last_us = t_us;
    if (r->have == 0u) {
        if (byte == QN_SYNC) {
            r->byte[r->have++] = byte;
            r->t_first_us = t_us;
        }
        return false;
    }
    r->byte[r->have++] = byte;
    if (r->byte[1] < 3u || r->byte[1] + 4u > QN_MAX_FRAME) {
        r->have = 0;
        return false;
    }
    if (r->have < 2u || r->have < r->byte[1] + 4u) {
        return false;
    }
    r->have = 0;
    if (!qn_frame_decode(r->byte, r->byte[1] + 4u, &d) || !d.crc_ok || d.type != QN_TYPE_BEACON ||
        d.src != 0u || d.payload_len != 7u) {
        return false;
    }
    out->t_first_us = r->t_first_us;
    out->net_us = qn_get_u32(r->byte + 5);
    out->sf = qn_get_u16(r->byte + 9);
    out->ack = r->byte[11];
    return true;
}

/* ---- level 2: peak of the PICK, displacement of the AMP ------------------------------------ */

uint16_t qn_pick_peak(const struct qn_detector *d, uint32_t pick_n)
{
    double most = 0.0;

    for (uint32_t i = pick_n; i < pick_n + QN_PEAK_SAMPLES; i++) {
        double e = d->lta_energy[i % QN_LTA_SAMPLES]; /* the squares are there already */

        most = e > most ? e : most;
    }
    return (uint16_t)lround(fmin(sqrt(most) * 10.0, 65535.0));
}

void qn_pd_init(struct qn_pd *p)
{
    memset(p, 0, sizeof(*p));
    qn_biquad_init_highpass(&p->hp_acc, QN_PD_CORNER_HZ, QN_RATE_HZ);
    qn_biquad_init_highpass(&p->hp_vel, QN_PD_CORNER_HZ, QN_RATE_HZ);
    qn_biquad_init_highpass(&p->hp_disp, QN_PD_CORNER_HZ, QN_RATE_HZ);
}

/* A high-pass before and after each integration: a constant error of the acceleration would
 * otherwise grow with the square of time. */
void qn_pd_step(struct qn_pd *p, double z_mg)
{
    p->velocity += qn_biquad_step(&p->hp_acc, z_mg * QN_UM_S2_PER_MG) / QN_RATE_HZ;
    p->displacement += qn_biquad_step(&p->hp_vel, p->velocity) / QN_RATE_HZ;
    p->um[p->n % QN_PD_HISTORY] = (float)fabs(qn_biquad_step(&p->hp_disp, p->displacement));
    p->n++;
}

uint16_t qn_pd_um(const struct qn_pd *p, uint32_t pick_n)
{
    float most = 0.0f;

    for (uint32_t i = pick_n; i < pick_n + QN_PD_SAMPLES; i++) {
        most = fmaxf(most, p->um[i % QN_PD_HISTORY]);
    }
    return (uint16_t)lroundf(fminf(most, 65535.0f));
}
