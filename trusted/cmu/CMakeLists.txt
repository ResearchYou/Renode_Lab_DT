cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(cmu)

set(VC_COMMON ${CMAKE_CURRENT_SOURCE_DIR}/../common)

target_sources(app PRIVATE
    src/main.c
    src/chain.c
    src/model.c
    ${VC_COMMON}/chain_frame.c
    ${VC_COMMON}/pack_model.c
    ${VC_COMMON}/stimulus.c
)
target_include_directories(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/.. ${VC_COMMON})

# The pack model is bit-identical to pack_ref.py only without FMA contraction.
target_compile_options(app PRIVATE -ffp-contract=off)