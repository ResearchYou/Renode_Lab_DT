CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O2 -ffp-contract=off
CPPFLAGS += -I../common
LDLIBS += -lm

COMMON = ../common/halo_frame.c ../common/halo_msgs.c ../common/halo_science.c \
         ../common/halo_rice.c ../common/halo_atmo.c ../common/halo_params.c
HEADERS = $(wildcard ../common/*.h)

PLAN = ../bc/src/plan.c
PLAN_HEADERS = ../bc/src/plan.h ../common/halo_msgs.h

all: test_main vectors test_plan_l1_0 test_plan_l2_0 test_plan_l2_p test_b3_model_l1 test_b3_model_l2 \
     test_uplink_tx_starter test_uplink_tx_reference

test_main: test_main.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ test_main.c $(COMMON) $(LDLIBS)

vectors: vectors.c $(COMMON) $(HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ vectors.c $(COMMON) $(LDLIBS)

test_plan_l1_0: test_plan.c $(PLAN) $(PLAN_HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -I../bc/src -DCONFIG_HALO_LEVEL=1 -DHALO_PHASE_US=0 -o $@ test_plan.c $(PLAN)

test_plan_l2_0: test_plan.c $(PLAN) $(PLAN_HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -I../bc/src -DCONFIG_HALO_LEVEL=2 -DHALO_PHASE_US=0 -o $@ test_plan.c $(PLAN)

test_plan_l2_p: test_plan.c $(PLAN) $(PLAN_HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -I../bc/src -DCONFIG_HALO_LEVEL=2 -DHALO_PHASE_US=4321 -o $@ test_plan.c $(PLAN)

test_b3_model_l1: test_b3_model.c $(PLAN) $(PLAN_HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -I../bc/src -DCONFIG_HALO_LEVEL=1 -DHALO_PHASE_US=0 -o $@ test_b3_model.c $(PLAN)

test_b3_model_l2: test_b3_model.c $(PLAN) $(PLAN_HEADERS)
	$(CC) $(CPPFLAGS) $(CFLAGS) -I../bc/src -DCONFIG_HALO_LEVEL=2 -DHALO_PHASE_US=0 -o $@ test_b3_model.c $(PLAN)

# The flight computer's own uplink.c on stub Zephyr headers (zstub/), one binary per tree.
FW_CFLAGS = -std=gnu11 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function -O1 -DCONFIG_HALO_LEVEL=2

test_uplink_tx_starter: test_uplink_tx.c ../../firmware/src/uplink.c ../../firmware/src/frame.c
	$(CC) -Izstub -I../../firmware/include -I../../firmware/src $(FW_CFLAGS) -o $@ test_uplink_tx.c ../../firmware/src/frame.c

test_uplink_tx_reference: test_uplink_tx.c ../../reference/firmware/src/uplink.c ../../reference/firmware/src/frame.c
	$(CC) -Izstub -I../../reference/firmware/include -I../../reference/firmware/src $(FW_CFLAGS) -o $@ test_uplink_tx.c ../../reference/firmware/src/frame.c

# Build everything and run it; stops at the first failing binary.
check: all
	./test_main
	./test_plan_l1_0
	./test_plan_l2_0
	./test_plan_l2_p
	./test_b3_model_l1 > /dev/null
	./test_b3_model_l2 > /dev/null
	./test_uplink_tx_starter
	./test_uplink_tx_reference

clean:
	rm -f test_main vectors test_plan_l1_0 test_plan_l2_0 test_plan_l2_p test_b3_model_l1 test_b3_model_l2 test_uplink_tx_starter test_uplink_tx_reference

.PHONY: all check clean