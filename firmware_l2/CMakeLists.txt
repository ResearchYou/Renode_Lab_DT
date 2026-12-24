cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(pg_channel)

target_sources(app PRIVATE
    src/main.c
    src/crossmon.c
    src/inputs.c
    src/pg_codec.c
    src/scan.c
    src/stroke.c
    src/supervision.c
    src/twohand.c
    src/valvemon.c
)
target_include_directories(app PRIVATE include src)
target_compile_options(app PRIVATE -ffp-contract=off)