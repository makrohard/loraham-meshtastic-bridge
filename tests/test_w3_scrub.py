# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""tools/w3/scrub.py: a proof copy for publishing has no local paths, host name or e-mail, and its sums match."""

import hashlib
import importlib.util
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("scrub", ROOT / "tools" / "w3" / "scrub.py")
scrub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scrub)


def proof(tmp_path, **files):
    src = tmp_path / "home" / "u" / "out" / "dry-1"
    src.mkdir(parents=True)
    for name, text in files.items():
        (src / name.replace("_", ".")).write_text(text)
    (src / "SHA256SUMS").write_text("stale\n")
    return src


def test_a_scrubbed_copy_keeps_what_a_reader_needs_and_nothing_local(tmp_path):
    home = str(tmp_path / "home" / "u")
    src = proof(tmp_path, MANIFEST_md="- host: h1 Linux; image id 7h1c0e\n- bridge: 5cbe9e2 from /scratch/x/fd/conf.sock\n",
                bridge_log=f"listening 127.0.0.1:24403 node 0x4C484D54 at {home}/w/tool by a@b.example\n",
                meshtasticd_log="VFS root at /root/.portduino/default\n")   # inside the container: kept
    dst = tmp_path / "pub" / "dry-1"
    assert scrub.scrub(src, dst, [("/scratch/x", "<scratch>")], home, "h1") == []
    out = {p.name: p.read_text() for p in dst.iterdir()}
    text = out["MANIFEST.md"] + out["bridge.log"]
    assert out["meshtasticd.log"] == "VFS root at /root/.portduino/default\n"
    assert home not in text and not re.search(r"\bh1\b", text) and "a@b.example" not in text and "/scratch/x" not in text
    assert "<host> Linux" in text and "<scratch>/fd/conf.sock" in text and "~/w/tool" in text and "<email>" in text
    assert "7h1c0e" in text and "5cbe9e2" in text and "0x4C484D54" in text and "127.0.0.1:24403" in text
    assert "scrubbed for publishing" in out["MANIFEST.md"].splitlines()[-1]
    sums = dict(reversed(line.split("  ")) for line in out["SHA256SUMS"].splitlines())
    assert sums == {n: hashlib.sha256((dst / n).read_bytes()).hexdigest() for n in ("MANIFEST.md", "bridge.log", "meshtasticd.log")}


def test_a_copy_with_another_home_path_left_is_refused(tmp_path):
    src = proof(tmp_path, run_out="tar /home/other/img.tar\n")
    dst = tmp_path / "pub" / "dry-1"
    bad = scrub.scrub(src, dst, [], str(tmp_path / "home" / "u"), "h1")
    assert bad == ["run.out: /home/other"] and not dst.exists()
