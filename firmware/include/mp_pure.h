/* MedPanel: the student's pure functions (SPEC section 7). Do not change this file. */
#ifndef MP_PURE_H
#define MP_PURE_H

#include <stdbool.h>
#include <stdint.h>

#include <medpanel.h>

/* A stable-window debouncer: when `raw` has kept a new value for 30 ms (30000 us of now_us), the
 * call returns true and writes that value to *out; every other call returns false. Starts at 0. */
struct mp_debounce { uint8_t raw, stable; uint32_t since_us; };
void     mp_debounce_init(struct mp_debounce *d);
/* The 30 ms count runs from the call that first saw the new value; at exactly 30000 us it is
 * accepted. */
bool     mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out);
/* A is bit 0 and B is bit 1 of the state. +1 for a clockwise quarter step (states 0, 2, 3, 1,
 * 0), -1 for the other way, 0 when the state did not change and 0 when both lines changed at
 * once. */
int8_t   mp_decode_step(uint8_t prev_ab, uint8_t cur_ab);
/* cond: 0 occlusion, 1 air, 2 reservoir, 3 battery. True when the condition's field is at its
 * trip value or beyond it in the alarm direction. */
bool     mp_alarm_true(uint8_t cond, const struct mp_pump *p);
/* Index of the shown condition, occlusion before air when both hold; -1 when none is active. */
int8_t   mp_priority(const bool active[4]);

#endif