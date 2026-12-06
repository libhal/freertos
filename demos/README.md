# FreeRTOS with libhal v5

This standalone application demonstrates the packaged kernel with the libhal v5
module APIs and `hal.freertos` waiter provider on an **STM32F103C8**. It uses the
board's current CPU clock (8 MHz HSI after reset); the kernel contains no CPU
frequency setting.

## Build

Install the current Conan profiles, then build the kernel from this checkout
before building its consumer. The v2 waiter provider is merged but not yet
published to Conan, so also build `libhal-freertos/latest` from a sibling
[`libhal-freertos`](https://github.com/libhal/libhal-freertos) checkout.
CI uses commit `ee639564a7600ddc223b53e87e0cd12afb9a86df` for that dependency:

```sh
conan config install https://github.com/libhal/conan-config2.git
conan hal setup
conan create . --version=11.3.3 --build=missing \
  -pr:h hal/tc/llvm-23 -pr:h hal/bare/cortex-m3
conan create ../libhal-freertos/v2 --version=latest --build=missing \
  -pr:h hal/tc/llvm-23 -pr:h hal/mcu/stm32f103c8 \
  -o freertos_version=11.3.3
conan build demos --build=missing \
  -pr:h hal/tc/llvm-23 -pr:h hal/mcu/stm32f103c8
```

The core, utilities, and v2 ARM MCU packages use published v5 ecosystem releases.
LLVM/Clang is the supported compiler. To test the retained kernel, create
`freertos/10.6.0` with the same profiles and use
`-o freertos_version=10.6.0` when creating the waiter provider and building the
demo.

The `freertos_demo` ELF, `.hex`, and `.bin` are written under
`demos/build/stm32f103c8-clang-23-11.3.3/MinSizeRel/`.
Use the MCU profile's flash layout when programming the board. Compilation and
linking do not verify peripheral timing or scheduler behavior on hardware.

## Runtime behavior

- One static task toggles PC13 every 500 ms using `hal::sleep_for()`. Its waiter
  blocks that task through a FreeRTOS task notification.
- A second static task schedules TIM2 for 100 ms and blocks with a
  `hal::notifier::scope`. The timer callback notifies it from the ISR; the
  FreeRTOS backend requests PendSV when a task switch is needed.
- USART1 (PA9 TX / PA10 RX, 115200 baud) prints a startup banner and a `PASS`
  progress line every ten timer completions. The `blinks` counter should also
  advance, demonstrating that both tasks continue to run. The demo stops with
  a `FAIL` message if a notification times out, a timer interval falls outside
  95–500 ms, or the blinker stops advancing.
- The platform installs the SVC and PendSV vectors and supplies
  `vPortSetupTimerInterrupt()`. That hook configures the libhal SysTick driver
  at `configTICK_RATE_HZ`, then routes SysTick directly to the FreeRTOS handler.
  SysTick is reserved for the scheduler; TIM2 handles the demo's waits.
- Interrupts used by the timer and serial drivers receive a priority that
  permits FreeRTOS `FromISR` calls. The DWT counter supplies runtime statistics.

All application task control blocks and stacks, plus the idle task's storage,
are static. Stack sizes include room for picolibc TLS; increase them if the
application's TLS image or stack use grows. There are no dynamically created
tasks. The demo uses the default kernel configuration, including its normal
non-tickless idle behavior.

The old LPC4078 demo is not part of this v5 application: LPC40 drivers have not
yet been ported to `libhal-arm-mcu` v2. The STM32 platform is the currently
supported example.
