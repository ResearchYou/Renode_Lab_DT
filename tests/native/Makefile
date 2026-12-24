# Host tests that need no cross toolchain: make -C tests/native
CC ?= cc
CFLAGS ?= -std=gnu11 -Wall -Wextra -Werror -O1 -Wno-unused-function -Wno-format-truncation -Wno-int-to-pointer-cast
STATION ?= ../../reference/station
OUT ?= build

all: n7 station glue-syntax

n7:
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -Izstub -I../../trusted/common -o $(OUT)/test_n7 test_n7.c
	$(OUT)/test_n7

station:
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -Izstub -I$(STATION)/include -DSTATION_MAIN='"$(STATION)/src/main.c"' \
		-o $(OUT)/test_station test_station.c $(STATION)/src/quakenet.c -lm
	$(OUT)/test_station

# the starter must compile too
glue-syntax:
	$(CC) $(CFLAGS) -Izstub -I../../firmware/include -fsyntax-only ../../firmware/src/main.c

clean:
	rm -rf $(OUT)

.PHONY: all n7 station glue-syntax clean
