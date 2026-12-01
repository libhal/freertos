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

# FreeRTOS 10.6.0 enables -Weverything for Clang. These diagnostics describe
# intentional C/assembly interfaces and upstream formatting, or checks added
# after this release. Scope the exceptions to upstream targets and keep -Werror.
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
endif()

# Upstream does not declare installable header sets. Attach its pinned headers,
# the selected port header, and our generated configuration to the kernel.
set(kernel_include_directory "${CMAKE_CURRENT_SOURCE_DIR}/third_party/include")
set(port_include_directory
  "${CMAKE_CURRENT_SOURCE_DIR}/third_party/portable/${FREERTOS_PORT_DIRECTORY}")
file(GLOB kernel_headers "${kernel_include_directory}/*.h")
file(GLOB port_headers "${port_include_directory}/*.h")
target_sources(freertos_kernel PUBLIC
  FILE_SET HEADERS
  BASE_DIRS "${kernel_include_directory}" "${port_include_directory}"
    "${FREERTOS_CONFIG_DIRECTORY}"
  FILES ${kernel_headers} ${port_headers}
    "${FREERTOS_CONFIG_DIRECTORY}/FreeRTOSConfig.h")

install(TARGETS freertos_kernel freertos_kernel_port
  ARCHIVE DESTINATION lib
  FILE_SET HEADERS DESTINATION include)
