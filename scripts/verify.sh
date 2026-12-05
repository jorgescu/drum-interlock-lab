#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .ci-output
case "${1:-core}" in
  core)
    python -m pip install --require-hashes -r ci/requirements.txt
    python -m unittest discover -s tests -p 'test_*.py' -v
    node tests/wasm_parity.mjs
    node tests/scenarios.mjs
    python -m unittest discover -s telemetry/tests -v
    python -m telemetry replay --seed 7 --out .ci-output/first
    python -m telemetry replay --seed 7 --out .ci-output/second
    diff -qr .ci-output/first .ci-output/second
    python -m telemetry verify-log .ci-output/first/burst.json .ci-output/verified.db
    ;;
  zephyr)
    : "${ZEPHYR_BASE:?A configured Zephyr 4.2.0 workspace is required}"
    test "$(git -C "$ZEPHYR_BASE" describe --tags --exact-match)" = v4.2.0
    west build -b adafruit_feather_nrf52840 -s "$PWD/firmware" -d .ci-output/feather
    ZEPHYR_TOOLCHAIN_VARIANT=host west build -b native_sim/native/64 -s "$PWD/tests/ztest" -d .ci-output/ztest
    .ci-output/ztest/zephyr/zephyr.exe -no-rt
    ;;
  *) echo "Unknown verification lane" >&2; exit 64 ;;
esac
