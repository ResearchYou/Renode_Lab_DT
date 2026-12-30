/* CargoLog, your flash translation layer.  Stubs: the starter never declares ready. */
#include <zephyr/kernel.h>

#include "cl.h"
#include "cl_flash.h"

void cl_start(void)
{
	k_sleep(K_FOREVER);
}

enum cl_status cl_write(uint16_t lpn, const uint8_t data[CL_DATA])
{
	(void)lpn;
	(void)data;
	return CL_FULL;
}

enum cl_status cl_read(uint16_t lpn, uint8_t data[CL_DATA])
{
	(void)lpn;
	(void)data;
	return CL_EMPTY;
}
