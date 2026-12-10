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
