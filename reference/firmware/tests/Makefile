CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra -Werror
CFLAGS += -I../include
LDLIBS ?= -lm

SRCS = ../src/fusion.c ../src/control.c ../src/health.c \
       test_main.c test_fusion.c test_control.c test_health.c

all: run

fc_tests: $(SRCS) ../include/fusion.h ../include/control.h ../include/health.h test_common.h
	$(CC) $(CFLAGS) -o $@ $(SRCS) $(LDLIBS)

run: fc_tests
	./fc_tests

clean:
	rm -f fc_tests

.PHONY: all run clean