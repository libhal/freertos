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

project(freertos LANGUAGES C)

add_library(freertos_config INTERFACE)
target_include_directories(freertos_config SYSTEM INTERFACE
  "${FREERTOS_CONFIG_DIRECTORY}")
target_compile_definitions(freertos_config INTERFACE projCOVERAGE_TEST=0)

add_subdirectory("third_party")

# Keep calls to the application hook, but omit the upstream weak setup body.
# See patches/0001-application-owned-tick.patch.
target_compile_definitions(freertos_kernel_port PRIVATE
  LIBHAL_FREERTOS_APPLICATION_TICK=1)

# Older FreeRTOS releases enable -Weverything for Clang. These diagnostics describe
# intentional C/assembly interfaces and upstream formatting, or newer compiler
# checks. Scope exceptions to upstream targets; retain upstream's -Werror.
if(CMAKE_C_COMPILER_ID STREQUAL "Clang")
  foreach(target freertos_kernel freertos_kernel_port)
    target_compile_options(${target} PRIVATE
      -Wno-covered-switch-default
      -Wno-extra-semi-stmt
      -Wno-implicit-void-ptr-cast
      -Wno-missing-noreturn
      -Wno-missing-variable-declarations
      -Wno-newline-eof
      -Wno-padded
      -Wno-unsafe-buffer-usage
      -Wno-unused-macros)
  endforeach()
  # These older heap implementations align storage manually and contain
  # comments/masks that trigger newer Clang diagnostics. Keep exceptions local.
  set_property(SOURCE "${CMAKE_CURRENT_SOURCE_DIR}/third_party/portable/MemMang/heap_4.c"
    TARGET_DIRECTORY freertos_kernel APPEND PROPERTY COMPILE_OPTIONS
    -Wno-cast-align)
  set_property(SOURCE "${CMAKE_CURRENT_SOURCE_DIR}/third_party/portable/MemMang/heap_5.c"
    TARGET_DIRECTORY freertos_kernel APPEND PROPERTY COMPILE_OPTIONS
    -Wno-documentation -Wno-sign-conversion)
endif()

install(TARGETS freertos_kernel freertos_kernel_port ARCHIVE DESTINATION lib)
install(DIRECTORY third_party/include/ DESTINATION include
  FILES_MATCHING PATTERN "*.h")
install(DIRECTORY "third_party/portable/${FREERTOS_PORT_DIRECTORY}/"
  DESTINATION include FILES_MATCHING PATTERN "*.h")
install(FILES "${FREERTOS_CONFIG_DIRECTORY}/FreeRTOSConfig.h"
  DESTINATION include)

option(BUILD_TESTING "Build scheduler integration tests" OFF)
if(BUILD_TESTING)
  enable_language(CXX)
  enable_testing()
  add_subdirectory(tests)
endif()
