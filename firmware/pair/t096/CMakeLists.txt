# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
list(APPEND BOARD_ROOT ${CMAKE_CURRENT_SOURCE_DIR})
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(lc_pair_t096)
set(sources main.c visit_store.c lamps.c ptob/tft.c recovery.c ptob/board.c ptob/dc_platform.c ptob/console.c
    ptob/usb_reference_interface.c ../pair.c ../plan.c ../vendor/monocypher.c ../../htv4/main/status.c)
target_sources(app PRIVATE ${sources})
target_include_directories(app PRIVATE .. ../../htv4/main ../../../tools/loracell_r2)
# Materialize PToB's verified USB drivers in the disposable build directory.
include(ptob/cmake/usb_ep0_recovery.cmake)
include(ptob/cmake/usb-cdc-recovery.cmake)
if(NOT DEFINED LC_PAIR_DBM)
    set(LC_PAIR_DBM -9)
endif()
set(binding "pair drive=${LC_PAIR_DBM}/")
target_compile_definitions(app PRIVATE LC_PAIR_DBM=${LC_PAIR_DBM})
foreach(f IN ITEMS ${sources} lamps.h visit_store.h visit_time.h ../phy.h ../rf_profile.h
        ptob/cmake/usb_ep0_recovery.cmake ptob/cmake/usb-cdc-recovery.cmake
        ptob/cmake/usb-ep0-recovery.json ptob/cmake/usb-ep0-recovery.patch
        ptob/cmake/usb-dma-health.json ptob/cmake/usb-dma-health.patch
        ptob/cmake/usb-cdc-recovery.json ptob/cmake/usb-cdc-recovery.patch
        ptob/tools/usb_ep0_recovery.py ptob/tools/usb_cdc_recovery.py recovery.h ptob/app.h ../pair.h ../busy.inc ../diagnostic.h ../field.h ../vendor/monocypher.h ../shadow.h ../follower.h ../../htv4/main/status.h
        prj.conf boards/heltec/t096_r2/Kconfig.t096_r2 boards/heltec/t096_r2/t096_r2_defconfig boards/heltec/t096_r2/t096_r2.dts CMakeLists.txt)
    file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/${f}" hash)
    string(APPEND binding "${hash}")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/${f}")
endforeach()
string(SHA256 id "${binding}")
target_compile_definitions(app PRIVATE LC_SOURCE_ID="${id}")
