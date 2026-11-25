# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""Copy a proof folder for publishing, with local details taken out.

Replaced in every file: the given OLD=NEW pairs first (e.g. the run's scratch dir -> <scratch>), then the proof
folder's own path -> <proof>, the home directory -> ~, this host's name -> <host>, e-mail addresses -> <email>.
What a reader needs stays: commits, image ids, ports, the run's synthetic node numbers and MAC. MANIFEST.md gets a
"scrubbed" line, SHA256SUMS is computed again over the scrubbed files, and the copy is refused if anything that
looks like a home directory (any user's) or the host name is still in it.
Usage: python scrub.py SRC DST [OLD=NEW ...]
"""

import hashlib
import os
import pathlib
import re
import socket
import sys

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def scrub_text(text: str, pairs: list[tuple[str, str]], host: str) -> str:
    for old, new in pairs:
        text = text.replace(old, new)
    if host:  # as a whole word only: a short name must not cut into hashes or ids
        text = re.sub(r"\b" + re.escape(host) + r"\b", "<host>", text)
    return EMAIL.sub("<email>", text)


HOME_LIKE = re.compile(r"(?<![\w~])/(?:var/)?home/[^/\s'\"]+")  # not /root: meshtasticd's paths in its container


def leftovers(text: str, host: str) -> list[str]:
    """Anything that still looks like a home directory (any user's), or this host's name."""
    found = [m.group(0) for m in HOME_LIKE.finditer(text)]
    if host:
        found += [m.group(0) for m in re.finditer(r"\b" + re.escape(host) + r"\b", text)]
    return found


def scrub(src: pathlib.Path, dst: pathlib.Path, extra: list[tuple[str, str]], home: str, host: str) -> list[str]:
    pairs = [*extra, (str(src.resolve()), "<proof>"), (str(src), "<proof>")]
    if home not in ("", "/"):
        pairs.append((home, "~"))
    dst.mkdir(parents=True, exist_ok=False)
    names = sorted(p.name for p in src.iterdir() if p.is_file() and p.name != "SHA256SUMS")
    bad = []
    for name in names:
        text = scrub_text((src / name).read_text(errors="replace"), pairs, host)
        if name == "MANIFEST.md":
            text += "- scrubbed for publishing: local paths, host name and e-mail addresses replaced (tools/w3/scrub.py)\n"
        bad += [f"{name}: {x}" for x in leftovers(text, host)]
        (dst / name).write_text(text)
    if bad:
        for name in names:
            (dst / name).unlink()
        dst.rmdir()
        return bad
    sums = "".join(f"{hashlib.sha256((dst / n).read_bytes()).hexdigest()}  {n}\n" for n in names)
    (dst / "SHA256SUMS").write_text(sums)
    return []


def main(argv: list[str]) -> int:
    src, dst, *rest = argv
    extra = [tuple(x.split("=", 1)) for x in rest]
    bad = scrub(pathlib.Path(src), pathlib.Path(dst), extra, os.path.expanduser("~"), socket.gethostname())
    if bad:
        print("refused, still in the copy:", *bad[:10], sep="\n  ")
        return 1
    print(f"scrubbed {src} -> {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
