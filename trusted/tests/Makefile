CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2 -ffp-contract=off
CPPFLAGS += -I../common

COMMON = ../common/pg_frame.c ../common/pg_safety.c ../common/pg_press.c ../common/pg_inject.c \
         ../common/pg_operator.c
HEADERS = $(wildcard ../common/*.h)

all: test_main pg_trace

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON)

pg_trace: pg_trace.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ pg_trace.c $(COMMON)

clean:
	rm -f test_main pg_trace

.PHONY: all clean