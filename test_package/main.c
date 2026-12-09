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

#ifdef configCPU_CLOCK_HZ
#error "The binary package must not bake in a CPU clock frequency"
#endif

#if configUSE_TICKLESS_IDLE != 0
_Static_assert(configUSE_TICKLESS_IDLE == 2,
               "Tickless builds must use application-owned sleep");
#endif

_Static_assert((configMAX_SYSCALL_INTERRUPT_PRIORITY &
                ((1U << (8U - configPRIO_BITS)) - 1U)) == 0,
               "The syscall priority must be encoded in the implemented bits");
_Static_assert(configKERNEL_INTERRUPT_PRIORITY ==
                 (((1U << configPRIO_BITS) - 1U) << (8U - configPRIO_BITS)),
               "The kernel must use the lowest interrupt priority");

#ifndef FREERTOS_TEST_CUSTOM_MAIN
static StackType_t stack[128];
static StaticTask_t task_storage;

static void task(void* parameter)
{
  (void)parameter;
  for (;;) {
    vTaskDelay(1);
  }
}

int main(void)
{
  xTaskCreateStatic(task, "c", 128, NULL, 1, stack, &task_storage);
  vTaskStartScheduler();
  return 0;
}
#endif

#if !defined(FREERTOS_TEST_OMIT_TICK_SETUP) &&                                 \
  !defined(FREERTOS_TEST_CUSTOM_MAIN)
/* Link-test stub only. Real applications must configure their timer here. */
void vPortSetupTimerInterrupt(void)
{
}
#endif

#if (configUSE_TICKLESS_IDLE != 0) && !defined(FREERTOS_TEST_OMIT_SLEEP)
/* Link stub: the TLS test retains its ordinary periodic tick. */
void vPortSuppressTicksAndSleep(TickType_t expected_idle_time)
{
  (void)expected_idle_time;
}
#endif

void vApplicationGetIdleTaskMemory(StaticTask_t** task,
                                   StackType_t** stack,
                                   uint32_t* size)
{
  static StaticTask_t storage;
#ifdef FREERTOS_TEST_CUSTOM_MAIN
  /* Scheduler tests need room for TLS, test logic and stdio stack use. */
  static StackType_t buffer[configMINIMAL_STACK_SIZE + 512];
#else
  static StackType_t buffer[configMINIMAL_STACK_SIZE];
#endif
  *task = &storage;
  *stack = buffer;
  *size = sizeof(buffer) / sizeof(buffer[0]);
}

#if configUSE_TIMERS
void vApplicationGetTimerTaskMemory(StaticTask_t** task,
                                    StackType_t** stack,
                                    uint32_t* size)
{
  static StaticTask_t storage;
  static StackType_t buffer[configTIMER_TASK_STACK_DEPTH];
  *task = &storage;
  *stack = buffer;
  *size = configTIMER_TASK_STACK_DEPTH;
}
#endif

unsigned int _freertos_get_high_resolution_timer_count(void)
{
  return 0;
}

void _freertos_configure_high_resolution_timer(void)
{
}

#if configUSE_IDLE_HOOK
void vApplicationIdleHook(void)
{
}
#endif
