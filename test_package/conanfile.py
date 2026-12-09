#!/usr/bin/python
#
# Copyright 2024 - 2025 Khalil Estell and the libhal contributors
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
from conan.errors import ConanInvalidConfiguration
from conan.tools.cmake import CMake, CMakeDeps, CMakeToolchain, cmake_layout


class TestPackageConan(ConanFile):
    settings = "os", "arch", "compiler", "build_type"
    test_type = "explicit"

    def build_requirements(self):
        self.tool_requires("cmake/[^4.0.0]")
        self.tool_requires("ninja/[^1.13.1]")

    def requirements(self):
        self.requires(self.tested_reference_str)

    def layout(self):
        cmake_layout(self)

    def generate(self):
        tc = CMakeToolchain(self)
        tc.generator = "Ninja"
        tc.variables["FREERTOS_TEST_PICOLIBC_TLS"] = bool(
            self.dependencies["freertos"].options.configUSE_PICOLIBC_TLS)
        tc.variables["FREERTOS_TEST_TICKLESS"] = bool(
            self.dependencies["freertos"].options.configUSE_TICKLESS_IDLE)
        tc.variables["FREERTOS_TEST_RUN_QEMU"] = self.conf.get(
            "user.freertos:run_qemu", default=False, check_type=bool)
        tc.variables["FREERTOS_TEST_EXCEPTION_TLS"] = self.conf.get(
            "user.freertos:test_exception_tls", default=False, check_type=bool)
        if (tc.variables["FREERTOS_TEST_RUN_QEMU"] and
                self.settings.arch != "cortex-m3"):
            raise ConanInvalidConfiguration("The QEMU test uses the Cortex-M3 AN385 board")
        tc.generate()
        CMakeDeps(self).generate()

    def build(self):
        cmake = CMake(self)
        cmake.configure()
        cmake.build()

    def test(self):
        if self.conf.get("user.freertos:run_qemu", default=False, check_type=bool):
            CMake(self).ctest(["--output-on-failure"])
