cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(sp_reference_app)

if(NOT DEFINED SP_SLOT_ID)
    set(SP_SLOT_ID 0)
endif()

set(SP_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../../../trusted/common)
set(SP_BOOTLOADER ${CMAKE_CURRENT_SOURCE_DIR}/../bootloader)

target_sources(app PRIVATE
    src/main.c
    src/health.c
    ${SP_BOOTLOADER}/boot_state.c
    ${SP_COMMON}/sp_crc32.c
    ${SP_COMMON}/sp_journal.c
    ${SP_COMMON}/sp_image.c
    ${SP_COMMON}/sp_sha256.c
)
target_include_directories(app PRIVATE ${SP_COMMON} ${SP_BOOTLOADER})
target_compile_definitions(app PRIVATE APP_SLOT_ID=${SP_SLOT_ID})
if(SP_APP_BAD)
    target_compile_definitions(app PRIVATE SP_APP_BAD=1)
endif()
