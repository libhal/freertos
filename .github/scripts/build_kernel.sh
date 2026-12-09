#!/usr/bin/env bash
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

set -euo pipefail

mode=${1:?Usage: build_kernel.sh check|release VERSION COMPILER}
version=${2:?Missing kernel version}
compiler=${3:?Missing compiler profile}
configurations=()

case "$mode" in
  check)
    configurations=(
      "cortex-m0 cortex-m0 MinSizeRel 3 False"
      "cortex-m0plus cortex-m0plus MinSizeRel 3 False"
      "cortex-m3 cortex-m3 MinSizeRel 3 False"
      "cortex-m4 cortex-m4 MinSizeRel 3 False"
      "cortex-m4f cortex-m4f MinSizeRel 3 False"
      "heap4-timers cortex-m3 MinSizeRel 4 True"
      "heap5-timers cortex-m3 MinSizeRel 5 True"
      "debug cortex-m3 Debug 3 False"
      "tickless-m0 cortex-m0 MinSizeRel 3 False True False"
      "tickless-m3 cortex-m3 MinSizeRel 3 False True False"
      "tickless-m4f cortex-m4f MinSizeRel 3 False True False"
      "tickless-16 cortex-m3 MinSizeRel 3 False True True"
    )
    ;;
  release)
    for arch in cortex-m0 cortex-m0plus cortex-m3 cortex-m4 cortex-m4f; do
      for build_type in Debug MinSizeRel Release; do
        configurations+=("$arch-$build_type $arch $build_type 3 False")
      done
    done
    ;;
  *)
    echo "Unknown build mode: $mode" >&2
    exit 2
    ;;
esac

if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
  {
    echo "### FreeRTOS $version / $compiler / $mode"
    echo
    echo '| Configuration | Result |'
    echo '| --- | --- |'
  } >> "$GITHUB_STEP_SUMMARY"
fi

failed=0
for configuration in "${configurations[@]}"; do
  read -r name arch build_type heap timers tickless ticks16 <<< "$configuration"
  echo "::group::$version / $compiler / $name"
  # Keep test_package enabled for every ABI/configuration, including its
  # negative link check. Rebuild this checkout even if a binary is cached.
  if conan create . --version="$version" --build=missing --build='freertos/*' \
      -pr:h "hal/tc/$compiler" -pr:h "hal/bare/$arch" \
      -s:h "build_type=$build_type" \
      -o "freertos/*:FREERTOS_HEAP=$heap" \
      -o "freertos/*:configUSE_TIMERS=$timers" \
      -o "freertos/*:configUSE_TICKLESS_IDLE=${tickless:-False}" \
      -o "freertos/*:configUSE_16_BIT_TICKS=${ticks16:-False}" \
      -c "tools.cmake.cmake_layout:test_folder=${RUNNER_TEMP:-${TMPDIR:-/tmp}}/freertos-$version-$compiler-$name"; then
    result=PASS
  else
    result=FAIL
    failed=1
  fi
  echo '::endgroup::'
  if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
    echo "| $name | $result |" >> "$GITHUB_STEP_SUMMARY"
  fi
done

exit "$failed"
