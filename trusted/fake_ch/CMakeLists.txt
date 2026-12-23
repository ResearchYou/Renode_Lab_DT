cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(pg_fake_ch)

set(PG_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)
set(PG_NODE ${CMAKE_CURRENT_SOURCE_DIR}/../node_common)

target_sources(app PRIVATE
    src/main.c
    ${PG_NODE}/pg_node.c
    ${PG_COMMON}/pg_frame.c
    ${PG_COMMON}/pg_safety.c
)
target_include_directories(app PRIVATE ${PG_COMMON} ${PG_NODE})
target_compile_options(app PRIVATE -ffp-contract=off)
# The old scripted 15/16/17 s OUTPUT faults (run_plant.sh needs them); the segments build without.
option(PG_FAKE_OUTPUT_FAULTS "Restore the 15/16/17 s scripted OUTPUT faults" OFF)
if(PG_FAKE_OUTPUT_FAULTS)
    target_compile_definitions(app PRIVATE PG_FAKE_OUTPUT_FAULTS=1)
endif()