# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""tools/w3/abspath.sh: run-w3.sh's paths stay right when its parts run from another directory."""

import pathlib
import subprocess

ABSPATH = pathlib.Path(__file__).resolve().parent.parent / "tools" / "w3" / "abspath.sh"


def resolved(cwd, *values) -> list[str]:
    return subprocess.run([str(ABSPATH), *values], cwd=cwd, capture_output=True, text=True,  # noqa: S603 (own script)
                          check=True).stdout.splitlines()


def test_a_relative_path_is_taken_against_where_it_was_given(tmp_path):
    (tmp_path / "other").mkdir()
    assert resolved(tmp_path, ".venv/bin/python") == [f"{tmp_path}/.venv/bin/python"]
    assert resolved(tmp_path / "other", "../out") == [f"{tmp_path}/other/../out"]


def test_an_absolute_path_stays_and_a_bare_command_comes_from_path(tmp_path):
    sh = resolved(tmp_path, "/usr/bin/env", "sh")
    assert sh[0] == "/usr/bin/env" and sh[1].startswith("/") and sh[1].endswith("/sh")


def test_a_bare_name_path_does_not_know_stays_as_it_is(tmp_path):
    assert resolved(tmp_path, "no-such-command-w3") == ["no-such-command-w3"]


def test_a_directory_name_is_taken_against_where_it_was_given_not_from_path(tmp_path):
    assert resolved(tmp_path, "-d", "sh", "w3-results", "a/b", "/abs") == [
        f"{tmp_path}/sh", f"{tmp_path}/w3-results", f"{tmp_path}/a/b", "/abs"]


RUN_W3 = ABSPATH.parent / "run-w3.sh"
STUB_PODMAN = """#!/bin/sh
case "$1 $2" in
  "image exists") exit 0 ;;
  "image inspect") echo 0123456789abcdef ;;
  "unshare rm") shift; exec "$@" ;;
esac
exit 0
"""
STUB_PY = """#!/bin/sh
[ "$1" = -V ] && { echo "Python 3.x"; exit 0; }
printf '%s\\n' "$PWD" "$@" > "$W3_TEST_ARGS"
"""


def test_run_w3_hands_w3run_absolute_dirs_for_a_bare_outdir_and_a_relative_scratch(tmp_path):
    """run-w3.sh w3-results, W3_SCRATCH=scr, started in tmp_path: w3run.py (run from tools/w3) gets both absolute."""
    stub_podman, stub_py, args = tmp_path / "podman", tmp_path / "py", tmp_path / "args"
    stub_podman.write_text(STUB_PODMAN)
    stub_py.write_text(STUB_PY)
    stub_podman.chmod(0o755)
    stub_py.chmod(0o755)
    (tmp_path / "scr").mkdir()
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "W3_IMAGE": "localhost/x:y", "W3_PODMAN": str(stub_podman),
           "W3_PY": str(stub_py), "W3_BRIDGE_PY": str(stub_py), "W3_MT_PY": str(stub_py), "W3_SCRATCH": "scr",
           "W3_TEST_ARGS": str(args)}
    subprocess.run([str(RUN_W3), "w3-results"], cwd=tmp_path, env=env, capture_output=True, text=True,  # noqa: S603
                   timeout=60, check=False)
    cwd, *argv = args.read_text().splitlines()
    assert cwd == str(RUN_W3.parent) and argv[0] == "-I" and argv[1] == "w3run.py"
    proof, scratch = argv[2], argv[3]
    assert proof.startswith(f"{tmp_path}/w3-results/dry-") and scratch == f"{tmp_path}/scr"
