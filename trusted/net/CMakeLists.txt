cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(pg_net)

set(PG_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)
set(PG_NODE ${CMAKE_CURRENT_SOURCE_DIR}/../node_common)

target_sources(app PRIVATE
    src/main.c
    ${PG_COMMON}/pg_frame.c
    ${PG_COMMON}/pg_safety.c
    ${PG_COMMON}/pg_inject.c
)
target_include_directories(app PRIVATE ${PG_COMMON} ${PG_NODE})
target_compile_options(app PRIVATE -ffp-contract=off)
