/* UndaVerde: pure functions (yours, host tested) and the helpers of the harness (given).
 * Do not change this file. Times are bench milliseconds.
 */
#ifndef UNDAVERDE_CORRIDOR_H
#define UNDAVERDE_CORRIDOR_H

#include <stddef.h>
#include <stdint.h>

#include "cfg.h"

/* Lamp bits, the order of port B pins 0..7. */
#define LAMP_MAIN_R  0x01u
#define LAMP_MAIN_Y  0x02u
#define LAMP_MAIN_G  0x04u
#define LAMP_CROSS_R 0x08u
#define LAMP_CROSS_Y 0x10u
#define LAMP_CROSS_G 0x20u
#define LAMP_PED_R   0x40u
#define LAMP_PED_G   0x80u

enum phase {
	PH_G_MAIN, PH_Y_MAIN, PH_AR_MAIN, PH_G_CROSS, PH_Y_CROSS, PH_AR_CROSS,
	PH_FLASH_START, PH_ALLRED_START, PH_FAIL_FLASH, PH_PREEMPT_G, PH_WAIT_ALIGN
	/* Level 1 uses neither PH_WAIT_ALIGN (from level 2 on) nor PH_PREEMPT_G (level 3). */
};

#define PED_NONE  0
#define PED_WALK  1
#define PED_CLEAR 2 /* flashing green */

/* ---- the RS-485 frames (level 2): <addr><type><len><payload><crc16 big endian> ---- */

#define FRAME_MAX_PAYLOAD 16
#define FRAME_MAX_LEN (3 + FRAME_MAX_PAYLOAD + 2)
#define FRAME_ADDR_BROADCAST 0x0F
#define FRAME_ADDR_NODE0 0x10 /* controller i is 0x10 + i */

#define FRAME_TYPE_SYNC    0x01 /* u32 corridor time, bench ms */
#define FRAME_TYPE_PLAN    0x02 /* u16 cycle, u16 main, u16 offsets[4] */
#define FRAME_TYPE_PREEMPT 0x03 /* u8 group, 0 = MAIN, 1 = CROSS */
#define FRAME_TYPE_RELEASE 0x04 /* u8 group */
#define FRAME_TYPE_RESET   0x05 /* u8 group */

struct frame {
	uint8_t addr, type, len;
	uint8_t payload[FRAME_MAX_PAYLOAD];
};

/* ---- pure functions (src/seq.c, src/plan.c, src/frame.c) ---- */

/* CRC-16/CCITT-FALSE of len bytes. */
int crc16_ccitt_false(const uint8_t *buf, size_t len);
/* One whole frame: 0 ok, <0 bad length or CRC. */
int frame_parse(const uint8_t *buf, size_t len, struct frame *out);
/* The payload of a PLAN frame, all numbers big endian: 0 ok, <0 bad. */
int plan_decode(const struct frame *f, struct plan *p);

/* Flashing-green clearance for a crossing: 1.2 m/s street at the 10x clock, rounded up. */
uint32_t clearance_ms(uint32_t width_mm);
/* Plan offset of a progression travel time: 2 ms before it, modulo the cycle; 0 for 0. */
uint32_t offset_for_travel(uint32_t travel_ms, uint32_t cycle_ms);
/* Position in the cycle, 0..cycle-1; 0 is the start of MAIN green. */
uint32_t corridor_phase(uint32_t corridor_ms, uint32_t offset_ms, uint32_t cycle_ms);
/* Rate correction: -200 ppm per ms of phase error, within +/-600 ppm. */
int32_t slew_ppm(int32_t phase_err_ms);
/* The normal cycle (the six phases from PH_G_MAIN to PH_AR_CROSS). Returns 1 and sets
 * *next when the phase ph has lasted long enough after elapsed_ms, otherwise returns 0.
 * *consume is 1 when this step takes one pending pedestrian request, else 0.
 * No step depends on width_mm. */
int seq_step(enum phase ph, uint32_t elapsed_ms, int pending,
	     const struct plan *p, uint32_t width_mm,
	     enum phase *next, int *consume);
/* The lamp mask. ped_mode is PED_*, flash_on the state of the flashing lamp (start-up,
 * fail-safe or clearance), preempt_group 0 = MAIN, 1 = CROSS (level 3; 0 before). No lamp
 * depends on ped_clear_ms. */
uint32_t seq_aspects(enum phase ph, uint8_t ped_mode, int flash_on,
		     int preempt_group, uint32_t ped_clear_ms);

/* ---- helpers of the harness (src/main.c, src/rs485.c) ---- */

struct uv_edge {
	int level;    /* 1 = contact closed (button) or fault line high */
	int64_t t_ms; /* uptime when the interrupt handler ran */
};

/* Milliseconds since boot, this controller's own clock. */
int64_t uv_now_ms(void);
/* Sleep until uv_now_ms() reaches t_ms; returns at once if it already has. */
void uv_sleep_until_ms(int64_t t_ms);
/* Drive all eight lamps in one port write. */
void uv_lamps(uint32_t mask);
/* The next button edge the interrupt saw, oldest first: 1 and *e, or 0. Every interrupt of
 * the contact is delivered once, not debounced; up to 64 can wait. */
int uv_button_get(struct uv_edge *e);
/* The same for the lamp-fault line. */
int uv_fault_get(struct uv_edge *e);
/* The next byte received on the RS-485 bus: 1 and *byte, or 0. */
int uv_bus_get(uint8_t *byte, int64_t *t_ms);
/* Send len bytes on the bus (blocks while the UART takes them). */
void uv_bus_send(const uint8_t *buf, size_t len);

/* ---- yours (src/control.c): the control loop, called once by main(), never returns ---- */
void uv_control(const struct uv_cfg *cfg);

#endif
