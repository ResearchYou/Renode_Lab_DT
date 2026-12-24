cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(halo_bc)

target_include_directories(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../common ${CMAKE_CURRENT_SOURCE_DIR}/src)
set(HALO_SCI_N 512 CACHE STRING "Samples per SCI block")
set(HALO_PHASE_US 0 CACHE STRING "Uplink command phase relative to SYNC, microseconds 0..9999")
if(HALO_PHASE_US LESS 0 OR HALO_PHASE_US GREATER 9999)
    message(FATAL_ERROR "HALO_PHASE_US must be 0..9999: ${HALO_PHASE_US}")
endif()
target_compile_definitions(app PRIVATE HALO_SCI_N=${HALO_SCI_N} HALO_PHASE_US=${HALO_PHASE_US})
# Force-include the n override into every app and common source (see src/sci_n.h).
target_compile_options(app PRIVATE -include ${CMAKE_CURRENT_SOURCE_DIR}/src/sci_n.h)
target_sources(app PRIVATE
    src/main.c
    src/plan.c
    ../common/halo_frame.c
    ../common/halo_msgs.c
    ../common/halo_atmo.c
    ../common/halo_params.c
    ../common/halo_science.c
    ../common/halo_rice.c
)