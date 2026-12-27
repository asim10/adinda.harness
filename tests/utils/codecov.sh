#!/usr/bin/env bash
# Generate ansible-test coverage XML reports and upload them to Codecov.
#
# Usage (run from the collection root, after `ansible-test ... --coverage`):
#   CODECOV_TOKEN=... tests/utils/codecov.sh [extra ansible-test coverage args]
#
# Requirements: ansible-test on PATH and codecov-cli (`codecovcli`) installed
# from the approved internal package index. The token is read from CODECOV_TOKEN.
set -euo pipefail

coverage_dir="tests/output/coverage"
reports_dir="tests/output/reports"

if ! find "${coverage_dir}" -mindepth 1 -name '.*' -prune -o -print -quit 2>/dev/null | grep -q .; then
    echo "No coverage data found in ${coverage_dir}; nothing to do."
    exit 0
fi

ansible-test coverage xml -v --requirements --group-by command --group-by version "$@"

if [ -z "${CODECOV_TOKEN:-}" ]; then
    echo "CODECOV_TOKEN is not set; reports generated in ${reports_dir} but not uploaded."
    exit 0
fi

if ! command -v codecovcli >/dev/null 2>&1; then
    echo "codecovcli not found; install codecov-cli from the internal package index." >&2
    exit 1
fi

shopt -s nullglob
reports=("${reports_dir}"/coverage=*.xml)
if [ "${#reports[@]}" -eq 0 ]; then
    echo "No coverage XML reports were generated."
    exit 0
fi

# Example: tests/output/reports/coverage=units=python-3.12.xml -> units,python_3_12
for file in "${reports[@]}"; do
    flags="${file##*/coverage=}"
    flags="${flags%.xml}"
    flags="${flags//=/,}"
    flags="${flags//[^a-zA-Z0-9_,]/_}"

    codecovcli upload-process \
        --file "${file}" \
        --flag "${flags}" \
        --disable-search \
        || echo "Failed to upload coverage report to Codecov: ${file}"
done
