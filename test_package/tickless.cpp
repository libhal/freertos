// Copyright 2026 Khalil Estell and the libhal contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//      http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// Generated and written by GPT Sol (OpenAI), 2026-12-09.
// Maintainer authorship or thorough review of this test is not implied.
// QEMU MPS2 AN385 example only; this is not a portable low-power driver.

#include <FreeRTOS.h>
#include <task.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <source_location>

static_assert(configUSE_TICKLESS_IDLE == 2);

namespace {
// CMSDK APB timers: ARM DDI0479C, timer register map. QEMU maps timer 0
// at 0x40000000 and timer 1 at 0x40001000 (IRQ 9), both clocked at 25 MHz:
// https://github.com/qemu/qemu/blob/master/hw/arm/mps2.c
struct timer_registers
{
  std::uint32_t volatile control;
  std::uint32_t volatile value;
  std::uint32_t volatile reload;
  std::uint32_t volatile interrupt;
};

auto* const counter = reinterpret_cast<timer_registers*>(0x4000'0000);
auto* const timer = reinterpret_cast<timer_registers*>(0x4000'1000);
auto* const systick = reinterpret_cast<std::uint32_t volatile*>(0xE000'E010);
auto* const pending_clear =
  reinterpret_cast<std::uint32_t volatile*>(0xE000'E280);
auto* const pending_set =
  reinterpret_cast<std::uint32_t volatile*>(0xE000'E200);
constexpr std::uint32_t timer_irq = 1U << 9;
std::uint32_t counts_per_tick;
std::uint32_t volatile tick_boundary;
std::uint32_t volatile tick_interrupts;
TaskHandle_t worker;
TickType_t sleep_limit = 16;
unsigned sleeps;
unsigned aborted;
unsigned capped;
unsigned zero_tick_wakes;
unsigned indefinite;
std::uint32_t early_wake_counts;
bool inject_abort;
char const* scenario = "setup";

void check(bool p_condition,
           std::source_location p_location = std::source_location::current())
{
  if (not p_condition) {
    std::printf(
      "tickless idle: FAIL (%s) at line %u\n", scenario, p_location.line());
    std::_Exit(1);
  }
}

std::uint32_t clock_count()
{
  return 0U - counter->value;
}

void arm_tick()
{
  auto const remaining = static_cast<std::int32_t>(
    (tick_boundary + counts_per_tick) - clock_count());
  timer->reload = remaining > 0 ? static_cast<std::uint32_t>(remaining) : 1U;
  timer->control = 0b1001;
}

void check_delay(TickType_t p_delay)
{
  auto const start = xTaskGetTickCount();
  auto const counts = clock_count();
  auto const interrupts = tick_interrupts;
  vTaskDelay(p_delay);
  check(static_cast<TickType_t>(xTaskGetTickCount() - start) == p_delay);
  auto const elapsed = clock_count() - counts;
  check(elapsed >= ((p_delay - 1U) * counts_per_tick));
  check(elapsed < ((p_delay + 1U) * counts_per_tick));
  check((tick_interrupts - interrupts) < p_delay);
}

void run(void*)
{
  // Setup / Exercise / Verify: finite deadlines and timer-limited sleeps.
  scenario = "finite deadline";
  check_delay(20);
  scenario = "timer limit";
  sleep_limit = 3;
  check_delay(20);
  check(capped != 0);
  sleep_limit = 16;

  // An ISR wakes the notification wait before its timeout, including a wake
  // before a whole tick elapses. Tick phase must survive the partial sleep.
  scenario = "early ISR wake and tick phase";
  auto const phase_start = clock_count();
  auto const phase_tick = xTaskGetTickCount();
  for (unsigned iteration = 0; iteration < 8; ++iteration) {
    vTaskDelay(1);
    early_wake_counts = counts_per_tick / 4;
    auto const counts = clock_count();
    check(ulTaskNotifyTake(pdTRUE, 100) == 1);
    check((clock_count() - counts) < (2U * counts_per_tick));
  }
  auto const phase_elapsed = clock_count() - phase_start;
  auto const phase_ticks =
    static_cast<TickType_t>(xTaskGetTickCount() - phase_tick);
  check(phase_elapsed < ((phase_ticks + 1U) * counts_per_tick));
  check((phase_elapsed + counts_per_tick) > (phase_ticks * counts_per_tick));
  check(zero_tick_wakes != 0);
  check_delay(20);

  // A task becomes ready after the scheduler has suspended: abort sleep.
  scenario = "abort sleep";
  auto const previous_aborts = aborted;
  inject_abort = true;
  check(ulTaskNotifyTake(pdTRUE, 100) == 1);
  check(aborted > previous_aborts);

  // No task has a deadline; the hardware counter still limits each sleep.
  scenario = "no timed deadline";
  early_wake_counts = 2U * counts_per_tick;
  check(ulTaskNotifyTake(pdTRUE, portMAX_DELAY) == 1);
  check(indefinite != 0);

  // Move the independent counter near rollover without changing kernel time.
  scenario = "counter rollover";
  vTaskSuspendAll();
  __asm volatile("cpsid i" ::: "memory");
  timer->control = 0;
  timer->interrupt = 1;
  *pending_clear = timer_irq;
  counter->value = 5U * counts_per_tick;
  tick_boundary = clock_count();
  arm_tick();
  auto const before_rollover = clock_count();
  __asm volatile("cpsie i" ::: "memory");
  xTaskResumeAll();
  check_delay(12);
  check(clock_count() < before_rollover);

  // Reach TickType_t rollover quickly; no other application task is blocked.
  scenario = "kernel tick rollover";
  vTaskSuspendAll();
  __asm volatile("cpsid i" ::: "memory");
  vTaskStepTick(
    static_cast<TickType_t>((portMAX_DELAY - 4U) - xTaskGetTickCount()));
  __asm volatile("cpsie i" ::: "memory");
  xTaskResumeAll();
  check_delay(12);
  check(xTaskGetTickCount() < 12);
  check(sleeps != 0);
  std::puts("tickless idle: PASS (deadlines, ISR wake, abort, limits, phase, "
            "counter/tick rollover)");
  std::_Exit(0);
}
}  // namespace

extern "C"
{
  void SysTick_Handler();

  void tick_interrupt()
  {
    timer->control = 0;
    timer->interrupt = 1;
    tick_boundary = tick_boundary + counts_per_tick;
    tick_interrupts = tick_interrupts + 1;
    SysTick_Handler();
    arm_tick();
  }

  void wake_interrupt()
  {
    systick[0] = 0;
    BaseType_t woken = pdFALSE;
    vTaskNotifyGiveFromISR(worker, &woken);
    portYIELD_FROM_ISR(woken);
  }

  void vPortSetupTimerInterrupt()
  {
    // The application's board clock determines this value, never the kernel.
    std::uint32_t const timer_frequency = 25'000'000;
    counts_per_tick = timer_frequency / configTICK_RATE_HZ;
    counter->reload = UINT32_MAX;
    counter->control = 1;
    tick_boundary = clock_count();
    auto* const priority =
      reinterpret_cast<std::uint8_t volatile*>(0xE000'E400);
    priority[9] = configKERNEL_INTERRUPT_PRIORITY;
    *reinterpret_cast<std::uint32_t volatile*>(0xE000'E100) = timer_irq;
    arm_tick();
  }

  void vPortSuppressTicksAndSleep(TickType_t p_expected_idle_time)
  {
    check(xTaskGetSchedulerState() == taskSCHEDULER_SUSPENDED);
    if (inject_abort) {
      inject_abort = false;
      xTaskNotifyGive(worker);
    }

    // PRIMASK lets a pending enabled IRQ wake WFI without its ISR running
    // until the timer and kernel time have been reconciled. BASEPRI is not
    // a substitute here. The scheduler already owns its suspend/resume pair.
    __asm volatile("cpsid i\n dsb\n isb" ::: "memory");
    timer->control = 0;
    auto const status = eTaskConfirmSleepModeStatus();
    if ((status == eAbortSleep) or (timer->interrupt != 0)) {
      ++aborted;
      if (timer->interrupt == 0) {
        arm_tick();
      }
      __asm volatile("cpsie i" ::: "memory");
      return;
    }
    if (status == eNoTasksWaitingTimeout) {
      ++indefinite;
    }
    auto const ticks = std::min(p_expected_idle_time, sleep_limit);
    if (ticks < p_expected_idle_time) {
      ++capped;
    }
    auto const deadline = tick_boundary + (ticks * counts_per_tick);
    timer->reload = deadline - clock_count();
    timer->control = 0b1001;
    if (early_wake_counts != 0) {
      systick[1] = early_wake_counts - 1U;
      systick[2] = 0;
      systick[0] = 0b111;
      early_wake_counts = 0;
    }
    __asm volatile("dsb\n wfi\n isb" ::: "memory");
    timer->control = 0;
    timer->interrupt = 1;
    *pending_clear = timer_irq;
    ++sleeps;

    auto const whole_ticks = (clock_count() - tick_boundary) / counts_per_tick;
    if (whole_ticks > p_expected_idle_time) {
      std::printf("elapsed=%lu ticks, expected=%lu, sleeps=%u\n",
                  static_cast<unsigned long>(whole_ticks),
                  static_cast<unsigned long>(p_expected_idle_time),
                  sleeps);
    }
    check(whole_ticks <= p_expected_idle_time);
    // Leave the deadline tick to the normal ISR, including on FreeRTOS 10.
    // vTaskStepTick must not skip past a blocked task's timeout or rollover.
    auto const stepped = std::min(
      whole_ticks, static_cast<std::uint32_t>(p_expected_idle_time - 1U));
    if (stepped == 0) {
      ++zero_tick_wakes;
    }
    vTaskStepTick(static_cast<TickType_t>(stepped));
    tick_boundary = tick_boundary + (stepped * counts_per_tick);
    if (whole_ticks > stepped) {
      *pending_set = timer_irq;
    } else {
      arm_tick();
    }
    __asm volatile("cpsie i" ::: "memory");
  }

  extern char __stack[];
  void _start();
  void SVC_Handler();
  void PendSV_Handler();
  void arm_hardfault_isr();
  using vector = void (*)();
  [[gnu::used, gnu::section(".data.init.enter")]]
  extern vector const __interrupt_vector[] = {
    reinterpret_cast<vector>(__stack),
    _start,
    arm_hardfault_isr,
    arm_hardfault_isr,
    arm_hardfault_isr,
    arm_hardfault_isr,
    arm_hardfault_isr,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    SVC_Handler,
    nullptr,
    nullptr,
    PendSV_Handler,
    wake_interrupt,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    tick_interrupt,
  };
}

int main()
{
  static StackType_t stack[1024];
  static StaticTask_t storage;
  worker =
    xTaskCreateStatic(run, "tickless", 1024, nullptr, 1, stack, &storage);
  check(worker != nullptr);
  vTaskStartScheduler();
  check(false);
}
