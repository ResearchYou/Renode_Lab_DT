/* CargoLog: the driver's interface to the translation layer. */
#pragma once

#include "cl.h"

uint32_t cl_flash_id(void);
uint8_t cl_flash_status(void);
void cl_flash_read(uint16_t page, uint8_t buf[CL_PAGE]);
bool cl_flash_program(uint16_t page, const uint8_t buf[CL_PAGE]); /* false: fail bit */
bool cl_flash_erase(uint8_t sector);                              /* false: fail bit */
