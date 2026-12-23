cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(pg_plant)

set(PG_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)
set(PG_NODE ${CMAKE_CURRENT_SOURCE_DIR}/../node_common)

target_sources(app PRIVATE
    src/main.c
    ${PG_NODE}/pg_node.c
    ${PG_COMMON}/pg_frame.c
    ${PG_COMMON}/pg_safety.c
    ${PG_COMMON}/pg_press.c
    ${PG_COMMON}/pg_operator.c
)
target_include_directories(app PRIVATE ${PG_COMMON} ${PG_NODE})

# The plant model is bit-identical to plant_ref.py only without FMA contraction.
target_compile_options(app PRIVATE -ffp-contract=off)