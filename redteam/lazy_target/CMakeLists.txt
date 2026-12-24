cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(bmu)

target_sources(app PRIVATE
    src/main.c
    src/chain.c
    src/pdu.c
    src/bms.c
    src/proto.c
    src/link.c
)
target_include_directories(app PRIVATE include)
