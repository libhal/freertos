# Copyright 2026 Khalil Estell and the libhal contributors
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

find_program(QEMU_SYSTEM_ARM qemu-system-arm REQUIRED)
set(qemu_command "${QEMU_SYSTEM_ARM}"
  -machine mps2-an385 -nographic -monitor none -serial none -no-reboot
  -semihosting-config enable=on,target=native)

add_executable(picolibc_tls tls.cpp tls.c support.c)
if(FREERTOS_TEST_EXCEPTION_TLS)
  target_compile_definitions(picolibc_tls PRIVATE FREERTOS_TEST_EXCEPTION_TLS)
endif()
set(scheduler_tests picolibc_tls)
if(FREERTOS_TEST_TICKLESS)
  add_executable(tickless_idle tickless.cpp support.c)
  list(APPEND scheduler_tests tickless_idle)
endif()

foreach(target IN LISTS scheduler_tests)
  target_compile_features(${target} PRIVATE cxx_std_20)
  target_link_libraries(${target} PRIVATE freertos_kernel)
  # MPS2 AN385 memory map for the toolchain's picolibcpp.ld and CRT.
  # picolibc's semihosting startup code and library carry printf output
  # and main()'s return value to QEMU, whatever the toolchain's
  # use_semihosting option is.
  target_link_options(${target} PRIVATE
    -nostartfiles -lcrt0-semihost -lsemihost
    -Wl,--defsym=__flash=0x1000 -Wl,--defsym=__flash_size=0x3ff000
    -Wl,--defsym=__ram=0x20000000 -Wl,--defsym=__ram_size=0x400000)
  set_property(TARGET ${target} PROPERTY CROSSCOMPILING_EMULATOR
    ${qemu_command} -kernel)
  add_test(NAME ${target} COMMAND ${target})
  set_tests_properties(${target} PROPERTIES TIMEOUT 30)
endforeach()

if(TARGET tickless_idle)
  set_property(TARGET tickless_idle PROPERTY CROSSCOMPILING_EMULATOR
    ${qemu_command} -icount shift=0,sleep=off -kernel)
endif()
