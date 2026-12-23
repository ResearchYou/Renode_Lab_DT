CC ?= cc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror
CPPFLAGS += -I../include
LDLIBS ?= -lm

SRCS = ../src/fusion.c ../src/control.c ../src/health.c test_main.c test_sample.c
HEADERS = ../include/fusion.h ../include/control.h ../include/health.h test_common.h

all: test_sample

test_sample: $(SRCS) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $(SRCS) $(LDLIBS)

clean:
	rm -f test_sample

.PHONY: all clean