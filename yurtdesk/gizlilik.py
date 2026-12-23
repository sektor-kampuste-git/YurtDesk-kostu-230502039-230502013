"""Kişisel veri maskeleme (KVKK veri minimizasyonu).

Model sağlayıcısına giden metinde ve iz kayıtlarında telefon, TCKN, e-posta ve IBAN yer tutucuyla değiştirilir.
İsimler düzenli ifadeyle güvenilir biçimde bulunamadığı için maskelenmez; arayüz öğrenciden isim yazmamasını ister.
"""

from __future__ import annotations

import re

# Sıra önemli: IBAN ve telefon, 11 haneli TCKN deseninden önce denenir.
_DESENLER: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[E-POSTA]"),
    (re.compile(r"\bTR\s?\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.IGNORECASE), "[IBAN]"),
    (re.compile(r"(?<!\d)(?:\+?90[\s-]?|0)?\(?5\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)"), "[TELEFON]"),
    (re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)"), "[TCKN]"),
)


def maskele(metin: str) -> str:
    for desen, yer_tutucu in _DESENLER:
        metin = desen.sub(yer_tutucu, metin)
    return metin
