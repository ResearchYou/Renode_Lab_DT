#ifndef SP_OTA_AGENT_H
#define SP_OTA_AGENT_H

#include <stdbool.h>
#include <stdint.h>

#include "sp_frame.h"

void ota_agent_init(void);
void ota_agent_handle_frame(const struct sp_frame *f);
void ota_agent_poll(uint64_t now_us);
uint64_t ota_agent_next_deadline_us(uint64_t now_us);

#endif
