cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(timecage_probe)
set(TC_MODE 1 CACHE STRING "1=Q1 loops, 2=Q3/Q4 threads")
set(TC_ITERS_1MS 33000 CACHE STRING "loop iterations for one nominal millisecond")
set(TC_OVERRUN 0 CACHE STRING "1=50 ms job four times longer every 20th release")
set(TC_SAME_PRIO 0 CACHE STRING "1=all four jobs at one priority")
set(TC_VSEC 10 CACHE STRING "virtual seconds after the common epoch")
target_sources(app PRIVATE src/main.c)
target_compile_definitions(app PRIVATE
  TC_MODE=${TC_MODE}
  TC_ITERS_1MS=${TC_ITERS_1MS}
  TC_OVERRUN=${TC_OVERRUN}
  TC_SAME_PRIO=${TC_SAME_PRIO}
  TC_VSEC=${TC_VSEC})