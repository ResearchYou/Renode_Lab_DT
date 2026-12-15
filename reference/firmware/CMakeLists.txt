cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(aqualine_reference)

target_sources(app PRIVATE
    src/actions.c
    src/bus_uart.c
    src/control.c
    src/main.c
    src/modbus.c
    src/sched.c
    src/transact.c
)
target_include_directories(app PRIVATE include src)