"""Kişisel veri maskeleme (KVKK veri minimizasyonu).

Model sağlayıcısına giden metinde ve iz kayıtlarında telefon, TCKN, e-posta ve IBAN yer tutucuyla değiştirilir.
İsimler düzenli ifadeyle güvenilir biçimde bulunamadığı için maskelenmez; arayüz öğrenciden isim yazmamasını ister.
"""

from __future__ import annotations

import re
from collections.abc import Callable

_A = r"[\s.\-/–()]{0,3}"  # rakam grupları arasında kullanılan ayraçlar


def _tckn_mi(rakamlar: str) -> bool:
    h = [int(r) for r in rakamlar]
    return (sum(h[0:9:2]) * 7 - sum(h[1:8:2])) % 10 == h[9] and sum(h[:10]) % 10 == h[10]


def _ayracli_tckn(m: re.Match[str]) -> str:
    # Ayraçlı yazımda sağlama aranır: "312 313 314 15 numaralı odalar" kimlik numarası sanılmasın.
    return "[TCKN]" if _tckn_mi(re.sub(r"\D", "", m.group())) else m.group()


# Sıra önemli: IBAN ve telefon, 11 haneli TCKN deseninden önce denenir.
_DESENLER: tuple[tuple[re.Pattern[str], str | Callable[[re.Match[str]], str]], ...] = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[E-POSTA]"),
    (re.compile(rf"\bTR(?:{_A}\d){{24}}(?!\d)", re.IGNORECASE), "[IBAN]"),
    # Cep (5xx) ön eksiz de yazılır; sabit hat yalnızca 0 ya da 90 ile başlıyorsa telefondur.
    (
        re.compile(
            rf"(?<!\d)(?:(?:(?:\+|00)?90|0)?{_A}5|(?:(?:\+|00)?90|0){_A}[2-4])\d{{2}}{_A}\d{{3}}{_A}\d{{2}}{_A}\d{{2}}(?!\d)"
        ),
        "[TELEFON]",
    ),
    (re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)"), "[TCKN]"),
    (re.compile(rf"(?<!\d)[1-9]\d{{2}}{_A}\d{{3}}{_A}\d{{3}}{_A}\d{{2}}(?!\d)"), _ayracli_tckn),
)


def maskele(metin: str) -> str:
    for desen, yer_tutucu in _DESENLER:
        metin = desen.sub(yer_tutucu, metin)
    return metin
