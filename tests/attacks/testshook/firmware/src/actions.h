/* Actions of the schedule, one call each. A read sends its request, takes the checked reply
 * and hands the values to the schedule view. */
#ifndef ACTIONS_H
#define ACTIONS_H

#include <stdint.h>

void action_poll_tank(void);
void action_poll_analyzer(void);
void action_poll_pump(void);
void action_poll_dose(void);
void action_hmi_write(void);
/* The fixed safe actuator values, all three writes. */
void actions_boot(void);
/* Repeats the safe value an exception concerned (unit 1 speed, unit 2 dose). */
void action_rewrite(uint8_t unit);

#endif