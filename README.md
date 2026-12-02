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
  -pr:h hal/tc/gcc -pr:h hal/mcu/stm32f103c8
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

Run the **Release** workflow with a version listed in both `conandata.yml` and
`config.yml` (currently `10.6.0`). Leave `upload` disabled to build and link-test
all 30 GCC/Clang, architecture, and build-type combinations and collect their
package artifacts without publishing.

With `upload` enabled, the workflow publishes only after the entire matrix and
artifact checks pass, then creates the matching GitHub release. It requires
`JFROG_LIBHAL_TRUNK_ID_TOKEN_USER` and `JFROG_LIBHAL_TRUNK_ID_TOKEN` as repository
or organization secrets. Publishing a GitHub release manually also triggers
package verification and upload. The existing **Deploy 10.6.0** entry point uses
the same pipeline. Package versions follow upstream kernel versions rather
than automatic semantic-version bumps of the recipe.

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
  -pr:h hal/tc/gcc -pr:h hal/mcu/stm32f103c8 \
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

## Using it with C++

FreeRTOS 10.6.0 includes `picolibc-freertos.h` for picolibc's task-local C
runtime state. It is installed with this package, but this recipe does not
enable C-runtime TLS integration.

Be warned that if you use `thread_local`, C++ exceptions, or are using a
library that uses thread local storage or exceptions, it is up to you to ensure
that thread local storage (TLS) is configured properly. If TLS is not
configured correctly, any access of the thread local variable or
`std::current_exception` will be undefined behavior.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for details.

## License

Apache 2.0; see [`LICENSE`](LICENSE) for details.
