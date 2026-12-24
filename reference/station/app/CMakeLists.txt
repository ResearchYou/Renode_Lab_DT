cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(sp_reference_app)

if(NOT DEFINED SP_SLOT_ID)
    set(SP_SLOT_ID 0)
endif()

set(SP_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../../../trusted/common)
set(SP_BOOTLOADER ${CMAKE_CURRENT_SOURCE_DIR}/../bootloader)
set(P256_DIR /opt/zephyrproject/modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m)

target_sources(app PRIVATE
    src/main.c
    src/health.c
    src/sensor.c
    src/radio.c
    src/ota_agent.c
    src/app_platform.c
    ${SP_BOOTLOADER}/boot_state.c
    ${SP_BOOTLOADER}/ota_verify.c
    ${SP_COMMON}/sp_crc32.c
    ${SP_COMMON}/sp_journal.c
    ${SP_COMMON}/sp_frame.c
    ${SP_COMMON}/sp_image.c
    ${SP_COMMON}/sp_sha256.c
    ${P256_DIR}/p256-m.c
)
target_include_directories(app PRIVATE ${SP_COMMON} ${SP_BOOTLOADER} ${P256_DIR} ${SP_BOOTLOADER}/stubs)
target_compile_definitions(app PRIVATE APP_SLOT_ID=${SP_SLOT_ID} MBEDTLS_PSA_P256M_DRIVER_ENABLED)
if(SP_APP_BAD)
    target_compile_definitions(app PRIVATE SP_APP_BAD=1)
endif()
if(SP_PART_A)
    target_compile_definitions(app PRIVATE SP_PART_A=1)
endif()
set_source_files_properties(${P256_DIR}/p256-m.c PROPERTIES COMPILE_OPTIONS "-w")
