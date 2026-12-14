CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2 -ffp-contract=off
CPPFLAGS += -I../common

COMMON = ../common/chain_frame.c ../common/pack_model.c
HEADERS = $(wildcard ../common/*.h)

all: test_main pack_trace

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON)

pack_trace: pack_trace.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ pack_trace.c $(COMMON)

clean:
	rm -f test_main pack_trace

.PHONY: all clean