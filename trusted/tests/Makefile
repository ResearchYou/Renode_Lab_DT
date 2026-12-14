CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2 -ffp-contract=off
CPPFLAGS += -I../common

COMMON = ../common/mb_crc.c ../common/mb_frame.c ../common/mb_slave.c ../common/plant_model.c
HEADERS = $(wildcard ../common/*.h)

all: test_main plant_trace

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON)

plant_trace: plant_trace.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ plant_trace.c $(COMMON)

clean:
	rm -f test_main plant_trace

.PHONY: all clean
