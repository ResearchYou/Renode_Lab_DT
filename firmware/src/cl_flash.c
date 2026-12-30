/* CargoLog, your driver of the chip CN128.  Stubs: no SPI frame is sent. */
#include "cl_flash.h"

uint32_t cl_flash_id(void)
{
	return 0;
}

uint8_t cl_flash_status(void)
{
	return 0;
}

void cl_flash_read(uint16_t page, uint8_t buf[CL_PAGE])
{
	(void)page;
	(void)buf;
}

bool cl_flash_program(uint16_t page, const uint8_t buf[CL_PAGE])
{
	(void)page;
	(void)buf;
	return false;
}

bool cl_flash_erase(uint8_t sector)
{
	(void)sector;
	return false;
}
