/* Provided SkyPatch board sensor: the participant's health gate only sees ready/dead. */
#ifndef SP_SENSOR_H
#define SP_SENSOR_H

#include <stdbool.h>

void sensor_start(void);
bool sensor_ready(void);

#endif
