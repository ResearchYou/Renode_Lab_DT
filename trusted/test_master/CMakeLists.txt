cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(test_master)

set(AQUALINE_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)

target_sources(app PRIVATE
    src/main.c
    ${AQUALINE_COMMON}/mb_crc.c
)
target_include_directories(app PRIVATE ${AQUALINE_COMMON})