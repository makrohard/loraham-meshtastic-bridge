#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
# Print each argument as an absolute path. Without -d: a relative path against the current directory, a bare
# command name as PATH finds it (unchanged when PATH has none). With -d (directories): always against the current
# directory. run-w3.sh runs its parts from tools/w3, so a path given relative to where it was started would point
# elsewhere there.
dirs=
[ "${1:-}" = -d ] && { dirs=1; shift; }
for v in "$@"; do
  case $v in
    /*|"") printf '%s\n' "$v" ;;
    */*) printf '%s\n' "$PWD/$v" ;;
    *) if [ -n "$dirs" ]; then printf '%s\n' "$PWD/$v"; else command -v -- "$v" || printf '%s\n' "$v"; fi ;;
  esac
done
