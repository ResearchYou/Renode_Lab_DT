/* The configuration block of one controller (given; do not change).
 *
 * The harness writes the symbols uv_cfg_* of src/main.c after loading the ELF and before the
 * machine runs. The given main() reads them, reads the node id from the two strap pins and
 * passes one struct uv_cfg to uv_control().
 */
#ifndef UNDAVERDE_CFG_H
#define UNDAVERDE_CFG_H

#include <stdint.h>

#define UV_CFG_MAGIC 0x55564346u /* "UVCF" */

struct plan {
	uint32_t cycle_ms;     /* bench ms */
	uint32_t main_ms;      /* MAIN green */
	uint32_t cross_ms;     /* CROSS green; not part of the block: 0 until you derive it */
	uint32_t offset_ms[4]; /* per node */
};

struct uv_cfg {
	uint32_t node;     /* 0..3, from the straps */
	uint32_t width_mm; /* street millimetres of this intersection's pedestrian crossing */
	struct plan plan;  /* the base plan the controller knows at boot */
};

#endif
