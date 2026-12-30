/* Host-suite shim: medpanel.h without Zephyr. Provides ARG_UNUSED and then includes the
 * real harness header from firmware/include. */
#ifndef MP_HOST_SHIM_MEDPANEL_H
#define MP_HOST_SHIM_MEDPANEL_H

#ifndef ARG_UNUSED
#define ARG_UNUSED(x) ((void)(x))
#endif

#include_next <medpanel.h>

#endif
