/* The real cg_page.h, with the plan page where the twin has it instead of the flash address. */
#ifndef TWIN_CG_PAGE_H
#define TWIN_CG_PAGE_H

#include_next "cg_page.h"

const void *twin_page(void);
#undef CG_PAGE_ADDR
#define CG_PAGE_ADDR ((uintptr_t)twin_page())

#endif
