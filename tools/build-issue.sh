#!/usr/bin/env bash
# Build one on-site issue from a layout-lab export.
#
#   tools/build-issue.sh <release-dir> <slug> <display title> <issue label>
#
# e.g. tools/build-issue.sh ~/.../publish/release-23 cinnamon-and-honey \
#        "Cinnamon and Honey" "Issue 1"
#
# The work is in build-issue.py next to this file; this is the entry point the
# README and the notes name. See that file's header for what it produces.
set -euo pipefail
exec python3 "$(dirname "$0")/build-issue.py" "$@"
