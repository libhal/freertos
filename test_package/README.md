# Kernel integration tests

> [!NOTE]
> **AI authorship:** The tickless test, example and accompanying analysis were
> generated and written by **GPT Sol (OpenAI)** on **2026-12-09**. Maintainer
> authorship or thorough human review is not implied.

`main.c` and `main.cpp` link C/C++ applications against the selected package.
CMake also checks that omitting the tick-setup hook fails to link. Tickless
builds must generate `configUSE_TICKLESS_IDLE=2` and fail to link without the
application sleep hook.

`tls.cpp` exercises native TLS across task switches. `tickless.cpp` is a
separate, statically allocated scheduler test and application-owned timer
example for **QEMU MPS2 AN385**, using its CMSDK APB timers at 25 MHz:

- Timer 0 provides a free-running elapsed-time counter.
- Timer 1 provides periodic scheduler ticks, then a longer wake interval while
  idle. Its ISR calls the kernel tick handler.
- SysTick provides an independent early-wake ISR that notifies the worker.

CMake assigns QEMU through each scheduler executable's
`CROSSCOMPILING_EMULATOR` property. CTest names those executable targets and
automatically prefixes QEMU and its arguments when running them. A toolchain
can set `CMAKE_CROSSCOMPILING_EMULATOR` to initialize that property for its
executables; the tests here select the AN385 arguments explicitly. The main
kernel CMake project builds static libraries and has no executable tests.

The sleep hook masks interrupts with PRIMASK, rechecks the scheduler, sleeps
with `WFI`, reconciles elapsed time, and restores the tick phase before pending
ISRs run. It leaves the deadline tick to the normal timer ISR so the example
also works with FreeRTOS 10.6.0. The example assumes servicing a wake takes less
than one tick; it deliberately limits sleeps to a small counter-safe interval.
It is a test application, not a portable power-management implementation.

The checks cover finite delays, fewer periodic tick interrupts while idle,
timer-limited sleeps, early ISR notifications before a complete tick, sleep
cancellation after a task becomes ready, no timed task deadlines, independent
counter rollover and kernel tick rollover. Idle and worker tasks are static.

CI uses Ubuntu 26.04's packaged `qemu-system-arm`. QEMU 10.0.2 also passed
both tick widths on Ubuntu 24.04; that runner's QEMU 8.2.2 failed the finite
sleep-deadline check. The [comparison run](https://github.com/libhal/freertos/actions/runs/48317188387)
records both versions executing identical firmware on the same runner.

Run both scheduler tests with:

```sh
conan create . --version=11.3.3 --build=missing --build='freertos/*' \
  -pr:h hal/tc/llvm-23 -pr:h hal/bare/cortex-m3 \
  -s:h build_type=MinSizeRel -o 'freertos/*:configUSE_TICKLESS_IDLE=True' \
  -c tools.cmake.cmake_layout:test_folder=/tmp/freertos-tickless-32 \
  -c user.freertos:run_qemu=True
```

Repeat with `-o 'freertos/*:configUSE_16_BIT_TICKS=True'` and a separate test
folder to check 16-bit kernel tick rollover. Routine CI runs both variants on
the current kernel and link-checks the CM0, CM3 and CM4F ports. The historical
10.6.0 version can be selected explicitly for the same checks.

QEMU validates scheduler/timer integration. It does not measure board power,
deep-sleep clock retention, oscillator startup latency or physical wake timing.
