#!/usr/bin/env python3
"""Document build toolchain shared by build_verify.py and autodoc.py: JSON -> DOCX (node template) -> PDF.

Nothing personal lives here: the contact block, the person's name (delivery file names) and the templates come
from user/profile.json (settings.templates = {"cv": "cv/<template>", "letter": "cover_letters/<template>"}).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import user_profile  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TEMPLATES = {"cv": "cv/sidebar", "letter": "cover_letters/plain"}


def template(kind: str) -> str:
    t = user_profile.get("settings.templates", {}) or {}
    return t.get(kind) or DEFAULT_TEMPLATES[kind]


def contact() -> dict:
    """The CV contact block: documents.contact, else the plain contact fields."""
    c = user_profile.get("documents.contact") or {}
    if c:
        return c
    p = user_profile.get("contact", {}) or {}
    return {"phone": p.get("phone", ""), "email": p.get("email", ""), "location": p.get("location", "")}


def file_stem() -> str:
    """'First_Last' for delivery file names (First_Last_Resume_<Company>.pdf)."""
    name = user_profile.get("identity.name", "") or "Candidate"
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", ascii_name).strip("_")


def delivery_names(company: str, fr: bool) -> tuple[str, str]:
    c = re.sub(r"[^A-Za-z0-9]+", "_", company).strip("_")
    return f"{file_stem()}_Resume_{c}", f"{'Lettre_Motivation' if fr else 'Cover_Letter'}_{c}"


def norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def run(cmd: str, cwd: str = ROOT) -> str:
    r = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(cmd + "\n" + (r.stdout + r.stderr)[-800:])
    return r.stdout


def build_one(d: str, name: str, tpl: str) -> str:
    """<d>/<name>.json -> <d>/<name>.docx -> <d>/<name>.pdf with templates/<tpl>; returns the PDF path."""
    cwd = os.path.join(ROOT, d)
    for ext in (".pdf", ".docx"):
        try:
            os.remove(os.path.join(cwd, name + ext))
        except FileNotFoundError:
            pass
    run(f"node ../templates/{tpl}/build.js {name}.json", cwd)
    to_pdf(cwd, name, tpl)
    return os.path.join(cwd, name + ".pdf")


def to_pdf(cwd: str, name: str, tpl: str) -> None:
    """DOCX -> PDF with Microsoft Word (the template's docx2pdf.ps1), else LibreOffice (soffice) on any OS."""
    import shutil
    ps1 = os.path.join(ROOT, "templates", tpl, "docx2pdf.ps1")
    if sys.platform == "win32" and os.path.exists(ps1):
        try:
            run(f'powershell -NoProfile -ExecutionPolicy Bypass -File "{ps1}" {name}.docx', cwd)
            return
        except RuntimeError:
            if not shutil.which("soffice"):
                raise
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("no PDF converter: install Microsoft Word (Windows) or LibreOffice (python tools/bootstrap.py doctor)")
    run(f'"{soffice}" --headless --convert-to pdf --outdir . {name}.docx', cwd)


def pages(pdf: str) -> int:
    return int(re.search(r"Pages:\s+(\d+)", run(f'pdfinfo "{pdf}"')).group(1))


def text_of(pdf: str) -> str:
    return run(f'pdftotext -layout -enc UTF-8 "{pdf}" -')
