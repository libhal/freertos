# Copyright 2024 - 2026 Khalil Estell and the libhal contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from conan import ConanFile
from conan.tools.cmake import CMake, CMakeDeps, CMakeToolchain, cmake_layout
from conan.tools.files import apply_conandata_patches, get, copy, save
from conan.tools.scm import Version
from conan.errors import ConanInvalidConfiguration
from pathlib import Path


required_conan_version = ">=2.18.0"
hard_coded_freertos_config = """
#define configUSE_ALTERNATIVE_API               0
#define configENABLE_BACKWARD_COMPATIBILITY     0
#define configAPPLICATION_ALLOCATED_HEAP        0
#define configENABLE_MPU                        0
#define configNUMBER_OF_CORES                   1

#define configSUPPORT_STATIC_ALLOCATION         1
#define configSUPPORT_DYNAMIC_ALLOCATION        1

#define configUSE_MINI_LIST_ITEM                1
#define configIDLE_SHOULD_YIELD                 1
#define configUSE_TIME_SLICING                  1

#define configUSE_QUEUE_SETS                    1
#define configUSE_MUTEXES                       1
#define configUSE_RECURSIVE_MUTEXES             1
#define configUSE_COUNTING_SEMAPHORES           1

#define INCLUDE_vTaskPrioritySet                1
#define INCLUDE_uxTaskPriorityGet               1
#define INCLUDE_vTaskDelete                     1
#define INCLUDE_vTaskSuspend                    1
#define INCLUDE_xResumeFromISR                  1
#define INCLUDE_vTaskDelayUntil                 1
#define INCLUDE_vTaskDelay                      1
#define INCLUDE_xTaskGetSchedulerState          1
#define INCLUDE_xTaskGetCurrentTaskHandle       1
#define INCLUDE_uxTaskGetStackHighWaterMark     1
#define INCLUDE_uxTaskGetStackHighWaterMark2    1
#define INCLUDE_xTaskGetIdleTaskHandle          1
#define INCLUDE_eTaskGetState                   1
#define INCLUDE_xEventGroupSetBitFromISR        1
#define INCLUDE_xTaskAbortDelay                 1
#define INCLUDE_xTaskGetHandle                  1
#define INCLUDE_xTaskResumeFromISR              1

#ifdef __cplusplus
extern "C" {
#endif
extern void _freertos_configure_high_resolution_timer(void);
extern unsigned int _freertos_get_high_resolution_timer_count(void);
/* Required application hook: configure the timer at configTICK_RATE_HZ. */
extern void vPortSetupTimerInterrupt(void);
#ifdef __cplusplus
}
#endif

#define portCONFIGURE_TIMER_FOR_RUN_TIME_STATS() _freertos_configure_high_resolution_timer()
#define portGET_RUN_TIME_COUNTER_VALUE() _freertos_get_high_resolution_timer_count()

/* Cortex-M specific definitions. */
#define configLOWEST_INTERRUPT_PRIORITY ((1U << configPRIO_BITS) - 1U)
#define configMAX_SYSCALL_INTERRUPT_PRIORITY (configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY << (8U - configPRIO_BITS))
#define configKERNEL_INTERRUPT_PRIORITY (configLOWEST_INTERRUPT_PRIORITY << (8U - configPRIO_BITS))

#define vPortSVCHandler SVC_Handler
#define xPortPendSVHandler PendSV_Handler
#define xPortSysTickHandler SysTick_Handler
"""


