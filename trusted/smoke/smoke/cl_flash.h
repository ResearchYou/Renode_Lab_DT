/* CargoLog smoke firmware: the driver's interface. */
#ifndef CL_FLASH_H
#define CL_FLASH_H

#include "cl.h"

uint32_t cl_flash_id(void);
uint8_t cl_flash_status(void);
void cl_flash_read(uint16_t page, uint8_t buf[CL_PAGE]);
bool cl_flash_program(uint16_t page, const uint8_t buf[CL_PAGE]); /* false: fail bit */
bool cl_flash_erase(uint8_t sector);                              /* false: fail bit */

/* CL_RESETS_IN_A_WRITE: the next program asks for a system reset while the chip is busy */
extern bool cl_flash_reset_next;

#endif
