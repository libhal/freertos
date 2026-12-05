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

The kernel stays at FreeRTOS 10.6.0 and builds as a C static library. It has no
libhal or bootstrap dependency. Install the current profiles once:

```sh
conan config install https://github.com/libhal/conan-config2.git
conan hal setup
conan create . --version=10.6.0 --build=missing \
  -pr:h hal/tc/gcc-15 -pr:h hal/mcu/stm32f103c8
```

Apply the compiler profile before the target profile: the target must override
the compiler profile's native OS and architecture. Generic kernel packages can
use `hal/bare/cortex-m3` instead of an MCU profile. Supported architectures are
`cortex-m0`, `cortex-m0plus`, `cortex-m3`, `cortex-m4`, and `cortex-m4f`.
The non-FPU Cortex-M4 uses the Cortex-M3 port.

Conan supplies CMake and Ninja as build tools; the compiler comes from the
profile. The package test compiles and links both C and C++ consumers, including
task creation and scheduler startup. These executables are not run on the host.
It also verifies that linking fails when the application tick setup is missing.

## Releasing the package

Run the **Deploy 10.6.0** workflow. Leave `upload` disabled to build and link-test
all 30 GCC/Clang, architecture, and build-type combinations without publishing.

With `upload` enabled, each matrix job uploads its package after its build and
link tests pass. If another job fails, successful jobs may already have uploaded;
rerun the failed jobs to complete publication. Uploading requires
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
conan create . --version=10.6.0 --build=missing \
  -pr:h hal/tc/gcc-15 -pr:h hal/mcu/stm32f103c8 \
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

Tickless idle is unsupported and is rejected by the recipe.

The sole upstream source patch is
[`patches/0001-application-owned-tick.patch`](patches/0001-application-owned-tick.patch).
It adds guards around the default setup bodies in the three selected ports.
The package defines the guard privately; the function bodies and scheduler
implementations are otherwise unchanged.

## Picolibc and C++ TLS

`configUSE_PICOLIBC_TLS` defaults to `True` for both GCC and Clang. GCC builds
use the existing `prebuilt-picolibc` package matched to the compiler version;
Clang's toolchain includes picolibc. The dependency propagates the GCC picolibc
compile/link settings to applications. Kernel CI and releases use GCC 15 and
Clang 23. CI runs the Cortex-M3 QEMU test with both compilers.

The distributed `prebuilt-picolibc/15` enables native TLS. The older `/14`
runtime was built with TLS disabled and cannot supply these hooks. Use
`hal/tc/gcc-15` for the supported GCC TLS configuration. GCC/newlib builds
remain available with `configUSE_PICOLIBC_TLS=False`; they do not gain native
C++ TLS. TLS cannot be combined with `configUSE_NEWLIB_REENTRANT`. The option
is part of the package ID, and the installed configuration keeps the kernel
and application task layouts aligned.

The kernel uses upstream `picolibc-freertos.h` unchanged. It initializes a
separate TLS block when each static or dynamic task is created, selects the
first task's block at scheduler startup, and selects the incoming task's block
on every context switch. This supports native C `_Thread_local`, C++
`thread_local`, and picolibc's task-local state such as `errno`, without using
`configNUM_THREAD_LOCAL_STORAGE_POINTERS` slots. No application TLS hook or
emutls shim is needed. A generated version-macro alias accommodates the
picolibc major-version spelling expected by FreeRTOS 10.6.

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

The package links a scheduler test with initialized/zero-initialized C/C++ TLS,
64-byte alignment, lazy task-handle capture, `errno`, blocking/preemptive context
switches, and task deletion. Run it on the emulated Cortex-M3:

```sh
conan create . --version=10.6.0 --build=missing \
  -pr:h hal/tc/llvm-23 -pr:h hal/bare/cortex-m3 \
  -s:h build_type=MinSizeRel -c user.freertos:run_qemu=True
```

This requires `qemu-system-arm`; CI runs the same test. Physical hardware
verification remains necessary before treating the integration as validated
on a particular board. Replace `hal/tc/llvm-23` with `hal/tc/gcc-15` to run the
same test with GCC; test executables select picolibc's semihosting startup.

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
