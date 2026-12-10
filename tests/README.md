# Kernel integration tests

> [!NOTE]
> Tickless tests and documentation generated and written by **GPT Sol (OpenAI)**,
> **2026-12-09**. Maintainer authorship or thorough review is not implied.

Checks native TLS across task switches and tickless sleep/wakeup on QEMU's
Cortex-M3 MPS2 AN385 board. The root CMake project builds these tests with
`BUILD_TESTING=ON`; `user.freertos:run_qemu=True` enables and runs them through
Conan.

CTest launches QEMU through each executable's `CROSSCOMPILING_EMULATOR`
property.

From the repository root, with the LLVM 23 profiles and `qemu-system-arm`
installed:

```sh
conan create . --version=11.3.3 --build=missing --build='freertos/*' \
  -pr:h hal/tc/llvm-23 -pr:h hal/bare/cortex-m3 \
  -s:h build_type=MinSizeRel -o 'freertos/*:configUSE_TICKLESS_IDLE=True' \
  -c tools.cmake.cmake_layout:test_folder=/tmp/freertos-tickless-32 \
  -c user.freertos:run_qemu=True
```

For 16-bit ticks, add `-o 'freertos/*:configUSE_16_BIT_TICKS=True'` and choose
a different `test_folder`.
