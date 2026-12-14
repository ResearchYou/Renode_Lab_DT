cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(field_node)

set(AQUALINE_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)

target_sources(app PRIVATE
    src/main.c
    src/bus.c
    src/faults.c
    src/units.c
    ${AQUALINE_COMMON}/mb_crc.c
    ${AQUALINE_COMMON}/mb_frame.c
    ${AQUALINE_COMMON}/mb_slave.c
    ${AQUALINE_COMMON}/plant_model.c
)
target_include_directories(app PRIVATE ${AQUALINE_COMMON})

# The plant model is bit-identical to plant_ref.py only without FMA contraction.
target_compile_options(app PRIVATE -ffp-contract=off)