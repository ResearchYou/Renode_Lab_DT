/* The host twin: the five machines of the Renode script (gen_resc.py), in its order, on one virtual
 * clock.  The gateway is compiled from the tree under test; the clients and devices are the trusted
 * node sources themselves, compiled once per machine.
 *
 *     twin OUT PAGES END_MS      # PAGES holds scada.bin, panel.bin, fridge.bin, rack.bin
 */
#include <stdlib.h>

#include "twin_core.h"

int gw_main(void);
int scada_main(void);
int panel_main(void);
int fridge_main(void);
int rack_main(void);

static const uint8_t *load(const char *dir, const char *name)
{
	char path[4096];
	uint8_t *page = calloc(1, 0x20000);
	FILE *f;

	snprintf(path, sizeof(path), "%s/%s.bin", dir, name);
	f = fopen(path, "rb");
	if (page == NULL || f == NULL || fread(page, 1, 0x20000, f) == 0) {
		fprintf(stderr, "twin: no page %s\n", path);
		exit(2);
	}
	fclose(f);
	return page;
}

int main(int argc, char **argv)
{
	static const struct {
		const char *name;
		int (*entry)(void);
		uint64_t boot;
		int contexts, poll_max, connect_ms;
		bool on_bus, page;
		int bus_rank;
	} machines[] = {
		/* limits: given/prj.conf; trusted/node/client/prj.conf */
		{"gw", gw_main, CAL_BOOT_GW_US, 8, 5, 3000, true, false, 0},
		{"scada", scada_main, CAL_BOOT_CLIENT_US, 20, 3, 500, false, true, 0},
		{"panel", panel_main, CAL_BOOT_CLIENT_US, 20, 3, 500, false, true, 0},
		{"fridge", fridge_main, CAL_BOOT_DEVICE_US, 0, 0, 0, true, true, 2},
		{"rack", rack_main, CAL_BOOT_DEVICE_US, 0, 0, 0, true, true, 1},
	};
	static char logs[5][4096];
	char path[4096];
	FILE *frames;
	uint64_t end_us;

	if (argc != 4) {
		fprintf(stderr, "usage: twin OUT PAGES END_MS\n");
		return 2;
	}
	end_us = strtoull(argv[3], NULL, 10) * 1000 + CAL_RUN_EXTRA_US;
	snprintf(path, sizeof(path), "%s/frames.txt", argv[1]);
	frames = fopen(path, "w");
	if (frames == NULL) {
		fprintf(stderr, "twin: cannot write %s\n", path);
		return 2;
	}
	twin_capture(frames);
	for (int i = 0; i < 5; i++) {
		snprintf(logs[i], sizeof(logs[i]), "%s/%s.log", argv[1], machines[i].name);
		twin_node_add(&(struct twin_node_cfg){
			.name = machines[i].name,
			.log = logs[i],
			.boot_us = machines[i].boot,
			.entry = machines[i].entry,
			.contexts = machines[i].contexts,
			.poll_max = machines[i].poll_max,
			.connect_ms = machines[i].connect_ms,
			.on_bus = machines[i].on_bus,
			.bus_rank = machines[i].bus_rank,
			.page = machines[i].page ? load(argv[2], machines[i].name) : NULL,
		});
	}
	twin_run(end_us);
	fclose(frames);
	return 0;
}