class FreeRTOS(ConanFile):
    name = "freertos"
    package_type = "static-library"
    license = "MIT"
    homepage = "https://www.freertos.org/"
    description = ("Prebuilt FreeRTOS kernel with application-owned tick setup")
    topics = ("freertos", "rtos", "threads", "thread", "multithreading",
              "multi-tasking")
    settings = "os", "arch", 'compiler', 'build_type'
    exports_sources = "CMakeLists.txt", "LICENSE", "patches/*", "tests/*"
    options = {
        "FREERTOS_HEAP": [3, 4, 5],
        "configUSE_PICOLIBC_TLS": [True, False],
        "configTICK_RATE_HZ": ["ANY"],
        "configPRIO_BITS": ["ANY"],
        "configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY": ["ANY"],
        "configTOTAL_HEAP_SIZE": ["ANY"],
        "configUSE_PREEMPTION": [True, False],
        "configUSE_PORT_OPTIMISED_TASK_SELECTION": [True, False],
        "configUSE_TICKLESS_IDLE": [True, False],
        "configMAX_PRIORITIES": ["ANY"],
        "configMINIMAL_STACK_SIZE": ["ANY"],
        "configMAX_TASK_NAME_LEN": ["ANY"],
        "configUSE_16_BIT_TICKS": [True, False],
        "configUSE_TASK_NOTIFICATIONS": [True, False],
        "configTASK_NOTIFICATION_ARRAY_ENTRIES": ["ANY"],
        "configQUEUE_REGISTRY_SIZE": ["ANY"],
        "configUSE_NEWLIB_REENTRANT": [True, False],
        "configNUM_THREAD_LOCAL_STORAGE_POINTERS": ["ANY"],
        "configSTACK_DEPTH_TYPE": [
            "uint8_t", "uint16_t", "uint32_t", "uint64_t", "size_t"],
        "configMESSAGE_BUFFER_LENGTH_TYPE": [
            "uint8_t", "uint16_t", "uint32_t", "uint64_t", "size_t"],
        "configHEAP_CLEAR_MEMORY_ON_FREE": [True, False],
        "configUSE_TIMERS": [True, False],

        # Memory allocation related definitions
        "configSTACK_ALLOCATION_FROM_SEPARATE_HEAP": [True, False],

        # Hook function related definitions.
        "configUSE_IDLE_HOOK": [True, False],
        "configUSE_TICK_HOOK": [True, False],
        "configCHECK_FOR_STACK_OVERFLOW": [True, False],
        "configUSE_MALLOC_FAILED_HOOK": [True, False],
        "configUSE_DAEMON_TASK_STARTUP_HOOK": [True, False],

        # Run time and task stats gathering related definitions.
        "configGENERATE_RUN_TIME_STATS": [True, False],
        "configUSE_TRACE_FACILITY": [True, False],

        # Co-routine related definitions.
        "configMAX_CO_ROUTINE_PRIORITIES": ["ANY"],

        # Software timer related definitions.
        "configTIMER_TASK_PRIORITY": ["ANY"],
        "configTIMER_QUEUE_LENGTH": ["ANY"],
        "configTIMER_TASK_STACK_DEPTH": ["ANY"],

        # FreeRTOS MPU specific definitions.
        "configINCLUDE_APPLICATION_DEFINED_PRIVILEGED_FUNCTIONS": [True, False],
        "configTOTAL_MPU_REGIONS": ["ANY"],
        "configTEX_S_C_B_FLASH": ["ANY"],
        "configTEX_S_C_B_SRAM": ["ANY"],
        "configENFORCE_SYSTEM_CALLS_FROM_KERNEL_ONLY": [True, False],
        "configALLOW_UNPRIVILEGED_CRITICAL_SECTIONS": [True, False],
        "configENABLE_ERRATA_837070_WORKAROUND": [True, False],
        "configPROTECTED_KERNEL_OBJECT_POOL_SIZE": ["ANY"],
        "configSYSTEM_CALL_STACK_SIZE": ["ANY"],

        # ARMv8-M secure side port related definitions.
        "secureconfigMAX_SECURE_CONTEXTS": ["ANY"],
    }

    default_options = {
        "FREERTOS_HEAP": 3,
        "configUSE_PICOLIBC_TLS": True,
        "configTICK_RATE_HZ": 1000,
        "configPRIO_BITS": 4,
        "configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY": 5,
        "configTOTAL_HEAP_SIZE": 8192,
        "configUSE_PREEMPTION": True,
        "configUSE_PORT_OPTIMISED_TASK_SELECTION": False,
        "configUSE_TICKLESS_IDLE": False,
        "configMAX_PRIORITIES": 5,
        "configMINIMAL_STACK_SIZE": 64,
        "configMAX_TASK_NAME_LEN": 16,
        "configUSE_16_BIT_TICKS": False,
        "configUSE_TASK_NOTIFICATIONS": True,
        "configTASK_NOTIFICATION_ARRAY_ENTRIES": 3,
        "configQUEUE_REGISTRY_SIZE": 10,
        "configUSE_NEWLIB_REENTRANT": False,
        "configNUM_THREAD_LOCAL_STORAGE_POINTERS": 1,
        "configSTACK_DEPTH_TYPE": "uint32_t",
        "configMESSAGE_BUFFER_LENGTH_TYPE": "size_t",
        "configHEAP_CLEAR_MEMORY_ON_FREE": True,
        "configUSE_TIMERS": False,

        # Memory allocation related definitions.
        "configSTACK_ALLOCATION_FROM_SEPARATE_HEAP": False,

        # Hook function related definitions.
        "configUSE_IDLE_HOOK": False,
        "configUSE_TICK_HOOK": False,
        "configCHECK_FOR_STACK_OVERFLOW": False,
        "configUSE_MALLOC_FAILED_HOOK": False,
        "configUSE_DAEMON_TASK_STARTUP_HOOK": False,

        # Run time and task stats gathering related definitions.
        "configGENERATE_RUN_TIME_STATS": True,
        "configUSE_TRACE_FACILITY": True,

        # Co-routine related definitions.
        "configMAX_CO_ROUTINE_PRIORITIES": 3,

        # Software timer related definitions.
        "configTIMER_TASK_PRIORITY": 1,
        "configTIMER_QUEUE_LENGTH": 5,
        "configTIMER_TASK_STACK_DEPTH": 256,

        # FreeRTOS MPU specific definitions.
        "configINCLUDE_APPLICATION_DEFINED_PRIVILEGED_FUNCTIONS": False,
        "configTOTAL_MPU_REGIONS": 8,
        "configTEX_S_C_B_FLASH": 0x7,
        "configTEX_S_C_B_SRAM": 0x7,
        "configENFORCE_SYSTEM_CALLS_FROM_KERNEL_ONLY": True,
        "configALLOW_UNPRIVILEGED_CRITICAL_SECTIONS": True,
        "configENABLE_ERRATA_837070_WORKAROUND": False,
        "configPROTECTED_KERNEL_OBJECT_POOL_SIZE": 10,
        "configSYSTEM_CALL_STACK_SIZE": 128,

        # ARMv8-M secure side port related definitions.
        "secureconfigMAX_SECURE_CONTEXTS": 8,
    }

    def arm_cortex_port(self, processor: str):
        # use starts with to include "m0+"
        if processor.startswith("cortex-m0"):
            return "GCC_ARM_CM0"
        elif processor == "cortex-m3":
            return "GCC_ARM_CM3"
        elif processor == "cortex-m4":
            return "GCC_ARM_CM3"  # Use CM3's implementation for CM4 without FPU
        elif processor == "cortex-m4f":
            return "GCC_ARM_CM4F"
        else:  # Add additional ports here!
            raise ConanInvalidConfiguration(
                f"The processor '{processor}' is not supported!")

    @property
    def freertos_port(self):
        architecture = str(self.settings.arch)
        if architecture.startswith("cortex"):
            return self.arm_cortex_port(architecture)
        else:
            raise ConanInvalidConfiguration(
                f"The architecture '{architecture}' is not supported!")

    @property
    def port_directory(self):
        return {
            "GCC_ARM_CM0": "GCC/ARM_CM0",
            "GCC_ARM_CM3": "GCC/ARM_CM3",
            "GCC_ARM_CM4F": "GCC/ARM_CM4F",
        }[self.freertos_port]

    def validate(self):
        if self.settings.os != "baremetal":
            raise ConanInvalidConfiguration(
                "Only baremetal Cortex-M targets are supported")
        if self.settings.compiler != "clang":
            raise ConanInvalidConfiguration(
                "Only LLVM/Clang is supported; GCC support is deferred")
        self.freertos_port
        if (self.options.configUSE_PICOLIBC_TLS and
                self.options.configUSE_NEWLIB_REENTRANT):
            raise ConanInvalidConfiguration(
                "configUSE_PICOLIBC_TLS and configUSE_NEWLIB_REENTRANT select different C runtimes")
        if self.run_qemu:
            if self.settings.arch != "cortex-m3":
                raise ConanInvalidConfiguration(
                    "The scheduler tests use the Cortex-M3 AN385 board")
            if not self.options.configUSE_PICOLIBC_TLS:
                raise ConanInvalidConfiguration(
                    "The scheduler tests require configUSE_PICOLIBC_TLS=True")
        positive_options = (
            "configTICK_RATE_HZ", "configMAX_PRIORITIES",
            "configMINIMAL_STACK_SIZE", "configMAX_TASK_NAME_LEN",
            "configTOTAL_HEAP_SIZE", "configTIMER_QUEUE_LENGTH",
            "configTIMER_TASK_STACK_DEPTH",
        )
        try:
            for key in positive_options:
                if int(str(self.options.get_safe(key))) <= 0:
                    raise ValueError(f"{key} must be positive")
            bits = int(str(self.options.configPRIO_BITS))
            priority = int(
                str(self.options.configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY))
            if not 1 <= bits <= 8:
                raise ValueError("configPRIO_BITS must be between 1 and 8")
            if not 0 < priority < (1 << bits):
                raise ValueError(
                    "The maximum syscall priority must fit configPRIO_BITS and be nonzero")
        except ValueError as error:
            raise ConanInvalidConfiguration(str(error)) from error

    def build_requirements(self):
        self.tool_requires("cmake/[^4.0.0]")
        self.tool_requires("ninja/[^1.13.1]")

    def package_id(self):
        # The kernel is C; its binary does not depend on a C++ dialect or runtime.
        self.info.settings.rm_safe("compiler.cppstd")
        self.info.settings.rm_safe("compiler.libcxx")

    @property
    def run_qemu(self):
        return self.conf.get("user.freertos:run_qemu", default=False,
                             check_type=bool)

    def generate_freertos_config(self):
        lines = ["#ifndef FREERTOS_CONFIG_H", "#define FREERTOS_CONFIG_H"]
        for key in self.default_options:
            if key == "FREERTOS_HEAP":
                continue
            value = str(self.options.get_safe(key))
            value = {"True": "1", "False": "0"}.get(value, value)
            # Mode 2 enables the scheduler's custom tickless integration without
            # compiling the upstream SysTick implementation or its clock state.
            if key == "configUSE_TICKLESS_IDLE" and value == "1":
                value = "2"
            lines.append(f"#define {key} {value}")
        if self.options.configUSE_TIMERS:
            lines.append("#define INCLUDE_xTimerPendFunctionCall 1")
        if self.options.configUSE_PICOLIBC_TLS:
            lines.extend([
                '#include <picolibc.h>',
                '#ifndef __THREAD_LOCAL_STORAGE',
                '#error "configUSE_PICOLIBC_TLS requires picolibc with native TLS"',
                '#endif',
                '/* The upstream TLS helper expects a major-version macro. */',
                '#ifndef __PICOLIBC_MAJOR__',
                '#define __PICOLIBC_MAJOR__ __PICOLIBC__',
                '#endif',
            ])
        lines.extend([hard_coded_freertos_config,
                     "#endif /* FREERTOS_CONFIG_H */", ""])
        return "\n".join(lines)

    def source(self):
        get(self,
            **self.conan_data["sources"][self.version],
            destination="third_party/",
            strip_root=True)
        apply_conandata_patches(self)

    def layout(self):
        cmake_layout(self)

    def generate(self):
        config_directory = Path(self.generators_folder) / "include"
        save(self, str(config_directory / "FreeRTOSConfig.h"),
             self.generate_freertos_config())
        tc = CMakeToolchain(self)
        tc.generator = "Ninja"
        tc.variables["FREERTOS_CONFIG_DIRECTORY"] = config_directory.as_posix()
        tc.variables["FREERTOS_HEAP"] = int(str(self.options.FREERTOS_HEAP))
        tc.variables["FREERTOS_PORT"] = self.freertos_port
        tc.variables["FREERTOS_PORT_DIRECTORY"] = self.port_directory
        tc.cache_variables["BUILD_TESTING"] = self.run_qemu and not self.conf.get(
            "tools.build:skip_test", default=False, check_type=bool)
        tc.variables["FREERTOS_TEST_TICKLESS"] = bool(
            self.options.configUSE_TICKLESS_IDLE)
        tc.variables["FREERTOS_TEST_EXCEPTION_TLS"] = self.conf.get(
            "user.freertos:test_exception_tls", default=False, check_type=bool)
        tc.generate()
        CMakeDeps(self).generate()

    def build(self):
        cmake = CMake(self)
        cmake.configure()
        cmake.build()
        if self.run_qemu:
            cmake.ctest(["--output-on-failure"])

    def package(self):
        cmake = CMake(self)
        cmake.install()
        copy(self, "LICENSE", src=self.source_folder,
             dst=str(Path(self.package_folder) / "licenses" / "recipe"))
        copy(self, "LICENSE.md", src=str(Path(self.source_folder) / "third_party"),
             dst=str(Path(self.package_folder) / "licenses" / "freertos"))

    def package_info(self):
        self.cpp_info.libs = ["freertos_kernel"]
        # FreeRTOS 11 embeds the port OBJECT library in the kernel archive.
        if Version(str(self.version)) < "11.0.0":
            self.cpp_info.libs.append("freertos_kernel_port")
        self.cpp_info.set_property("cmake_target_name", "freertos")
