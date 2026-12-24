#ifndef SP_HEALTH_H
#define SP_HEALTH_H

#include <stdint.h>

#include "boot_state.h"

const struct sp_boot_flash_ops *health_flash_ops(void);
int health_confirm(uint8_t slot, uint32_t version, uint32_t image_counter,
                   const struct sp_boot_state *st);
void health_request_reset(const char *reason);

#endif
