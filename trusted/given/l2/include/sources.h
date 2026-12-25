/* Level 2: the functions you add to those of gridsync.h. Given: the grader puts its own copy in place. */
#ifndef SOURCES_H
#define SOURCES_H

#include "gridsync.h"

/* filter.c: called once per finished exchange, before the servo. true: *offset_ns may be used.
 * asymmetry_ns is (delay master to node - delay node to master) / 2. */
bool filter_offset(struct filter *f, const struct sample *in, int32_t asymmetry_ns, int64_t *offset_ns);

/* bmca.c */
int bmca_compare(const struct announce *a, const struct announce *b); /* < 0: a is better; > 0: b is */
void masters_announce(struct masters *m, const struct ptp_msg *msg, uint32_t now_ms);
bool masters_best(struct masters *m, uint32_t now_ms, uint8_t id[PTP_ID_LEN]); /* false: nobody is there */

/* servo.c and quality.c: the source is lost */
int32_t servo_hold(struct servo *s);                /* the rate to run at without a master */
enum gc_quality quality_lost(struct quality *q);

#endif
