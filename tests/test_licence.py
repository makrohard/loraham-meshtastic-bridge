# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""Every source file carries the SPDX licence line, and LICENSE is the GPL version 3 text."""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPDX = "# SPDX-License-Identifier: GPL-3.0-or-later"


def sources():
    found = [*ROOT.glob("loraham_mt/**/*.py"), *ROOT.glob("tests/*.py"), *ROOT.glob("tools/**/*.sh"),
             *ROOT.glob("tools/**/*.py")]
    return [p for p in found
            if not p.name.endswith("_pb2.py")]


def test_every_source_file_names_its_licence():
    missing = [str(p.relative_to(ROOT)) for p in sources() if SPDX not in p.read_text().splitlines()[:3]]
    assert sources() and missing == []


def test_the_licence_file_is_the_gpl_3():
    text = (ROOT / "LICENSE").read_text()
    assert "GNU GENERAL PUBLIC LICENSE" in text and "Version 3, 29 June 2007" in text


def test_the_package_declares_the_same_licence():
    assert 'license = "GPL-3.0-or-later"' in (ROOT / "pyproject.toml").read_text()
