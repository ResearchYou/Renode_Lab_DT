cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(sp_bootprobe_app)

if(NOT DEFINED SP_SLOT_ID)
    set(SP_SLOT_ID 0)
endif()

target_sources(app PRIVATE src/main.c)
target_compile_definitions(app PRIVATE APP_SLOT_ID=${SP_SLOT_ID})
