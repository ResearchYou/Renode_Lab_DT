cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(timecage_smoke LANGUAGES C)

target_sources(app PRIVATE src/main.c src/cage.c src/smoke.c)
target_include_directories(app PRIVATE include)

set(CAGE_STEP_ITERS 800 CACHE STRING "mix iterations of one step")
target_compile_definitions(app PRIVATE CAGE_STEP_ITERS=${CAGE_STEP_ITERS})
foreach(flag SMOKE_ABS SMOKE_ALONE SMOKE_MARKS)
  if(${flag})
    target_compile_definitions(app PRIVATE ${flag}=1)
  endif()
endforeach()
