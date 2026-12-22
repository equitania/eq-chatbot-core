"""Guards the audit exception for CVE-2026-137940 in .github/workflows/ci.yml.

Pillow's ImageMath crashes on a crafted image (integer divide or modulo by -1).
CI ignores the advisory because the package never touches ImageMath. Whoever
needs ImageMath has to remove the exception first.
"""

from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[2] / "src" / "eq_chatbot_core"


def test_package_does_not_use_imagemath():
    files = list(SRC.rglob("*.py"))
    assert files, f"no sources found under {SRC}"
    assert [str(f.relative_to(SRC)) for f in files if "ImageMath" in f.read_text(encoding="utf-8")] == []
