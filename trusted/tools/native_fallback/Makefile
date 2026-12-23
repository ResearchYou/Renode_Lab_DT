# Host native gate for the pre-ps07 fake_ch seed (native_fallback/test_gate.c). The
# reference firmware ships its own firmware/tests/Makefile; run_segments.sh prefers that.
CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
CPPFLAGS += -I../../common

SRC = ../../common/pg_frame.c ../../common/pg_safety.c
HEADERS = $(wildcard ../../common/*.h)

all: test_gate

test_gate: test_gate.c $(SRC) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_gate.c $(SRC)

clean:
	rm -f test_gate

.PHONY: all clean
