"""TESLIM.md dosyasından teslim PDF'ini üretir (Edge ya da Chrome gerekir).

uv run --with markdown python -m araclar.teslim_pdf
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

KOK = Path(__file__).resolve().parent.parent
DEPO = "https://github.com/sektor-kampuste-git/YurtDesk-kostu-230502039-230502013/blob/main/"
CIKTI = KOK / "TESLIM_YurtDesk_230502039_230502013.pdf"
TARAYICILAR = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "google-chrome",
    "chromium",
)

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap');
@page { size: A4; margin: 17mm 18mm 20mm; @bottom-center { content: counter(page); font: 9pt Inter, sans-serif; color: #5b6284; } }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font: 10.4pt/1.5 Inter, 'Segoe UI', sans-serif; color: #1a1f3d; }
p { margin: 0 0 8pt; } a { color: #1d4ed8; text-decoration: none; }
code { font: 8.6pt Consolas, 'DejaVu Sans Mono', monospace; }
.kapak { display: flex; justify-content: space-between; align-items: center; padding: 26pt 34pt 26pt 24pt;
  border-radius: 6pt; color: #fff; background: linear-gradient(110deg, #0a1330, #1b2f73); margin-bottom: 16pt; }
.kapak small { font-size: 9.5pt; color: #b9c3ea; } .kapak h1 { font-size: 39pt; line-height: 1.15; margin: 4pt 0 0; letter-spacing: -1pt; }
.kapak b { display: block; font-size: 15pt; font-weight: 600; margin-bottom: 14pt; } .kapak p { margin: 0; color: #d5dcf6; }
h2 { font-size: 15pt; line-height: 1.3; margin: 18pt 0 7pt; color: #101a45; break-after: avoid; }
h2 span { color: #2456d6; display: inline-block; min-width: 22pt; }
ul, ol { margin: 0 0 8pt; padding-left: 15pt; } li { margin-bottom: 4pt; padding-left: 0; }
li::marker { color: #2456d6; font-weight: 700; }
table { break-inside: avoid; width: 100%; border-collapse: collapse; margin: 0 0 10pt; font-size: 9.2pt; line-height: 1.4; }
th { text-align: left; background: #ebeff9; color: #101a45; border-bottom: 1.4pt solid #101a45; font-weight: 700; }
th, td { padding: 5.5pt 7pt; vertical-align: top; } td { border-bottom: 1pt solid #d5daec; } tr { break-inside: avoid; }
.etiket { padding: 1.5pt 7pt; border-radius: 9pt; font-weight: 700; font-size: 8.4pt; }
.evet { background: #d3f0e1; color: #14573a; } .kismen { background: #fde9bf; color: #6d4700; } .hayir { background: #fad5cf; color: #82231a; }
.kartlar { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8pt; margin: 0 0 11pt; }
.kartlar div { border: 1pt solid #d5daec; border-top: 2.5pt solid #2456d6; padding: 7pt 10pt; font-size: 8.8pt; color: #454c70; }
.kartlar strong { display: block; font-size: 19pt; line-height: 1.3; color: #1d46b8; }
blockquote { margin: 0 0 10pt; padding: 9pt 12pt; border-radius: 5pt; background: #f1f4fc; break-inside: avoid; }
blockquote.uyari { background: #fbf6e6; } blockquote p { margin: 0; }
em { font-style: normal; background: #ffe45c; padding: 0 3pt; }
"""
PLAKA = """<svg width="150" height="118" viewBox="0 0 150 118" aria-hidden="true">
<rect x="4" y="4" width="118" height="82" rx="7" fill="#1f49b6" stroke="#fff" stroke-width="3"/>
<rect x="11" y="11" width="104" height="68" rx="3" fill="none" stroke="#fff" stroke-width="1.5"/>
<text x="63" y="55" text-anchor="middle" font-family="Inter,sans-serif" font-weight="800" font-size="36" fill="#fff">214</text>
<text x="63" y="71" text-anchor="middle" font-family="Inter,sans-serif" font-size="11" fill="#fff">oda</text>
<circle cx="120" cy="86" r="26" fill="#0f1b46" stroke="#8fa8f3" stroke-width="3"/>
<path d="M108 87l8 8 16-17" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>"""


def _kart(m: re.Match[str]) -> str:
    sayilar = re.findall(r"<th>(.*?)</th>", m.group())
    if not all(re.match(r"\d", s) for s in sayilar):
        return m.group()
    etiketler = re.findall(r"<td>(.*?)</td>", m.group())
    kartlar = "".join(f"<div><strong>{s}</strong>{e}</div>" for s, e in zip(sayilar, etiketler, strict=True))
    return f'<div class="kartlar">{kartlar}</div>'


def html_uret(md: str) -> str:
    govde = markdown.markdown(md, extensions=["tables", "sane_lists"])
    govde = re.sub(r"<h1>.*?</h1>", "", govde)
    govde = re.sub(r"<h2>(\d+)\. ", r"<h2><span>\1</span>", govde)
    govde = re.sub(r"<table>.*?</table>", _kart, govde, flags=re.S)
    for ad, sinif in (("Evet", "evet"), ("Kısmen", "kismen"), ("Hayır", "hayir")):
        govde = govde.replace(f"<td>{ad}</td>", f'<td><span class="etiket {sinif}">{ad}</span></td>')
    govde = re.sub(r"<blockquote>(\s*<p><strong>Bu sonuç)", r'<blockquote class="uyari">\1', govde)
    govde = re.sub(r'href="(?!https?:)', f'href="{DEPO}', govde)
    kisiler = re.findall(r"^\| ([^|_]+?) \| KOSTÜ", md, re.M)
    kapak = (
        '<header class="kapak"><div><small>Bulut Bilişim ve Yapay Zekâ Teknolojileri · Final projesi</small>'
        f"<h1>YurtDesk</h1><b>Proje teslim belgesi</b><p>{' · '.join(kisiler)}</p><p>KOSTÜ, 23.12.2026</p></div>{PLAKA}</header>"
    )
    return (
        f'<!doctype html><html lang="tr"><meta charset="utf-8"><title>YurtDesk: Proje teslim belgesi</title>'
        f"<style>{CSS}</style><body>{kapak}{govde}</body></html>"
    )


def main() -> int:
    tarayici = next((t for t in TARAYICILAR if Path(t).exists() or shutil.which(t)), None)
    if tarayici is None:
        print("Edge ya da Chrome bulunamadı.")
        return 1
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as gecici:
        sayfa = Path(gecici) / "teslim.html"
        sayfa.write_text(html_uret((KOK / "TESLIM.md").read_text(encoding="utf-8")), encoding="utf-8")
        subprocess.run(
            [tarayici, "--headless", "--disable-gpu", f"--user-data-dir={gecici}/profil", "--no-pdf-header-footer",
             "--virtual-time-budget=8000", f"--print-to-pdf={CIKTI}", sayfa.as_uri()],
            check=True, capture_output=True, timeout=90,
        )  # fmt: skip
    print(CIKTI.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
