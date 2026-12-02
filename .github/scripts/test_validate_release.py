# Copyright 2026 Khalil Estell and the libhal contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from copy import deepcopy
from itertools import product
from pathlib import Path
import unittest

import validate_release as release


def complete_release():
    packages = {}
    for index, (compiler, arch, build_type) in enumerate(product(
            ("gcc", "clang"),
            ("cortex-m0", "cortex-m0plus", "cortex-m3", "cortex-m4", "cortex-m4f"),
            ("Debug", "MinSizeRel", "Release"))):
        packages[str(index)] = {"info": {
            "settings": {
                "os": "baremetal", "compiler": compiler, "arch": arch,
                "compiler.version": "14" if compiler == "gcc" else "23",
                "build_type": build_type},
            "options": {"configTICK_RATE_HZ": "1000"}}}
    return {"Local Cache": {"freertos/10.6.0": {
        "revisions": {"recipe": {"packages": packages}}}}}


class ReleaseValidation(unittest.TestCase):
    def setUp(self):
        self.document = complete_release()
        self.recipe = self.document["Local Cache"]["freertos/10.6.0"]
        self.packages = self.recipe["revisions"]["recipe"]["packages"]

    def test_supported_version(self):
        release.validate("10.6.0", Path(__file__).resolve().parents[2])

    def test_reject_bad_and_unsupported_versions(self):
        root = Path(__file__).resolve().parents[2]
        for version in ("v10.6.0", "10.6.1", "latest", "10.6.0/*", ""):
            with self.subTest(version=version), self.assertRaises(ValueError):
                release.validate(version, root)

    def test_complete_matrix(self):
        release.validate_packages(self.document, "10.6.0")

    def test_missing_binary(self):
        del self.packages["0"]
        with self.assertRaises(ValueError):
            release.validate_packages(self.document, "10.6.0")

    def test_multiple_recipe_revisions(self):
        self.recipe["revisions"]["other"] = deepcopy(
            self.recipe["revisions"]["recipe"])
        with self.assertRaises(ValueError):
            release.validate_packages(self.document, "10.6.0")

    def test_mixed_options(self):
        self.packages["0"]["info"]["options"]["configTICK_RATE_HZ"] = "500"
        with self.assertRaises(ValueError):
            release.validate_packages(self.document, "10.6.0")

    def test_compiler_variants_cannot_collapse(self):
        self.packages["15"]["info"]["settings"]["compiler"] = "gcc"
        with self.assertRaises(ValueError):
            release.validate_packages(self.document, "10.6.0")

    def test_compiler_version_mismatch(self):
        self.packages["0"]["info"]["settings"]["compiler.version"] = "15"
        with self.assertRaises(ValueError):
            release.validate_packages(self.document, "10.6.0")


if __name__ == "__main__":
    unittest.main()
