# Copyright 2026 Khalil Estell and the libhal contributors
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

"""Check coverage and failure propagation without building or uploading packages."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("build_kernel.sh").resolve()


class BuildKernelTests(unittest.TestCase):
    def run_driver(self, mode, fail_arch=""):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake = root / "conan"
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "with open(os.environ['CONAN_CALL_LOG'], 'a') as log:\n"
                "    log.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                "sys.exit(int(bool(os.environ['FAIL_ARCH']) and "
                "('hal/bare/' + os.environ['FAIL_ARCH']) in sys.argv))\n")
            fake.chmod(0o755)
            log = root / "calls.jsonl"
            summary = root / "summary.md"
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                       CONAN_CALL_LOG=str(log), FAIL_ARCH=fail_arch,
                       GITHUB_STEP_SUMMARY=str(summary))
            result = subprocess.run(
                ["bash", str(SCRIPT), mode, "11.3.3", "llvm-23"],
                env=env, text=True, capture_output=True, check=False)
            calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            return result.returncode, calls, summary.read_text() if summary.exists() else ""

    def test_release_covers_every_architecture_and_build_type(self):
        status, calls, summary = self.run_driver("release")
        self.assertEqual(status, 0)
        expected = {(arch, kind)
                    for arch in ("cortex-m0", "cortex-m0plus", "cortex-m3", "cortex-m4", "cortex-m4f")
                    for kind in ("Debug", "MinSizeRel", "Release")}
        actual = {(next(arg for arg in call if arg.startswith("hal/bare/")).removeprefix("hal/bare/"),
                   next(arg for arg in call if arg.startswith("build_type=")).removeprefix("build_type="))
                  for call in calls}
        self.assertEqual(len(calls), 15)
        self.assertEqual(actual, expected)
        self.assertEqual(summary.count("| PASS |"), 15)
        for call in calls:
            self.assertIn("hal/tc/llvm-23", call)
            self.assertIn("--version=11.3.3", call)
            self.assertIn("--build=freertos/*", call)
            self.assertNotIn("--test-folder", call)

    def test_check_preserves_heap_timer_and_debug_coverage(self):
        status, calls, _ = self.run_driver("check")
        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 8)
        for heap in (4, 5):
            selected = [call for call in calls if f"freertos/*:FREERTOS_HEAP={heap}" in call]
            self.assertEqual(len(selected), 1)
            self.assertIn("freertos/*:configUSE_TIMERS=True", selected[0])
        self.assertEqual(sum("build_type=Debug" in call for call in calls), 1)

    def test_failed_build_is_reported_and_other_configurations_still_run(self):
        status, calls, summary = self.run_driver("release", fail_arch="cortex-m3")
        self.assertNotEqual(status, 0)
        self.assertEqual(len(calls), 15)
        self.assertEqual(summary.count("| FAIL |"), 3)
        self.assertEqual(summary.count("| PASS |"), 12)

    def test_unknown_mode_does_not_build(self):
        status, calls, _ = self.run_driver("unknown")
        self.assertNotEqual(status, 0)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
