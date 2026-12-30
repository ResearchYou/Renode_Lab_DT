/* CargoLog, yours (src/cl_pure.c): pure functions, in the host suite. */
#ifndef CL_PURE_H
#define CL_PURE_H

#include <stdbool.h>
#include <stdint.h>

#include "cl.h"

enum cl_fix { CL_CLEAN, CL_CORRECTED, CL_BROKEN };
enum cl_kind { CL_BLANK, CL_GOOD, CL_BAD };

uint16_t cl_code(const uint8_t prot[248]);
enum cl_fix cl_correct(uint8_t page[CL_PAGE]);
void cl_pack(uint8_t page[CL_PAGE], uint16_t lpn, uint32_t seq, const uint8_t data[CL_DATA]);
enum cl_kind cl_check(uint8_t page[CL_PAGE], uint16_t *lpn, uint32_t *seq);
bool cl_newer(uint32_t seq, bool have, uint32_t have_seq);

#endif
