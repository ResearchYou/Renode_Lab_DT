cmake_minimum_required(VERSION 3.20.0)

# The station application. One file is the participant's: src/ota_agent.c. The journal, the slot
# verification and the shared codecs come as lib/libstation.a (trusted/tools/build_images.sh).
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(skypatch_station)

if(NOT DEFINED SP_SLOT_ID)
    set(SP_SLOT_ID 0)
endif()

target_sources(app PRIVATE
    src/main.c
    src/health.c
    src/sensor.c
    src/radio.c
    src/ota_agent.c
    src/app_platform.c
)
target_include_directories(app PRIVATE include)
target_compile_definitions(app PRIVATE APP_SLOT_ID=${SP_SLOT_ID})
if(SP_APP_BAD)
    target_compile_definitions(app PRIVATE SP_APP_BAD=1)
endif()
target_link_libraries(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../lib/libstation.a)
