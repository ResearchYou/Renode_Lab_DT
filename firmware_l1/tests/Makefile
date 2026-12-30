CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -O2 -Werror=implicit-function-declaration \
          -Werror=int-conversion -Werror=incompatible-pointer-types
CPPFLAGS += -I../include -I../src

SRC = ../src/pg_codec.c ../src/supervision.c ../src/inputs.c ../src/twohand.c \
      ../src/stroke.c ../src/valvemon.c ../src/crossmon.c ../src/scan.c
HEADERS = $(wildcard ../include/*.h ../src/*.h)

all: test_sample

test_sample: test_sample.c $(SRC) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_sample.c $(SRC)

clean:
	rm -f test_sample

.PHONY: all clean