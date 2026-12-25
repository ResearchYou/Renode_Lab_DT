#ifndef SP_HEALTH_H
#define SP_HEALTH_H

#include <stdbool.h>
#include <stdint.h>

#include "boot_state.h"

extern struct sp_boot_state g_boot_state;

const struct sp_boot_flash_ops *health_flash_ops(void);
int app_flash_erase_slot(uint8_t slot);
int app_flash_write_slot(uint8_t slot, uint32_t off, const uint8_t *data, size_t len);
int app_flash_read_slot(uint8_t slot, uint32_t off, uint8_t *buf, size_t len);
uint32_t app_ts_now_us(void);

/* Append a record with the given fields, updating g_boot_state. */
int app_state_record(uint8_t active, uint8_t pending, uint8_t trial, uint8_t attempts,
                     uint32_t counter, uint8_t image_id, uint32_t progress);

int health_confirm(uint8_t slot, uint32_t version, uint32_t image_counter,
                   const struct sp_boot_state *st);
void health_request_reset(const char *reason) __attribute__((noreturn));

/* Part B trial health gate (sensor reading + STATUS? answered + 20 s timeout). */
void health_start(void);
void health_on_status(void);
void health_poll(uint32_t uptime_ms);
bool health_trial_confirmed(void);

#endif