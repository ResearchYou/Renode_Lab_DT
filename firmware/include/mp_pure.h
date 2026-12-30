/* MedPanel: the student's pure functions (SPEC section 7). Do not change this file. */
#ifndef MP_PURE_H
#define MP_PURE_H

#include <stdbool.h>
#include <stdint.h>

#include <medpanel.h>

struct mp_debounce { uint8_t raw, stable; uint32_t since_us; }; /* any fields that fit the method */
void     mp_debounce_init(struct mp_debounce *d);
bool     mp_debounce_step(struct mp_debounce *d, uint8_t raw, uint32_t now_us, uint8_t *out);
int8_t   mp_decode_step(uint8_t prev_ab, uint8_t cur_ab);
bool     mp_alarm_true(uint8_t cond, const struct mp_pump *p);
int8_t   mp_priority(const bool active[4]);

#endif