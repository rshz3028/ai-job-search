"""trim_board keeps only the HelloWork posting body (menus listed every contract type)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from tracks.common import GUARD_MARK, trim_board  # noqa: E402

PAGE = "Offres en alternance\nMenu\n\nLe job\nVendeur temps partiel 20h\nCreer votre compte Hellowork\nType de contrat Alternance Stage"
URL = "https://www.hellowork.com/fr-fr/emplois/1.html"


def test_hellowork_body_only():
    out = trim_board(URL, PAGE)
    assert "Vendeur temps partiel" in out
    assert "alternance" not in out.lower()


def test_guard_line_kept():
    out = trim_board(URL, f"{GUARD_MARK} hidden text\n" + PAGE)
    assert out.startswith(GUARD_MARK) and "alternance" not in out.lower()


def test_other_sites_untouched():
    assert trim_board("https://example.com/job", PAGE) == PAGE
