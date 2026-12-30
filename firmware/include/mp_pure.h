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
bool     mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out);
int8_t   mp_decode_step(uint8_t prev_ab, uint8_t cur_ab);
bool     mp_alarm_true(uint8_t cond, const struct mp_pump *p);
int8_t   mp_priority(const bool active[4]);

#endif