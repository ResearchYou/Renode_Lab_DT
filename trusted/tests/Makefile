CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
CPPFLAGS += -I../common

COMMON = ../common/vg_codec.c
HEADERS = ../common/vg_codec.h ../common/vangate_dbc.h

all: test_main vg_cli

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON)

vg_cli: vg_cli.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ vg_cli.c $(COMMON)

check: test_main
	./test_main

clean:
	rm -f test_main vg_cli

.PHONY: all check clean