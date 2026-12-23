CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2
LIBS ?= -lm

all: test_quakenet
	./test_quakenet

test_quakenet: test_quakenet.c ../src/quakenet.c ../include/quakenet.h
	$(CC) $(CFLAGS) -I../include -o $@ test_quakenet.c ../src/quakenet.c $(LIBS)

clean:
	rm -f test_quakenet

.PHONY: all clean