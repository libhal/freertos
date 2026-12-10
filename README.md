# `libhal/freertos`

[![✅ CI](https://github.com/libhal/freertos/actions/workflows/ci.yml/badge.svg)](https://github.com/libhal/freertos/actions/workflows/ci.yml)

An opinionated, prebuilt distribution of the upstream FreeRTOS kernel for the
libhal ecosystem. The standard configuration is shared across applications:
Conan distributes a separate binary for each architecture, floating-point ABI,
compiler/version, and build type, without baking in a board's CPU frequency.

**Applications must supply the scheduler tick setup.** This package excludes
FreeRTOS's default weak timer setup, so a missing `vPortSetupTimerInterrupt()`
is a link error. The application chooses the timer and configures it using its
actual clock frequency at runtime. No libhal dependency is required to do this.

## Building the package

The package supports FreeRTOS **11.3.3** and retains **10.6.0** for existing
applications. Both build as C static libraries with LLVM/Clang. GCC support
is deferred. There is no libhal or bootstrap dependency.
Install the current profiles once:

```sh
conan config install https://github.com/libhal/conan-config2.git
conan hal setup
conan create . --version=11.3.3 --build=missing \
  -pr:h hal/tc/llvm-23 -pr:h hal/mcu/stm32f103c8
```

Apply the compiler profile before the target profile: the target must override
the compiler profile's native OS and architecture. Generic kernel packages can
use `hal/bare/cortex-m3` instead of an MCU profile. Supported architectures are
`cortex-m0`, `cortex-m0plus`, `cortex-m3`, `cortex-m4`, and `cortex-m4f`.
The non-FPU Cortex-M4 uses the Cortex-M3 port.
The distribution is explicitly single-core and non-MPU
(`configNUMBER_OF_CORES=1`, `configENABLE_MPU=0`).

Conan supplies CMake and Ninja as build tools; the compiler comes from the
profile. The package test compiles and links both C and C++ consumers, including
task creation and scheduler startup. These executables are not run on the host.
It also verifies that linking fails when the application tick setup is missing.

When switching kernel versions, rebuild consumers against the selected
package's headers and generated configuration; kernel task layouts are not an
ABI shared between 10.x and 11.x. FreeRTOS 11 embeds the port objects in
`libfreertos_kernel.a`; the 10.6.0 package has separate kernel and port archives.
Linking the `freertos` CMake target handles either layout.

## Releasing the package

Run the **Deploy 11.3.3** workflow. Leave `upload` disabled to build and link-test
all 15 LLVM architecture and build-type combinations without publishing.
The separate **Deploy 10.6.0** workflow remains available for that version.

Each kernel/compiler pair runs in one job. Conan and the toolchain are set up
once, then all five architectures and three build types are built sequentially.
Every configuration still runs the C/C++ consumer and missing-tick-hook link
checks. Routine CI also checks custom tickless builds for all three ports and
16-bit ticks, then runs the Cortex-M3 TLS and tickless tests in the same job.

With `upload` enabled, the job uploads the kernel packages together after all
of its build and link checks pass. An upload can still publish only part of a
release before failing; retrying it is safe. Uploading requires
`JFROG_LIBHAL_TRUNK_ID_TOKEN_USER` and `JFROG_LIBHAL_TRUNK_ID_TOKEN` as repository
or organization secrets. Package versions follow upstream kernel versions.

## Kernel configuration

Consume the package using `find_package(freertos CONFIG REQUIRED)` and link the
`freertos` target. The installed `FreeRTOSConfig.h` is generated from Conan
options and is the same configuration used to compile the kernel. Configure
options through Conan rather than substituting a different header downstream.

The default scheduler tick rate is 1 kHz, with four implemented priority bits
and an unshifted maximum syscall interrupt priority of 5. Override kernel
settings through Conan when a custom binary is required, for example:

```sh
conan create . --version=11.3.3 --build=missing \
  -pr:h hal/tc/llvm-23 -pr:h hal/mcu/stm32f103c8 \
  -o "freertos/*:configTICK_RATE_HZ=500" \
  -o "freertos/*:configPRIO_BITS=4"
```

`configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY` is an unshifted priority;
the generated header encodes it in the implemented NVIC priority bits.
Applications must set priorities of ISRs that call FreeRTOS accordingly.

Heaps 3, 4, and 5 remain selectable through `FREERTOS_HEAP`. Heap 4 uses
`configTOTAL_HEAP_SIZE` (8192 bytes by default); heap 5 requires the application
to call `vPortDefineHeapRegions()` before allocation. Runtime statistics remain
enabled by default and require the two `_freertos_*` timer hooks, or can be
disabled with `configGENERATE_RUN_TIME_STATS=False`.

## Required application tick setup

Provide `void vPortSetupTimerInterrupt(void)` with C linkage (`extern "C"`
when implemented in C++). FreeRTOS calls it while starting the scheduler, with
interrupts disabled. It must configure the tick source without blocking or
letting C++ exceptions escape.

The application is responsible for:

1. Reading the actual clock frequency and configuring SysTick, or another
   suitable timer, to generate interrupts at `configTICK_RATE_HZ`.
2. Routing each tick interrupt to FreeRTOS's `xPortSysTickHandler` (mapped to
   `SysTick_Handler` by the packaged header). When using another timer, its ISR
   must acknowledge the peripheral interrupt before calling the tick handler.
3. Setting the tick interrupt to the lowest priority required by the port and
   installing the FreeRTOS SVC and PendSV handlers
   (`SVC_Handler` and `PendSV_Handler`).

The tick rate is kernel timekeeping frequency, not CPU frequency, and a context
switch does not necessarily happen on every tick. Applications with different
CPU/timer clocks reuse the same default kernel binary. There is no
`configCPU_CLOCK_HZ` Conan option or generated definition. Changing the kernel
tick rate or another packaged setting still requires a matching custom binary;
do not replace `FreeRTOSConfig.h` just for a consumer.

The tick source belongs to the application. When using libhal, configure it
through the platform's timer/interrupt facilities and do not let another
component reconfigure that timer while the scheduler is running.

## Application-owned tickless idle

Tickless idle is opt-in. Build and consume the kernel with the matching option:

```sh
conan create . --version=11.3.3 --build=missing \
  -pr:h hal/tc/llvm-23 -pr:h hal/bare/cortex-m3 \
  -o 'freertos/*:configUSE_TICKLESS_IDLE=True'
```

The boolean Conan option generates **`configUSE_TICKLESS_IDLE=2`**, FreeRTOS's
[custom tickless mode](https://www.freertos.org/Documentation/02-Kernel/02-Kernel-features/07-Lower-power-support).
It enables the scheduler's idle-time calculation and tick-stepping API while
omitting the upstream SysTick sleep implementation. No additional upstream
patch, CPU-clock constant, or private port timer state is needed. The default
remains `False`; enabling it produces a different Conan package ID.

Alongside `vPortSetupTimerInterrupt()`, the application must implement:

```cpp
#include <FreeRTOS.h>
#include <task.h>

extern "C" void vPortSuppressTicksAndSleep(TickType_t expected_idle_time);
```

The port calls this hook from the idle task, with the scheduler suspended and
interrupts enabled. The argument is an upper bound in kernel ticks, not a
promise that sleep will last that long. A missing hook is a link error. The
hook may return immediately to decline sleep and leave periodic ticks running.
It must not block on an RTOS object, resume the scheduler, or let exceptions
escape.

This illustrative STM32F103C8 platform code uses TIM2/TIM3 for elapsed time and
TIM4 for the scheduler tick and wakeup. Call `initialize_tickless_platform()`
after configuring the board clocks and before `vTaskStartScheduler()`. Use
ordinary Cortex-M Sleep (`SLEEPDEEP=0`), which keeps the APB timers running.
The numbered comments show sleep entry, bounded sleep, time accounting and
restoration. This example uses current libhal APIs; it has not been compiled
or tested on hardware.

```cpp
#include <FreeRTOS.h>
#include <task.h>

import std;
import hal;
import hal.util;
import hal.arm_mcu.cortex_m;
import hal.arm_mcu.stm32f1;

extern "C" void SVC_Handler();
extern "C" void PendSV_Handler();
extern "C" void SysTick_Handler();

namespace {
hal::steady_clock* elapsed_clock;
hal::timed_interrupt* scheduler_timer;
hal::u64 cycles_per_tick;
hal::u64 tick_boundary;

void arm_at(hal::u64 p_deadline) noexcept
{
  auto const now = elapsed_clock->uptime();
  auto const remaining = (p_deadline > now) ? (p_deadline - now) : 0;
  scheduler_timer->schedule(
    hal::duration_from_cycles(elapsed_clock->frequency(), remaining),
    hal::timer_mode::one_shot);
}

struct tick_callback final : hal::timed_callback
{
  void callback() noexcept override
  {
    tick_boundary += cycles_per_tick;
    SysTick_Handler();
    arm_at(tick_boundary + cycles_per_tick);
  }
};
}  // namespace

void initialize_tickless_platform()
{
  hal::cortex_m::initialize_interrupts<hal::stm32f1::irq::max>();
  static hal::stm32f1::chained_32bit_timer_clock counter(
    hal::stm32f1::timer_pair::timer2_timer3);
  static hal::stm32f1::timer timer(hal::stm32f1::peripheral::timer4);
  elapsed_clock = &counter;
  scheduler_timer = &timer;
  using tick_period =
    std::chrono::duration<hal::u64, std::ratio<1, configTICK_RATE_HZ>>;
  cycles_per_tick =
    hal::cycles_per(counter.frequency(),
                    std::chrono::ceil<hal::time_duration>(tick_period{ 1 }));
  static tick_callback callback;
  static auto subscription = timer.on_expire(callback);
  hal::cortex_m::interrupt_priority(
    hal::stm32f1::irq::tim4, { .priority = configLOWEST_INTERRUPT_PRIORITY });
  hal::cortex_m::enable_interrupt(hal::cortex_m::irq::software_call,
                                  SVC_Handler);
  hal::cortex_m::enable_interrupt(hal::cortex_m::irq::pend_sv, PendSV_Handler);
}

extern "C" void vPortSetupTimerInterrupt()
{
  tick_boundary = elapsed_clock->uptime();
  arm_at(tick_boundary + cycles_per_tick);
}

extern "C" void vPortSuppressTicksAndSleep(TickType_t expected_idle_time)
{
  if (expected_idle_time < 2) {
    return;
  }

  // 1. PRIMASK closes the sleep-entry race. The guard restores it on every
  // exit.
  hal::cortex_m::interrupt_mask_guard mask;
  // TIM4 cancel() clears its peripheral flag. The steady-clock boundary retains
  // the phase and lets us account for a tick whose ISR has not run yet.
  scheduler_timer->cancel();
  if (eTaskConfirmSleepModeStatus() == eAbortSleep) {
    arm_at(tick_boundary + cycles_per_tick);
    return;
  }

  // 2. Cap each sleep at 20 ticks, including eNoTasksWaitingTimeout. On this
  // STM32F103 this stays within TIM4's range and one TIM2/TIM3 counter wrap.
  auto const sleep_ticks = std::min<TickType_t>(expected_idle_time, 20);
  arm_at(tick_boundary + (sleep_ticks * cycles_per_tick));

  // 3. Ordinary Sleep keeps the APB timers running. An enabled pending IRQ
  // wakes WFI while PRIMASK defers its handler until timekeeping is restored.
  asm volatile("dsb" ::: "memory");
  hal::cortex_m::wait_for_interrupt();
  asm volatile("isb" ::: "memory");
  scheduler_timer->cancel();

  // 4. Account for actual elapsed time, including an early wake by another IRQ.
  auto const whole_ticks =
    (elapsed_clock->uptime() - tick_boundary) / cycles_per_tick;
  if (whole_ticks > expected_idle_time) {
    std::terminate();  // This example requires wake latency below one tick.
  }
  auto const stepped = std::min<hal::u64>(whole_ticks, expected_idle_time - 1);
  vTaskStepTick(static_cast<TickType_t>(stepped));
  tick_boundary += stepped * cycles_per_tick;

  // 5. Preserve the fractional phase. If the deadline tick is already due,
  // arm_at() requests the shortest delay so the normal ISR delivers it once.
  // TIM4's driver acknowledges its flag before invoking tick_callback.
  arm_at(tick_boundary + cycles_per_tick);
}  // The mask guard releases pending ISRs; FreeRTOS resumes the scheduler.
```

The application chooses timer frequencies at runtime; different CPU clocks
still reuse the same tickless-enabled kernel binary. Consumer configuration
must come from that binary's generated header. Do not enable tickless mode
only in an application's replacement `FreeRTOSConfig.h`.

The [QEMU timer example and checks](tests/README.md) exercise this
contract, including partial ticks, early ISR notifications, aborts, timer
limits and rollover. They do not validate a physical board's low-power mode
or its wake-clock behavior.

## Upstream timer setup patches

Each kernel version has a small source patch:
[10.6.0](patches/0001-application-owned-tick.patch) and
[11.3.3](patches/0002-11.3-application-owned-tick.patch).
They add the same guards around the default setup bodies in the three selected
ports. The package defines the guard privately; the function bodies and
scheduler implementations are otherwise unchanged.

## Picolibc and C++ TLS

`configUSE_PICOLIBC_TLS` defaults to `True`. The LLVM toolchain includes
picolibc, so no separate runtime package is required. Kernel CI and releases
use Clang 23, and CI runs the Cortex-M3 QEMU test. TLS cannot be combined with
`configUSE_NEWLIB_REENTRANT`. The option is part of the package ID, and the
installed configuration keeps the kernel and application task layouts aligned.

The kernel uses upstream `picolibc-freertos.h` unchanged. It initializes a
separate TLS block when each static or dynamic task is created, selects the
first task's block at scheduler startup, and selects the incoming task's block
on every context switch. This supports native C `_Thread_local`, C++
`thread_local`, and picolibc's task-local state such as `errno`, without using
`configNUM_THREAD_LOCAL_STORAGE_POINTERS` slots. No application TLS hook or
emutls shim is needed. A generated version-macro alias accommodates the
picolibc major-version spelling expected by the upstream TLS helper in both
supported kernel versions.

TLS is carved out of **each task's supplied stack**, including the idle and
timer tasks. Stack depths must cover the executable's entire `_tls_size()`
plus alignment padding and normal stack use. Growing the application's TLS
image can therefore require larger stacks, without rebuilding the kernel.
The default `configMINIMAL_STACK_SIZE` is not a TLS sizing guarantee; an
application supplying idle-task memory must size that buffer accordingly.

Deleting a task reclaims its stack and TLS storage through the normal task
cleanup path. Upstream's TLS deinitialization hook does not run C++
`thread_local` destructors. Use TLS objects that need no destruction, or perform
explicit application cleanup before deleting a task. Task/ISR-safe library
locking is a separate concern: TLS does not make arbitrary libc/C++ calls safe
from ISRs, and an ISR must not use a task's waiter as its own.

The scheduler tests cover initialized/zero-initialized C/C++ TLS,
64-byte alignment, lazy task-handle capture, `errno`, blocking/preemptive context
switches, and task deletion. Run it on the emulated Cortex-M3:

```sh
conan create . --version=11.3.3 --build=missing --build='freertos/*' \
  -pr:h hal/tc/llvm-23 -pr:h hal/bare/cortex-m3 \
  -s:h build_type=MinSizeRel -c user.freertos:run_qemu=True
```

This requires `qemu-system-arm`; CI runs the same test. Physical hardware
verification remains necessary before treating the integration as validated
on a particular board.

The shipped Clang 23 libc++abi is built without threading and stores exception
state globally ([tracking issue](https://github.com/libhal/llvm-toolchain/issues/63)).
Enabling picolibc TLS does **not** make that exception state
task-local. Concurrent exceptions, including yielding while unwinding or
inside a catch handler, require a separate C++ runtime fix. To reproduce the
remaining failure, add `-c user.freertos:test_exception_tls=True` to the QEMU
command; that optional test checks caught and propagating exceptions across
task switches. It currently fails with the shipped runtime.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for details.

## License

Apache 2.0; see [`LICENSE`](LICENSE) for details.
