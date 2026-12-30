/* MedPanel: the harness's interface (SPEC section 7). The student writes src/mp_pure.c and
 * src/medpanel.c. Do not change.
 */
#ifndef MEDPANEL_H
#define MEDPANEL_H

#include <stdbool.h>
#include <stdint.h>

#define MP_COLUMNS 24
struct mp_pump { int16_t flow_mlh, reservoir_ml, pressure_mmhg, air_ul, battery_pct; };
uint32_t mp_now_us(void);
void     mp_sleep_us(uint32_t us);                     /* sleeps on the 500 us tick */
void     mp_pump_read(struct mp_pump *p);              /* snapshot of the plant's registers */
uint8_t  mp_input_read(void);                          /* bit0 A, bit1 B, bit2 silence, bit3 ack, bit4 push (1 high/pressed) */
void     mp_on_input(void (*cb)(void));                /* every edge of those lines, IRQ context (optional) */
void     mp_display_write(uint8_t row, uint8_t col, const char *text, uint8_t n); /* col+n <= 24 */
void     mp_buzzer(int on);
void     mp_lamp(int on);
void     mp_app(void);                                 /* main calls it after set-up */

#endif