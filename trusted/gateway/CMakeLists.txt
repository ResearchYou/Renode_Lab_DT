cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(sp_gateway)

set(SP_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)

target_sources(app PRIVATE
    src/main.c
    ${SP_COMMON}/sp_crc32.c
    ${SP_COMMON}/sp_frame.c
    ${SP_COMMON}/sp_image.c
    ${SP_COMMON}/sp_sha256.c
)
target_include_directories(app PRIVATE ${SP_COMMON})
if(DEFINED SP_V2BAD_OFFER_SIZE)
    target_compile_definitions(app PRIVATE SP_V2BAD_OFFER_SIZE=${SP_V2BAD_OFFER_SIZE})
endif()