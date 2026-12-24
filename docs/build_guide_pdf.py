"""Convertit CONTRIBUTIONS.md en CONTRIBUTIONS.pdf (A4, mise en page imprimable).

Prérequis : `pip install markdown-it-py mdit-py-plugins` et Microsoft Edge (ou Chrome) installé.
Usage (depuis la racine du projet) :  python docs/build_guide_pdf.py
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "CONTRIBUTIONS.md"
OUT = ROOT / "CONTRIBUTIONS.pdf"

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]

CSS = """
@page { size: A4; margin: 18mm 17mm 20mm 17mm;
  @bottom-center { content: "MedChain · Guide de l'équipe · page " counter(page) " / " counter(pages);
                   font: 8.5pt Calibri, sans-serif; color: #6b7c85; } }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font: 10.5pt/1.45 Calibri, "Segoe UI", sans-serif; color: #1a1a1a; }
h1 { font: bold 24pt Cambria, Georgia, serif; color: #0F2E3D; margin: 0 0 4pt; }
h1 + p { color: #44535b; margin-top: 0; }
h2 { font: bold 17pt Cambria, Georgia, serif; color: #0F2E3D; margin: 0 0 8pt;
     padding-bottom: 4pt; border-bottom: 1.5pt solid #0E7C86; break-after: avoid; }
h2.newpage { break-before: page; }
h3 { font-size: 12.5pt; color: #0E7C86; margin: 14pt 0 4pt; break-after: avoid; }
p, li { orphans: 3; widows: 3; }
ul, ol { padding-left: 18pt; margin: 4pt 0 8pt; }
li { margin: 1.5pt 0; }
a { color: #0E7C86; text-decoration: none; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 10pt; font-size: 9.5pt; }
th { background: #0E7C86; color: #fff; text-align: left; font-weight: bold; }
th, td { padding: 4pt 6pt; border: 0.5pt solid #cfe0e2; vertical-align: top; }
tr:nth-child(even) td { background: #EAF4F5; }
tr { break-inside: avoid; }
code { font: 9pt Consolas, "Courier New", monospace; background: #EAF4F5; padding: 0 2pt; border-radius: 2pt; }
pre { background: #0F2E3D; color: #f3f7f8; padding: 8pt 10pt; border-radius: 4pt;
      font-size: 7.6pt; line-height: 1.35; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; color: inherit; padding: 0; font-size: inherit; }
blockquote { margin: 8pt 0; padding: 6pt 10pt; background: #EAF4F5; border-radius: 4pt; color: #24343b; }
blockquote p { margin: 0; }
hr { display: none; }
strong { color: #0F2E3D; }
"""


def slugify(value: str) -> str:
    """Identifiants d'ancre identiques à ceux de GitHub (liens du sommaire)."""
    return re.sub(r"[^\w\- ]", "", value.strip().lower()).replace(" ", "-")


def build_html() -> str:
    text = SRC.read_text(encoding="utf-8")
    md = MarkdownIt("commonmark").enable("table").use(anchors_plugin, min_level=1, max_level=3, slug_func=slugify)
    body = md.render(text)
    # liens vers d'autres fichiers du dépôt : inutiles dans un PDF -> texte simple
    body = re.sub(r'<a href="(?!#|https?:)[^"]*">(.*?)</a>', r"\1", body)
    # une nouvelle page pour chaque grande partie (sauf le sommaire)
    first = True

    def h2(m):
        nonlocal first
        if first:
            first = False
            return m.group(0)
        return m.group(0).replace("<h2", '<h2 class="newpage"', 1)

    body = re.sub(r"<h2[^>]*>", h2, body)
    return f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>MedChain - Guide de l\'équipe</title><style>{CSS}</style></head><body>{body}</body></html>'


def main() -> None:
    browser = next((b for b in BROWSERS if Path(b).exists()), None) or shutil.which("msedge") or shutil.which("chrome")
    if not browser:
        sys.exit("Microsoft Edge ou Google Chrome introuvable.")
    with tempfile.TemporaryDirectory() as tmp:
        html = Path(tmp) / "guide.html"
        html.write_text(build_html(), encoding="utf-8")
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={Path(tmp) / 'profile'}",
                        f"--print-to-pdf={OUT}", html.as_uri()], check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("écrit :", OUT)


if __name__ == "__main__":
    main()
