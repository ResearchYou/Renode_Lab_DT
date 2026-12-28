/* sc.h: given */
#ifndef SC_H
#define SC_H
#include <stdbool.h>
#include <stdint.h>

#define SC_DUTY_MAX 1000                          /* duty in permille */
struct sc_cmd { uint32_t number; int32_t rpm; };  /* a new number is a new command; 0 stop, below 0 reverse */
void sc_bridge(int hi, int lo, int duty);  /* phase hi switched with duty, lo held low, third floats; */
                                           /* a duty outside 0..1000 is refused, the bridge unchanged  */
void sc_bridge_off(void);
uint8_t sc_hall(void);                     /* A + 2B + 4C */
void sc_on_hall(void (*cb)(uint8_t code, uint32_t t_us));  /* at every edge, in interrupt context:   */
                                           /* the callback may act, or give a semaphore             */
void sc_currents(int32_t ma[3]);           /* signed, into the motor, as of now                      */
void sc_command(struct sc_cmd *c);
uint32_t sc_time_us(void);
void sc_on_overcurrent(void (*cb)(void));  /* the line rose above the rated current (interrupt)      */
bool sc_overcurrent(void);                 /* the line now                                           */
int sc_app(void);                          /* the student's; main calls it after the set-up          */

#endif