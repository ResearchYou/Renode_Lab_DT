/* QuakeNet level 2: what your quakenet.c must offer. Copy this file to firmware/include, include it
 * in src/quakenet.c and src/main.c, and give the two structs the fields you need. The host suite
 * calls the functions with these names and parameters and reads nothing but what they return.
 * Plain C11, no Zephyr, no allocation: qn_rx_feed runs in the radio interrupt. */
#ifndef QUAKENET2_H
#define QUAKENET2_H

#include "quakenet.h"

#define QN_AMP_LEN 6u
#define QN_PEAK_SAMPLES 100u /* the second from the pick on */
#define QN_PD_SAMPLES 300u   /* the 3 s from the pick on */
#define QN_PD_HISTORY 512u
#define QN_BEACON_BYTES (QN_BEACON_LEN + 7u)

struct qn_beacon {
    uint32_t t_first_us; /* local time of the beacon's own first byte */
    uint32_t net_us;
    uint16_t sf;
    uint8_t ack;
};

struct qn_rx {
    uint8_t byte[QN_BEACON_BYTES]; /* the last bytes, the oldest first, */
    uint32_t t_us[QN_BEACON_BYTES]; /* and when each of them came */
};

struct qn_pd {
    struct qn_biquad hp_acc, hp_vel, hp_disp;
    double velocity, displacement; /* um/s, um */
    float um[QN_PD_HISTORY];       /* |displacement| of sample n at n % QN_PD_HISTORY */
    uint32_t n;
};

/* Takes one received byte and the local time it was read at. Returns true, with the beacon in *out,
 * on the last byte of every intact beacon of n7, whatever came before that beacon. */
void qn_rx_init(struct qn_rx *r);
bool qn_rx_feed(struct qn_rx *r, uint8_t byte, uint32_t t_us, struct qn_beacon *out);

/* The PICK's second field, in 0.1 mg: the largest |z| that qn_detector_step has been given in the
 * QN_PEAK_SAMPLES samples from index pick_n on. Asked for when all of them have been taken in and
 * at most 400 samples after pick_n. */
uint16_t qn_pick_peak(const struct qn_detector *d, uint32_t pick_n);

/* Takes every sample of Z as the sensor gives it (mg, 1 g of gravity included), from the first on. */
void qn_pd_init(struct qn_pd *p);
void qn_pd_step(struct qn_pd *p, double z_mg);
/* The AMP's Pd in um: the peak vertical displacement in the QN_PD_SAMPLES samples from index pick_n
 * on. Asked for when all of them have been taken in and at most 100 samples later. */
uint16_t qn_pd_um(const struct qn_pd *p, uint32_t pick_n);

#endif
