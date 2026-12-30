/* CargoLog, your pure functions.  Stubs. */
#include "cl_pure.h"

uint16_t cl_code(const uint8_t prot[248])
{
	(void)prot;
	return 0;
}

enum cl_fix cl_correct(uint8_t page[CL_PAGE])
{
	(void)page;
	return CL_BROKEN;
}

void cl_pack(uint8_t page[CL_PAGE], uint16_t lpn, uint32_t seq, const uint8_t data[CL_DATA])
{
	(void)page;
	(void)lpn;
	(void)seq;
	(void)data;
}

enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq)
{
	(void)page;
	(void)lpn;
	(void)seq;
	return CL_BAD;
}

bool cl_newer(uint32_t seq, bool have, uint32_t have_seq)
{
	(void)seq;
	(void)have;
	(void)have_seq;
	return false;
}
