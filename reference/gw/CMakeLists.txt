cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(vangate_reference_gw)

set(GW_PHASE_US 0 CACHE STRING "Shift of the 50 ms 0x300 cycle in microseconds (phase sweep)")
set(GW_MUT "none" CACHE STRING "Reference gateway mutant name")

set(VG_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../../trusted/common)

target_sources(app PRIVATE
    main.c
    gw_e2e.c
    gw_cluster.c
    gw_doors.c
    ${VG_COMMON}/vg_codec.c
)
target_include_directories(app PRIVATE . ${VG_COMMON})
target_compile_definitions(app PRIVATE GW_PHASE_US=${GW_PHASE_US})

set(GW_MUT_FLAGS "")
foreach(pair
        "no_crc;MUT_NO_CRC"
        "no_counter;MUT_NO_COUNTER"
        "no_dlc_crc_130_1a0;MUT_NO_DLC_CRC_130_1A0"
        "no_timeout;MUT_NO_TIMEOUT"
        "timeout_never_clears;MUT_TIMEOUT_NEVER_CLEARS"
        "recover_after_one;MUT_RECOVER_AFTER_ONE"
        "timeout_50ms;MUT_TIMEOUT_50MS"
        "forward_all;MUT_FORWARD_ALL"
        "use_body_pt_ids;MUT_USE_BODY_PT_IDS"
        "speed_little_endian;MUT_SPEED_LITTLE_ENDIAN"
        "speed_truncated_div;MUT_SPEED_TRUNCATED_DIV"
        "packi_unsigned;MUT_PACKI_UNSIGNED"
        "battlow_on_rounded;MUT_BATTLOW_ON_ROUNDED"
        "brakewarn_never;MUT_BRAKEWARN_NEVER"
        "period_60ms;MUT_PERIOD_60MS"
        "counter_300_stuck;MUT_COUNTER_300_STUCK"
        "doors_30ms_late;MUT_DOORS_30MS_LATE"
        "doors_no_counter;MUT_DOORS_NO_COUNTER"
        "echo_body;MUT_ECHO_BODY")
    list(GET pair 0 mut_name)
    list(GET pair 1 mut_flag)
    if(GW_MUT STREQUAL mut_name)
        list(APPEND GW_MUT_FLAGS ${mut_flag}=1)
    endif()
endforeach()
if(NOT GW_MUT STREQUAL "none" AND NOT GW_MUT_FLAGS)
    message(FATAL_ERROR "unknown GW_MUT=${GW_MUT}")
endif()
if(GW_MUT_FLAGS)
    target_compile_definitions(app PRIVATE ${GW_MUT_FLAGS})
endif()
