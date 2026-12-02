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

"""Reject release versions that do not identify a supported upstream kernel."""

import argparse
from itertools import product
import json
from pathlib import Path
import re

import yaml


def validate(version, root):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Use an upstream X.Y.Z version without a v prefix")
    with (root / "conandata.yml").open() as source:
        sources = yaml.safe_load(source)["sources"]
    with (root / "config.yml").open() as source:
        versions = yaml.safe_load(source)["versions"]
    if version not in sources or version not in versions:
        raise ValueError(f"Unsupported kernel version: {version}")
    if versions[version]["folder"] != ".":
        raise ValueError(
            "This workflow builds the recipe at the repository root")


def validate_packages(document, version):
    recipes = document["Local Cache"]
    reference = f"freertos/{version}"
    if set(recipes) != {reference}:
        raise ValueError("The release must contain only the requested kernel")
    revisions = recipes[reference]["revisions"]
    if len(revisions) != 1:
        raise ValueError("All binaries must come from the same recipe revision")
    packages = next(iter(revisions.values()))["packages"]
    expected = set(product(
        ("gcc", "clang"),
        ("cortex-m0", "cortex-m0plus", "cortex-m3", "cortex-m4", "cortex-m4f"),
        ("Debug", "MinSizeRel", "Release")))
    actual = set()
    compiler_versions = {"gcc": set(), "clang": set()}
    options = set()
    for package in packages.values():
        settings = package["info"]["settings"]
        compiler = settings["compiler"]
        if settings["os"] != "baremetal" or compiler not in compiler_versions:
            raise ValueError("Unexpected compiler or OS in the release")
        actual.add((compiler, settings["arch"], settings["build_type"]))
        compiler_versions[compiler].add(settings["compiler.version"])
        options.add(tuple(sorted(package["info"]["options"].items())))
    if actual != expected or len(packages) != len(expected):
        raise ValueError(
            "Expected all 30 compiler/architecture/build-type binaries")
    if any(len(versions) != 1 for versions in compiler_versions.values()):
        raise ValueError("Expected one version of each compiler per release")
    if len(options) != 1:
        raise ValueError(
            "All release binaries must share the standard kernel options")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--packages", type=Path)
    args = parser.parse_args()
    try:
        validate(args.version, Path(__file__).resolve().parents[2])
        if args.packages:
            with args.packages.open() as package_file:
                validate_packages(json.load(package_file), args.version)
    except (ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Validated FreeRTOS {args.version}")
