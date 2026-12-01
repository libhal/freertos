# `libhal/freertos`

[![✅ CI](https://github.com/libhal/freertos/actions/workflows/ci.yml/badge.svg)](https://github.com/libhal/freertos/actions/workflows/ci.yml)

FreeRTOS conan package compatible with the libhal ecosystem.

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
The legacy `demos/` still targets libhal v4 and is outside this kernel-only
modernization.

## Kernel configuration

Consume the package using `find_package(freertos CONFIG REQUIRED)` and link the
`freertos` target. The installed `FreeRTOSConfig.h` is generated from Conan
options and is the same configuration used to compile the kernel. Configure
options through Conan rather than substituting a different header downstream.

Clock and interrupt settings are application-specific. Defaults are 12 MHz,
1 kHz ticks, four implemented priority bits, and an unshifted maximum syscall
priority of 5. Override these for the actual hardware, for example:

```sh
conan create . --version=10.6.0 --build=missing \
  -pr:h hal/tc/gcc -pr:h hal/mcu/stm32f103c8 \
  -o "freertos/*:configCPU_CLOCK_HZ=72000000" \
  -o "freertos/*:configPRIO_BITS=4"
```

`configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY` is an unshifted priority;
the generated header encodes it in the implemented NVIC priority bits.
Applications must set priorities of ISRs that call FreeRTOS accordingly.
An application overriding `vPortSetupTimerInterrupt()` must use the same tick
rate as the kernel and install the FreeRTOS SVC, PendSV, and SysTick handlers.
FreeRTOS must own the timer used for its tick.

Heaps 3, 4, and 5 remain selectable through `FREERTOS_HEAP`. Heap 4 uses
`configTOTAL_HEAP_SIZE` (8192 bytes by default); heap 5 requires the application
to call `vPortDefineHeapRegions()` before allocation. Runtime statistics remain
enabled by default and require the two `_freertos_*` timer hooks, or can be
disabled with `configGENERATE_RUN_TIME_STATS=False`.

## Using it with C++

FreeRTOS 10.6.0 includes `picolibc-freertos.h` for picolibc's task-local C
runtime state. It is installed with this package. Selecting and validating that
runtime integration is a follow-up step; this recipe does not enable it.

Be warned that if you use `thread_local`, C++ exceptions, or are using a
library that uses thread local storage or exceptions, it is up to you to ensure
that thread local storage (TLS) is configured properly. If TLS is not
configured correctly, any access of the thread local variable or
`std::current_exception` will be undefined behavior.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for details.

## License

Apache 2.0; see [`LICENSE`](LICENSE) for details.
