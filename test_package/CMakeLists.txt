# Copyright 2024 - 2025 Khalil Estell and the libhal contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

cmake_minimum_required(VERSION 3.24)

project(test_package LANGUAGES C CXX)
find_package(freertos REQUIRED CONFIG)
add_executable(test_package_c main.c)
add_executable(test_package_cpp main.cpp)
target_link_libraries(test_package_c PRIVATE freertos)
target_link_libraries(test_package_cpp PRIVATE freertos)

if(FREERTOS_TEST_PICOLIBC_TLS)
  # A real scheduler test, linked even when QEMU execution is not requested.
  add_executable(test_package_tls tls.cpp tls.c main.c)
  target_compile_features(test_package_tls PRIVATE cxx_std_20)
  target_compile_definitions(test_package_tls PRIVATE FREERTOS_TEST_CUSTOM_MAIN)
  if(FREERTOS_TEST_EXCEPTION_TLS)
    target_compile_definitions(test_package_tls PRIVATE FREERTOS_TEST_EXCEPTION_TLS)
  endif()
  target_link_libraries(test_package_tls PRIVATE freertos)
  # MPS2 AN385 memory map, using the toolchain's picolibcpp.ld and CRT.
  target_link_options(test_package_tls PRIVATE
    -Wl,--defsym=__flash=0x1000 -Wl,--defsym=__flash_size=0x3ff000
    -Wl,--defsym=__ram=0x20000000 -Wl,--defsym=__ram_size=0x400000)
endif()

if(FREERTOS_TEST_TICKLESS)
  add_executable(test_package_tickless tickless.cpp main.c)
  target_compile_features(test_package_tickless PRIVATE cxx_std_20)
  target_compile_definitions(test_package_tickless PRIVATE
    FREERTOS_TEST_CUSTOM_MAIN FREERTOS_TEST_OMIT_SLEEP)
  target_link_libraries(test_package_tickless PRIVATE freertos)
  target_link_options(test_package_tickless PRIVATE
    -Wl,--defsym=__flash=0x1000 -Wl,--defsym=__flash_size=0x3ff000
    -Wl,--defsym=__ram=0x20000000 -Wl,--defsym=__ram_size=0x400000)
endif()

if(FREERTOS_TEST_RUN_QEMU)
  if(NOT FREERTOS_TEST_PICOLIBC_TLS)
    message(FATAL_ERROR "The QEMU TLS test requires configUSE_PICOLIBC_TLS=True")
  endif()
  find_program(QEMU_SYSTEM_ARM qemu-system-arm REQUIRED)
  set(qemu_command "${QEMU_SYSTEM_ARM}"
    -machine mps2-an385 -nographic -monitor none -serial none -no-reboot
    -semihosting-config enable=on,target=native)
  enable_testing()
  set_property(TARGET test_package_tls PROPERTY CROSSCOMPILING_EMULATOR
    ${qemu_command} -kernel)
  add_test(NAME picolibc_tls COMMAND test_package_tls)
  set_tests_properties(picolibc_tls PROPERTIES TIMEOUT 30)
  if(FREERTOS_TEST_TICKLESS)
    set_property(TARGET test_package_tickless PROPERTY CROSSCOMPILING_EMULATOR
      ${qemu_command} -icount shift=0,sleep=off -kernel)
    add_test(NAME tickless_idle COMMAND test_package_tickless)
    set_tests_properties(tickless_idle PROPERTIES TIMEOUT 30)
  endif()
endif()

# Enforce the application integration contract with a real executable link.
# Cross toolchains normally set STATIC_LIBRARY for compiler detection.
set(CMAKE_TRY_COMPILE_TARGET_TYPE EXECUTABLE)
set(CMAKE_TRY_COMPILE_CONFIGURATION "${CMAKE_BUILD_TYPE}")
try_compile(missing_tick_setup_links
  SOURCES "${CMAKE_CURRENT_SOURCE_DIR}/main.c"
  COMPILE_DEFINITIONS -DFREERTOS_TEST_OMIT_TICK_SETUP
  LINK_LIBRARIES freertos
  OUTPUT_VARIABLE missing_tick_setup_output)
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/missing_tick_setup.log"
  "${missing_tick_setup_output}")
if(missing_tick_setup_links)
  message(FATAL_ERROR "The kernel linked without application tick setup")
endif()
if(NOT missing_tick_setup_output MATCHES
    "(undefined reference|undefined symbol)[^\n]*vPortSetupTimerInterrupt")
  message(FATAL_ERROR
    "The negative link check failed unexpectedly:\n${missing_tick_setup_output}")
endif()

if(FREERTOS_TEST_TICKLESS)
  try_compile(missing_sleep_hook_links
    SOURCES "${CMAKE_CURRENT_SOURCE_DIR}/main.c"
    COMPILE_DEFINITIONS -DFREERTOS_TEST_OMIT_SLEEP
    LINK_LIBRARIES freertos
    OUTPUT_VARIABLE missing_sleep_hook_output)
  file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/missing_sleep_hook.log"
    "${missing_sleep_hook_output}")
  if(missing_sleep_hook_links OR NOT missing_sleep_hook_output MATCHES
      "(undefined reference|undefined symbol)[^\n]*vPortSuppressTicksAndSleep")
    message(FATAL_ERROR
      "Expected a missing application sleep hook:\n${missing_sleep_hook_output}")
  endif()
endif()
