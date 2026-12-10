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

#include <FreeRTOS.h>
#include <task.h>

#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <source_location>

static_assert(configUSE_C_RUNTIME_TLS_SUPPORT == 1);

extern "C" int* c_tls_initialized();
extern "C" int* c_tls_zero();

namespace {
constexpr auto stack_size = 2048;
StackType_t stacks[2][stack_size];
StaticTask_t task_storage[2];
void* tls_addresses[2]{};
unsigned volatile completed = 0;
bool volatile child_finished = false;
thread_local int initialized_cpp = 23;
alignas(64) thread_local unsigned char zero_cpp[64];

void check(bool condition,
           std::source_location location = std::source_location::current())
{
  if (!condition) {
    std::printf("picolibc TLS: FAIL at line %u\n", location.line());
    std::_Exit(1);
  }
}

struct task_state
{
  TaskHandle_t owner = xTaskGetCurrentTaskHandle();
};

task_state& current_state()
{
  thread_local task_state state;
  return state;
}

void check_initial_state()
{
  check(*c_tls_initialized() == 17 && *c_tls_zero() == 0);
  check(initialized_cpp == 23 && errno == 0);
  check(reinterpret_cast<std::uintptr_t>(zero_cpp) % 64 == 0);
  for (auto value : zero_cpp) {
    check(value == 0);
  }
  check(current_state().owner == xTaskGetCurrentTaskHandle());
}

void child(void*)
{
  check_initial_state();
  initialized_cpp = 99;
  errno = 99;
  child_finished = true;
  vTaskDelete(nullptr);
}

#ifdef FREERTOS_TEST_EXCEPTION_TLS
struct yield_during_unwind
{
  ~yield_during_unwind()
  {
    check(std::uncaught_exceptions() == 1);
    vTaskDelay(1);
    check(std::uncaught_exceptions() == 1);
  }
};
#endif

void task(void* parameter)
{
  auto const id = reinterpret_cast<std::uintptr_t>(parameter);
  check_initial_state();
  tls_addresses[id - 1] = &current_state();
  initialized_cpp = static_cast<int>(id);
  *c_tls_initialized() = static_cast<int>(id + 10);
  *c_tls_zero() = static_cast<int>(id + 20);
  zero_cpp[0] = static_cast<unsigned char>(id);
  errno = static_cast<int>(id + 30);

  if (id == 1) {
    check(xTaskCreate(child, "child", stack_size, nullptr, 2, nullptr) ==
          pdPASS);
    // Let the idle task reclaim the dynamically allocated child.
    vTaskDelay(2);
    check(child_finished);
  }

  for (unsigned iteration = 0; iteration < 32; ++iteration) {
#ifdef FREERTOS_TEST_EXCEPTION_TLS
    check(std::uncaught_exceptions() == 0);
    check(!std::current_exception());
    try {
      yield_during_unwind scope;
      throw id;
    } catch (std::uintptr_t caught) {
      check(caught == id);
      auto exception = std::current_exception();
      check(static_cast<bool>(exception));
      vTaskDelay(1);  // Keep a live caught exception across a context switch.
      try {
        std::rethrow_exception(std::current_exception());
      } catch (std::uintptr_t saved) {
        check(saved == id);
      }
    }
#endif
    // Exercise both blocking switches and tick-driven preemption.
    vTaskDelay(1);
    auto const start = xTaskGetTickCount();
    while (static_cast<TickType_t>(xTaskGetTickCount() - start) < 2) {
    }
    check(current_state().owner == xTaskGetCurrentTaskHandle());
    check(initialized_cpp == static_cast<int>(id));
    check(*c_tls_initialized() == static_cast<int>(id + 10));
    check(*c_tls_zero() == static_cast<int>(id + 20));
    check(zero_cpp[0] == id && errno == static_cast<int>(id + 30));
  }
  taskENTER_CRITICAL();
  completed = completed + 1;
  if (completed == 2) {
    check(tls_addresses[0] != tls_addresses[1]);
    std::puts("picolibc TLS: PASS (C/C++, alignment, task switches, deletion)");
#ifdef FREERTOS_TEST_EXCEPTION_TLS
    std::puts("C++ exception TLS: PASS");
#endif
    std::_Exit(0);
  }
  taskEXIT_CRITICAL();
  vTaskDelete(nullptr);
}
}  // namespace

extern "C"
{
  extern char __stack[];
  void _start();
  void SVC_Handler();
  void PendSV_Handler();
  void SysTick_Handler();
  void arm_hardfault_isr();
  using vector = void (*)();
  // Override the CRT's weak vector table, retaining its reset/fault handlers.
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
    SysTick_Handler,
  };

#if configUSE_TICKLESS_IDLE != 0
  void vPortSuppressTicksAndSleep(TickType_t p_expected_idle_time)
  {
    (void)p_expected_idle_time;
  }
#endif

  void vPortSetupTimerInterrupt()
  {
    auto* const systick = reinterpret_cast<std::uint32_t volatile*>(0xE000E010);
    systick[1] = 25000 - 1;
    systick[2] = 0;
    systick[0] = 7;
  }
}

int main()
{
  for (std::uintptr_t id = 1; id <= 2; ++id) {
    check(xTaskCreateStatic(task,
                            "tls",
                            stack_size,
                            reinterpret_cast<void*>(id),
                            1,
                            stacks[id - 1],
                            &task_storage[id - 1]) != nullptr);
  }
  vTaskStartScheduler();
  check(false);
}
